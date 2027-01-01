# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The facts check (air-fa18c.md, Verification; verify/README.md step 2):
# measures the built model back against every entry in facts.json, posed where
# the fact needs it (gear down for heights, wings folded for the folded span),
# and fails any measurement outside its tolerance. The build reads these facts,
# but its lofts, blends and fractions can still land somewhere else; this is
# what catches it. Every facts.json entry is either measured here or listed in
# EXEMPT with the reason (not geometry, or not built yet), so a new fact cannot
# go unchecked.
#
# usage: python3 -I check.py MODEL.glb MODEL.json [--only GROUP[,GROUP...]] [--json]
# --only runs just the groups named, each by the fact its guard reports under
# (overall, layout, layout.gear, layout.motion, paint, ...; a name several groups
# share runs them all), and skips the rest unrun; it answers for no fact outside
# them, so it reports no unaccounted or stale entries, and a name no group has
# fails the run, listing the groups
import json, math, re, subprocess, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))   # run with -I, which leaves the script's own folder off the path
import model as verify  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
FRAME = verify.Frame({"names": ["station", "waterline", "buttline"], "unit": 0.0254, "origin": [456, 105, 0],
	"axes": [[-1, 0, 0], [0, 1, 0], [0, 0, 1]], "mirror": "buttline"})
WING = ["wing_inner_{s}", "wing_outer_{s}", "flap_leading_inner_{s}", "flap_leading_outer_{s}", "flap_trailing_{s}", "aileron_{s}"]

# Entries the check does not measure, and why
PAINTED = {"layout.stencils"}   # facts only the paint's atlas shows

# A shape no source shows is guessed only once the sources and photos are
# exhausted, and every guess is counted here: every facts.json text saying it
# is guessed (verify's GUESS words: "by eye", "estimated", "not measured",
# "unseen" and the like) is listed with its path, how many guesses the text
# held when entered, the date and what was guessed and why (the user's
# sign-off before 2026-12-07; since then their standing permission), or
# test_check fails; a text that gains a guess fails again until it is entered
# again
GUESSES = {
	"layout.lights.lenses.note": (1, "user, 2026-11-24: as recommended: the fold fairings' position lights' lenses 1.2 in across in the LEX lenses' measured colours, no photo showing them unlit (#262)"),
	"layout.vent.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): how deep the belly's vent goes, black inside in every photo"),
	"layout.motion.cabin.note":(1, "user, 2026-11-20: as recommended: the cabin ram air scoop door's stroke 1 s; no source times it"),
	"layout.wells.note": (2, "user, 2026-11-16: as recommended: the speedbrake well's floor 9.5 in under the skin, as deep as its stowed actuator and hose need; the three photos of it open look up at it from ahead, its inside hidden by the panel; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the nose drag brace's neck, clamps and hangers and how far the skin beside its door turns up"),
	"layout.paint.where": (1, "user, 2026-11-13: the speedbrake's and the probe's wells keep the airframe's greys; the refuelling photos show the probe's bay only in deep shadow; user, 2026-11-16: the speedbrake's well's inside hidden by its open panel in the three photos that show it open"),
	"layout.lex.crown.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): how far the LEX's top stands up behind FS 417, run out to none where it lands on the wing; the photos' points end at FS 411"),
	"layout.nacelle.cheek.louvre.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): how deep the cheek's louvre and its vanes go, the floor in shadow in every photo (2026-12-25)"),
	"layout.nacelle.cheek.slot.note": (1, "user, 2026-11-17: the cheek box's slot's depth estimated as its width along the jet (3.5 in), its floor in shadow in every photo that sees into it; 2026-11-18: sunk inboard, its walls level, its floor up to 1.4 in inside the nacelle's side line, the station running on inside the side round it"),
	"layout.nacelle.cheek.section.note": (1, "user, 2026-11-18: the cheek station's section between the measured lines estimated: the box's top corner rounded over 0.15 in, its top meeting the nacelle's skin turned 30 deg into it, the fairing over the box flattening onto its top below 2 in of height, the curve from the face's top to the skin with end slopes 0.4 of its chord, the block's face on the face's plane up to the box's top's height, the fairing over the box leaving its foot upright, the bottom corner rounded as the front edge's 0.45 in band, and the ramp's sections the front edge's scaled to its line and drawn in"),
	"layout.nacelle.cheek.sweep.note": (1, "user, 2026-11-18: the cheek box's aft face sweeping from the skin out to the aft edge on a quarter ellipse, leaving the skin along it, the face rounding into it over its last 1.5 in, the edge at least 0.1 in thick; dvids9393266 shows the aft face only as a band of shade softening forward"),
	"layout.burner.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the casing's radius ahead of the liner and the station of the wall behind the turbine's blades, both behind what the photos see"),
	"layout.burner.holder.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the spray bars' and the mixer's plates' stations, the bars' reach and width and the depth of the rings' walls, fitted by look to the photos up the pipe"),
	"layout.burner.turbine.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the last stage's blades' lean and its sense and the frame's struts' width, in shadow in every photo"),
	"layout.burner.finish.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): how much light reaches each part, held lighter than the daylight photos so the blades show, and how brightly each glows in reheat"),
	"layout.inlet.fan.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the first stage's count, its lean, and the vanes' and blades' stations and thickness, fitted by look to the one photo of the fan's face"),
	"layout.inlet.duct.note": (2, "user, 2026-11-17: the duct's path and area between the mouth and the engine face, between the ends (its floor and, with tm103703's figures, its path since read from dvids5135414, 2026-12-26); the engine's axis level, the face's centre at the nozzles' waterline"),
	"layout.pitot.note": (1,"user, 2026-11-17: the pitot strut 0.5 in thick at its root and 0.35 at the tube, a symmetric section; every photo sees its face, none its edge, and it is under an inch, as the blades' 0.4"),
	"layout.nacelle.cheek.note": (1, "user, 2026-11-17: the cheek box's front below its photographed top corner, which the LAU-116's fitting and the round hide in both photos that show it, unseen; 2026-11-18: the block's face runs on into the box's there, one loft"),
	"layout.stores.lau116.hooks.note": (1, "user, 2026-11-17: the LAU-116's hooks built as each hanger's footprint running up into the airframe; the round hides them closed in every photo of a loaded station, and dvids9393257's shadow hints the forward one stands about 1.5 in lower"),
	"layout.speedbrake.note": (2, "user, 2026-11-16: as recommended: the speedbrake's actuator built as the narrow member the photos show under the panel, its foot's pin, its lug under the panel and the hose's ends placed to stand as the photos show them, their tops hidden in every view, and two stages to reach (29.8 to 64.0 in pin to pin); the panel turned about the point its photographed corners solve, nothing drawn there, what holds its forward edge shown by no photo"),
	"layout.stores.ejector.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the BRU-32's body's lower edges rounding into its ends over 1.5 in and its hooks 1.0 in across, the figure's side view hiding its ends behind its lug fittings and its end view the hooks behind the foot"),
	"layout.stores.centreline.note": (1, "user, 2026-11-11: the SUU-62's width 9.5 in with its 7 in taper, consistent with dvids8025511, 9393257 and 9393262 but fixed by none"),
	"layout.pods.where": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): how far the two stubs by the upper pod stand off the fin's face"),
	"layout.stores.rack.note": (1, "user, 2026-11-11: keep the 3 in block joining each side rail to its LAU-115 until a solvable photo shows the shoulder fittings (dvids7378817 shows them, but no landmark lets its camera be solved)"),
	"layout.stores.rails.tip.note": (1, "user, 2026-11-11: keep the LAU-7 channel 1.0 in deep; no public-domain end view of an empty LAU-7 was found"),
	"layout.stores.rails.tip.adapter.note": (2, "user's ruling, 2026-11-11: the lower housing and the fairing's underside mirror the upper side about the rail (dvids_7440917, dvids_7847377); user, 2026-11-21 (#244, as recommended: simplify and neaten): one smooth fairing, the housings ridges of it with the strips flush, its ridges' edges rounded 0.3 in and its ends drawn in over 6 in, no photo resolving either"),
	"layout.strips.where": (1, "user's ruling, 2026-11-11: the strip under the tip rail held at the upper strip's buttlines, the mirror of the upper housing"),
	"layout.stores.rails.tip.across": (1, "user, 2026-11-12: the wingtip LAU-7's cap and cone take their measured standing shares across the rail too; every view from above has a round on the rail hiding the ends and no photo of an empty rail from below was found"),
	"layout.antennas.note": (3, "user, 2026-11-12: keep, under an inch and not seen at close range: the blades' thickness (0.4 in, as the nose blade's) and the comb posts' size"),
	"layout.blade.note": (1, "user, 2026-11-12: keep, under an inch and not seen at close range: the nose blade's thickness"),
	"layout.blisters.note": (1, "user, 2026-11-12: keep, under an inch and not seen at close range: how far the upper and the gun bay's fairings stand proud, in the ECM cover's proportion"),
	"layout.strips.note": (1, "user, 2026-11-12: keep, under an inch and not seen at close range: the formation strips' width, the nose strip's measured 1.7 in"),
	"layout.lights.gear.where": (1, "user, 2026-11-12: keep, under an inch and not seen at close range: the landing light box's facing angle"),
	"layout.keel.note": (1, "user, 2026-11-12: keep; no photo can see it: the keel's forward end, rising to the body over FS 589-619 under the jet"),
	"layout.nacelle.where": (1, "user, 2026-11-12: keep; no photo can see it: the nacelles' inboard sides in the tunnel, the section's own curve"),
	"layout.panels.note": (1, "user, 2026-11-25: as recommended: the 8 marked lines seen on one side only (frame joints at FS 556, 600 and 660, the nacelle side joint at FS 556-628, the fin-root castellated edge, the nacelle underside joint at BL 27; the LEX underside joint at FS 395 since dropped) drawn on both sides, the airframe symmetric"),
	"layout.stores.paint.note": (1, "guessed under the user's ruling of 2026-12-21 (guess what the sources leave, without asking): the centreline pylon's side ahead of FS 372 and more than 5 to 6 in up it, which no photo shows, in the plain paint of its aft half"),
	"layout.petals.where": (1, "user, 2026-11-12: keep; no photo can see it: the divergent flaps' length (nothing of known size at their depth)"),
	"layout.petals.note": (1, "user, 2026-11-12: keep; no photo can see it: the divergent flaps' length"),
	"layout.paint.surface.source": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the outside's roughness and metalness by finish and how far the paint's wanders, set from each finish's standard and how the photos show it take the light, no photo giving a roughness without its lighting"),
	"layout.gun.where": (2, "guessed under the user's ruling of 2026-12-21 (guess what the sources leave, without asking): how deep the gun's port and its vents run under the muzzle fairing, black in every photo"),
	"layout.paint.parts.note": (1, "guessed under the user's ruling of 2026-12-21: the colour of the sealant round the shoulder fairings' feet, a few pixels wide in the photos, by eye beside the paint"),
	"layout.paint.note": (3, "user, 2026-11-12: keep; no photo can see it: the nozzle's divergent flap faces, convergent flaps and duct colours, in shadow in every photo; guessed under the user's ruling of 2026-12-21 (guess what the sources leave, without asking): how strong the flaps' streaks and the shade beside their seams are, laid beside the photos that show where they run"),
	"layout.motion.fold.note": (1, "user, 2026-11-12: keep the wing fold's 8 s; NATOPS gives no time"),
	"layout.motion.swing.note": (2, "user, 2026-11-12: keep the hook's 20 deg sideways travel each way; NATOPS 2.10.5 gives no figure; user, 2026-11-13: the swing's rate 40 deg/s both ways (0.5 s from centre to either stop), the game's and the model viewer's alike"),
	"layout.motion.bar.note": (2, "user, 2026-11-12: keep the launch bar's 1.25 s swing; NATOPS gives no time; user, 2026-11-14: the bar folds down along the post's front as the leg retracts, as far as the post and fork let it (no photo shows it in transit; raised it would stow through the cockpit floor)"),
	"layout.motion.stroke.note": (1, "user, 2026-11-15: the gear's legs and doors stroke at a steady speed between short cushioned ends, in place of an ease over the whole stroke that left the main wheels standing flat in the open bays; the ramps' 15% share of the stroke time is Claude's estimate"),
	"layout.motion.doors.note": (1, "user, 2026-11-12: keep the gear doors opening over the first 15% of the gear's travel; NATOPS gives only that every door stays open with the gear down"),
	"layout.motion.hook.note": (1, "user, 2026-11-12: keep the hook's 2 s stroke, within NATOPS's 3 s down and 6 s up maxima"),
	"layout.motion.probe.note": (1, "user, 2026-11-17: the forward door opening over the stroke's first 0.15 while the probe waits, and closing over as long once the probe is clear of it"),
	"layout.probe.brace.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): how the probe's brace folds, no photo showing it but with the probe out"),
	"layout.probe.lock.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): how deep the red and white fittings in the probe's trough stand and the bracket under them, seen from above alone in dvids6690145, taken for the stowed probe's lock"),
	"layout.probe.note": (1, "user, 2026-11-17: the panel ahead of the probe door a door of its own, opening while the nozzle passes and closed at rest and with the probe out, as dvids6690145 shows; its hinge and timing estimated"),
	"layout.motion.canopy.note": (2, "user, 2026-11-16: as recommended: the canopy's shell 0.2 in proud of the loft, a visible step at the sill and the aft joint, and its slide rising 0.15 in over the 1.5 in aft, the least that clear the skin it rests on; its hinge at the aft top (FS 326, WL 152.6), whose place the photos do not tell apart"),
	"layout.hook.note": (4, "user, 2026-11-16, 2026-11-18 and 2026-11-20: the hook's hold-down rod estimated from the proportions in US Navy 050124-N-4308O-018 (no solved camera) scaled to the solved shank (user, 2026-11-16: as recommended); the point's body as long as it is wide with its 3.5 in flare, the shoe's 5.0 in reach, dished sole and 0.35 in recess, the bolts 0.9 in ahead of the face, the forging's web and socket, the damper's lengths (cylinder 2.5 + 5.8 in, piston 7.7 in, rod end 1.6 in) and the keel's aft end turning with the sideways swing, signed off as estimated (user, 2026-11-18); the point's head rounded for the look (user, 2026-11-20, #245: the shank as it is, a more rounded head): a half-round top, a 0.7 in fillet where the shoe leaves the body and its edges rounded 0.9 in, not measured"),
	"layout.motion.extension.note": (1, "user, 2026-11-16: the mains' start, hidden behind the camera jet's own nose tyres in DVIDS 781086, taken with the nose leg's once the doors are open"),
	"layout.motion.braces.note": (6, "user, 2026-11-16: the main side brace's foot's clevis's lower end crossing the open inner door and the bay's edge at gear 0.375-0.45 kept, a known crossing; user, 2026-11-16: the main side brace's foot's clevis, spool, nut and end built from dvids8678626 alone, the bolt's lean across the sight line and the lugs' width round it estimated; user, 2026-11-16: the main side brace's fork at its bolt with 0.4 in cheeks, which no photo shows edge on; user, 2026-11-12: the nose drag brace's 6 in reach into its tube at full stretch kept; user, 2026-11-14: the drag brace rebuilt to the photos as the actuator they show, the hidden rod dropped; user, 2026-11-13: the main side brace's pin at WL 78 and its knee halfway (user, 2026-11-14: moved up off halfway, to 0.57, clear of the open inner door and the post), the connecting link's pin at WL 82, the bell crank's pin at WL 56 with its 6 in arm on a bracket off the pivot boss, and the link's 1.8 in diameter, placed for room and signed off from the retraction renders; user, 2026-11-19: the main side brace refitted with its knee where dvids4642471 shows it, its structure pin re-placed for room (FS 462.0, WL 80.2, BL 24.2) and the boss's length along its pin and the spring's length into the bay estimated"),
	"layout.scoop.note": (1, "user, 2026-11-12: the FCS ram air scoop's can 4.8 in long, a 12 oz can's height from the maintainers' name for it, and its red the gear doors' edges' red in dvids8678626; no photo shows it deployed"),
	"layout.motion.scoop.note": (2, "user, 2026-11-12: the FCS ram air scoop hinged at its cap's aft edge, swinging 90 deg in 1 s until its mouth faces forward; no photo shows it deployed"),
	"layout.gear.where": (4, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the planing linkage's upper rod telescoping so that it reaches its clamp with the arm hanging, no photo showing it in flight; and what stands out of the photos' planes, the idler's and the rods' buttlines and the arm's width, estimated from dvids9820808 and what clears the leg pushed fully in (2026-12-24); and the outer doors' path between closed and open, on arms or links no photo shows (2026-12-25)"),
	"layout.gear.note": (15, "permission 2026-12-07: how far the drawn oleos go in past standing (4.3 in of the mains' shock, 4.0 in of the nose's), no source giving the nose's stroke and the real mains' 0.3 in leaving the tyres to squash, which the drawn ones do not; user, 2026-11-16: the nose holdback folding evenly with the oleo's stroke from out to standing, its fold between estimated; user, 2026-11-16: the main pivot nut's 0.8 in thickness; the nose post's eye rings' 0.6 in stock; the nose post's port wiring, read by eye; user, 2026-11-16: the main wheels' 0.6 in web, their holes' 2 in reach, the cap plate's 0.2 in thickness and the sidewall widest 0.45 of the way to the tread; the main lower casting's 1 in pocket over half its length; the nose leg's two hydraulic hoses, their bearings, the waterline they leave the bay at and their fittings, read by eye; user, 2026-11-14: the main shock turning about the boss dvids8678626 shows where it meets the skin, its white upper cylinder running on up its line into the bay as far as the piston's travel needs, so the 12 in stroke and the approach photos' droop hold with the eye where three solved photos put it; user, 2026-11-14: the planing rod riding the arm from a pin on the pivot's axis to the axle's fitting"),
	"layout.motion.stowed.note": (2, "user, 2026-11-13: the main gear as the source has its mechanism (no turn about the post, the shrink link, the axle's quarter turn) in a bay as deep as that needs; the user, 2026-12-26: folded again in place of the path of 2026-11-16, and standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the last fifth of the way up, which no photo shows, and the stowed leg standing up to 5 in through the bay's roof into the duct there, hidden behind the shut doors"),
	"layout.pilot.gear.seams.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the seams, zips and rows of webbing the pilot's atlas paints, their places, widths and shades, the photos showing them but no measure of them (2026-12-21)"),
	"layout.pilot.note": (1,"standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the pilot's pouches, the straps' and hoses' routes, his clothes' folds, his fingers' curl and the joints' places in the trunk, the photos showing them but no measure of them (2026-12-21)"),
	"layout.panel.finishes.where": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the pilot's gloves, boots, skin and steel fittings by their kinds in the photos (2026-12-21); the canopy's bow's black, darker than the panel's, its shade within what one photo shows guessed (2026-12-30)"),
	"layout.cockpit.note": (1, "user, 2026-11-12: keep; no photo can see it: the pilot's limbs, seen only through the canopy and hidden in first person"),
	"layout.panel.canopy.shelf.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the canopy's aft shelf's, bulkhead's and floor's thicknesses, their widths where the skin and the side frames hide their ends, and the floor standing for the dark hollow under the shelf (2026-12-21)"),
	"layout.panel.actuator.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the canopy actuator's rod, where its tube slides out along it, its bracket's plates and its pins' sizes (2026-12-21)"),
	"layout.panel.glareshield.note": (1, "user, 2026-12-04: as recommended: the glareshield's top drawn straight from the lip to the windscreen's base, hidden by the lip from the seat and covered by the exterior from outside"),
	"layout.panel.surfaces.note": (4, "user, 2026-12-06: dark floor, no pedals, as recommended: the knee well's floor and front and the walls below the consoles plain dark surfaces below everything the photos see, every photo looking there showing black shadow; the pedals left out until a photo shows them; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the corner walls closing the space outboard of the knee well and the panel's outboard modules under the glareshield's feet, plain dark surfaces where no photo looks (#346); standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the bulkhead, deck and partition behind the seat, plain dark surfaces closing the fuselage under the canopy, the deck's height and the bulkheads' places, no source giving them (2026-12-21)"),
	"layout.panel.equipment.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the deck's equipment as plain blocks, their outlines read from above in dvids7487366 and their heights, the photo seeing them from above only (2026-12-21)"),
	"layout.panel.stick.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the stick's fore and aft travel (NATOPS 11.1.7 gives only the lateral) and how deep the box, tube, lug and yoke under its grip stand, read off their proportions to the grip's in the photos (2026-12-26)"),
	"layout.panel.studs.note": (3, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the consoles' Dzus studs' head height, rim and slot, and the slot's lie across each console, no photo seeing a head's profile or into its slot at a known scale (2026-12-17)"),
	"layout.panel.seat.note": (3, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the seat's cushion behind its measured front corner, the notch, bucket, side plates, back pad, the headbox's depth, width and bottom, the headrest and its edges' radius (2026-12-13), the canopy breakers' size (2026-12-13), the ejection handle loop's size, and the emergency oxygen, SAFE/ARMED and manual override handles' places, the photos fixing only the cushion's corner and the headbox's front and top, and the handle's top bar read off c1715390 against that corner (0.4 in under it); standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the bucket's travel about its built height, the backpad handle's place and every new handle's, switch's and tab's place and size (2026-12-07); standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the main beams', the catapult's and the mechanisms' sizes and places under the headbox, the photos showing a dark column, a mass and hoses there but no measure of them (2026-12-21)"),
	"layout.panel.arch.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the inner face's rise toward the glass at the crown, its blend over the arch's inward and its 0.15 in under the glass there (c129590 asks the corner to reach the glass or above it), its run there measured, the bolts' size and the foot's casting left out (2026-12-16, #29)"),
	"layout.panel.modules.symbology.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): SYM BRT's and BAL's flutes, 40 round each cap, the photo's teeth seen at a slant bounding them at 46 (2026-12-17)"),
	"layout.panel.paint.surface.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the cockpit panels' surface map's roughness for the red button, the display glass, the helmet, the visor, the skin and the fabrics, and the rubbed edges' 0.5, no source measuring a sheen (2026-12-16)"),
	"layout.panel.canopy.sides.where": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the side frames' box's depth inboard, which no photo sees, the walls' thickness, the doubler and its rivets, the seal's section and place, the camera's and box's depths, the rocket's height on the web and the cable's size (2026-12-20)"),
	"layout.panel.canopy.frame.note": (3, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the canopy bow frame's wall and seal thickness, how far under the skin the seal's outer edge stands (2026-12-29), its lip's depth, its feet's 0.1 in over the sill, the bars of the webs at its feet, the cable bundle's height off the skin and its clamps' size and pitch, and the left foot's web taken as the right's, the photos of the raised canopy giving the seal's and wall's depth, the webs' holes and the cable's run (2026-12-14)"),
	"layout.panel.canopy.note": (1,"standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the bow fittings' places read along the arch from three photos of the raised canopy (2026-12-12), but the mirrors' heights and the side ones' length, their frames, depths and stalks, the hand-holds' lugs' thickness, bosses and bolts and the lights' box's size, no photo measuring them; the mirrors' corners, the side ones' three links and the centre one's arms and block placed along the mirror and the arch (2026-12-13, #1), the photos showing their number but not their sizes"),
	"layout.panel.pedals.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the rudder pedals' places, plates, arms and travel, no photo seeing them in the knee well; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the pedal reach adjustment's 4 in range"),
	"layout.panel.modules.console_left_front.note": (4, "user, 2026-12-07: as recommended: the throttle quadrant's legend strips ending 0.3 in ahead of their first screws, as the FRICTION strip ends past its last; the MAX/MIL/IDLE strip's and the outboard slot's aft ends, under the grips in every photo, level with the FRICTION strip's and the inboard slot's; and the friction lever's arm (0.15 in wide) and knob (0.15 by 0.3 in, 0.5 in proud) on its root and tip; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the POSITION knob, STROBE and INTR WING switches, the GAIN guard's swing and the friction lever's swing (2026-12-07); standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): FIRE TEST's switch and legends 0.6 in aft, clear of the left vertical panel's refitted foot (#319); STROBE's and WING's rings, both behind the throttles in every photo, from every plain bat toggle the photos show ringed (2026-12-17)"),
	"layout.panel.paint.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the cockpit panels' mottle, dust and wear, the occlusion's floor, the cushions' weave groove and depth and the head's lean for what the seat sees, the photos showing dust, worn edges and the weave but no measure of them (2026-12-11, #347)"),
	"layout.panel.compass.note": (1, "standing permission (user, 2026-12-07: research exhausted, guess without asking): the standby compass flange's depth, its bowl's size, its top plate's overhang, its bracket's reach and web, and its card's size, no photo showing them"),
	"layout.panel.modules.anchor.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the strap's anchor's slot, its plate's thickness and what the strap hides of its foot (2026-12-21)"),
	"layout.panel.modules.console_left_aft.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): CRYPTO's place as far behind MODE 4 as MODE 4 is behind MASTER, the switch under the harness strap in both photos, as FO-5 lays it; and the heights of the OXY FLOW knob, the anti-G valve and the pilot services' fittings behind the comm panel, under the hoses in both photos, their places and sizes FO-5's (2026-12-21)"),
	"layout.panel.modules.console_right_aft.note": (3, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the aft panels (KY-58, the fixed panel, AMAC) copied from the old model's layouts, their places 14.1 in aft of the old model's, no solved photo seeing the aft console (#318); standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): which copied AMAC control is which and the STA SEL knob's place (2026-12-07); its toggles' rings, the console in no photo, from every plain bat toggle the photos show ringed (2026-12-17)"),
	"layout.panel.modules.display_centre.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the AMPCD's four rockers' height, 0.15 in proud, and tilt, 12 deg either way, no photo showing either (2026-12-18), and how far its bracket stands out from it, 0.1 in (2026-12-21)"),
	"layout.panel.modules.fittings.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the panel's plane behind the HUD control panel, its reach out of sight and its fittings' heights (2026-12-21)"),
	"layout.panel.modules.dispense.note": (1,"standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): its place on the wall and its size, NATOPS naming where it lies only roughly and no photo showing it"),
	"layout.panel.modules.crank.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the fitted crank handle's arm and grip"),
	"layout.panel.modules.stowage.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): its place on the wall and its size, NATOPS naming where it lies only roughly and no photo showing it; its toggle's ring, in no photo, from every plain bat toggle the photos show ringed (2026-12-17)"),
	"layout.panel.modules.sensor_left.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): its place on the wall and its size, NATOPS naming where it lies only roughly and no photo showing it"),
	"layout.panel.modules.monitor_oxygen.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): its place on the wall and its size, NATOPS naming where it lies only roughly and no photo showing it"),
	"layout.panel.modules.canopy_switch.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): a plain bat standing for the switch's ribbed lever, whose shape the photos show only edge-on"),
	"layout.panel.modules.video_camera.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): its place on the wall and its size, NATOPS naming where it lies only roughly and no photo showing it"),
	"layout.panel.modules.sensor_right.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): its place on the wall and its size, NATOPS naming where it lies only roughly and no photo showing it"),
	"layout.panel.modules.utility.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): its place on the wall and its size, NATOPS naming where it lies only roughly and no photo showing it; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the lens selector ring and the full-intensity button"),
	"layout.panel.modules.fan.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): its place on the wall and its size, NATOPS naming where it lies only roughly and no photo showing it; its toggle's ring, in no photo, from every plain bat toggle the photos show ringed (2026-12-17)"),
	"layout.panel.modules.case.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): its place on the wall and its size, NATOPS naming where it lies only roughly and no photo showing it"),
	"layout.panel.modules.lights_left.note": (6, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the lamp colours NATOPS does not state (GO green, NO GO amber, STBY, REC and XMIT green, which L BAR cell is red), the left FIRE light's height, the panel's outline mirrored from the right's (the glareshield's lip hiding its top in every photo), and the grab handle's depth and the legends' heights; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the FIRE light guard's hinge on its top edge and its 80 deg swing; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the FIRE light's barber pole, a yellow and black strip under its legend copied from the old model, its size and place (#335)"),
	"layout.panel.modules.lights_right.note": (6, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the lamp colours NATOPS does not state (RCDR ON and DISP green; SAM, AI, AAA and CW red, their entries in the classified volume), the grab handle's depth and the legends' heights; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the FIRE light guard's hinge on its top edge and its 80 deg swing; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the FIRE light's barber pole, a yellow and black strip under its legend copied from the old model, its size and place (#335)"),
	"layout.panel.modules.indexer.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the indexer's symbol sizes, drawn as rectangles where the jet has chevrons and a ring; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the AOA indexer raised 1.5 in above its triangulated place so the design eye sees its lamps over the HUD video box, as c129590 shows it beside the left post (#336)"),
	"layout.panel.modules.generator.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the GEN TIE switch copied from the old model's layouts onto the left wall beside the APU switch; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the generator tie guard's size and swing"),
	"layout.panel.modules.defog.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the defog panel copied from the old model's layouts onto the right wall's lower part, the old model's ledge lying outside our skin; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the DEFOG handle's size and which end of its slot is HIGH"),
	"layout.panel.modules.console_right_front.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the INS knob's IFA detent midway between NAV's and GYRO's, its legend not cast; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): a knob's flange square (1.4 in, so it stays on the panel) and its proud"),
	"layout.panel.rests.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the rests NATOPS does not give: the canopy switch at HOLD, the video recorder mode at OFF, the strobe at OFF, the rudder trim centred, the external power switch at NORM, the ground power switches at AUTO, the speedbrake switch at OFF, the HDG switch centred and sprung as the CRS switch"),
	"layout.panel.modules.spin.note": (3, "user, 2026-12-07: as recommended: the spin recovery switch's guard hinged on a barrel along its top edge, opening 100 deg toward the pilot, 0.5 in deep, and the switch under it level with the SPN RCVY light, every photo showing the guard closed; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the SPN RCVY light amber, NATOPS not giving its colour"),
	"layout.panel.throttles.note": (5, "user, 2026-12-07: as recommended: each throttle lever swinging its grip about a pivot below its slot at the cockpit floor (WL 118.5), the grip square on its lever, no photo or public source showing the lever; the photos' pose OFF (parked jets) and IDLE a tenth of the IDLE to MAX travel forward of it; each lever a flat bar 0.25 in thick rising from its slot, turning outboard under the grips to the drawing's bracket in the gap and up into its grip; and the left grip's crest at mid-length, its forward face meeting its top's curve at 2.12 in and its connector centred under its base, no photo seeing its front; standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the left grip's switches' places along its faces, NATOPS figure 2-2 giving only which face and in what order, and the finger lifts' size and swing (2026-12-26)"),
	"layout.panel.hud.where": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the HUD video camera's clamp's depth forward of its aft face and the thumbscrew's height, the three photos of the camera seeing the clamp from aft and above only (2026-12-15, #26)"),
	"layout.panel.modules.camera.where": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the recess's depth in the box above the UFC, the two photos of it seeing its outline and screws but not its floor's step (2026-12-15, #26)"),
	"layout.panel.hud.note": (1,"user, 2026-12-04: as recommended: the HUD glass plates' lower edges, behind the box above the UFC from the eye and in every photo, drawn as their sides carried straight down to the box; and the combiner's blue taken equal to its green, clipped in the one photo that reads its tint"),
	"layout.panel.note": (1, "user, 2026-12-04: as recommended: the toggles' throw (20 deg either side), the knobs' turn (270 deg) and the DDI selector's three positions' spread, which no photo or NATOPS figure gives"),
	"layout.panel.modules.canopy_handle.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the jettison handle's mount plate's outline, lean and bolt, and its 45 deg aft pull (the lower-left helper's estimates), and its unlock button's size, no photo showing them"),
	"layout.panel.modules.gear.note": (3, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the gear handle's axle height, arm pivot, UP 50 deg above DN and wheel size, the DOWN LOCK ORIDE button's place, some legends and stripes (the lower-left helper's estimates), and the emergency twist's direction"),
	"layout.panel.modules.louver_left.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the louver's opening, its three slats and their 30 deg swing"),
	"layout.panel.modules.pedestal.note": (8, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the ECM mode knob, AUX REL switch and centre louver, the clock on the blank cover plate every photographed jet carries there, its knobs, and the pedal adjust lever (FO-5's places), no photo showing them; AUDIO's and DMR's pointers, their tops turned away in both photos, DIS TYPE's white dot (2026-12-17)"),
	"layout.panel.modules.pedestal.where": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the clock's place, FO-5's, no photographed jet carrying one"),
	"layout.panel.modules.recorder.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the IFEI brightness knob's place, no photo showing it"),
	"layout.panel.modules.standby.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the standby attitude indicator's TEST button, the azimuth indicator's INT knob and the standby altimeter's set knob, at their cases' corners, no photo showing them; the altimeter set knob's pointer, end on in every photo, none, as a barometric set knob carries none (2026-12-17)"),
	"layout.panel.modules.starter.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the APU panel's place on the left wall, inboard of #317's points outside the skin, and its switches' places"),
	"layout.panel.modules.station.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the HALF, FULL and FLAPS lamps (unlit in every photo, at the measured row pitch), the keys' and lamps' sizes and the keys' lit colour"),
	"layout.panel.modules.vertical_left.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the brake handle's stem, pull and its bar's depth, and the brake pressure gauge laid on the plate (its depth undetermined by three near-parallel views); standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the SELECT JETT knob's well radius and depth and its rim's height, the photos fixing only the JETT button's top (#320)"),
	"layout.panel.modules.upfront.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the UFC's body 6 in deep behind its face, no photo or source seeing behind it (#346)"),
	"layout.panel.modules.vertical_right.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the plate's upper slanted outline (FO-5's shape), the hook handle's pivot, swing and grip, the wing fold handle's paddle, pull and detent, the louver's slats and the static source lever's place"),
	"layout.details.stencils.arch.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the arch stencil's wording, three or four words of it legible"),
	"layout.details.rivets.right.note": (2, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the right sill's rivet row, the left one's mirror, no photo seeing the right wall aft of the breakers clear"),
	"layout.details.cords.lead.note": (1, "standing permission (user, 2026-12-07: research exhausted, copy the old model or guess without asking): the lead's bracket, behind its connector in both photos"),
}

EXEMPT = {
	"layout.around": "the joints the cockpit's pointer reaches round (the stick, the throttles, the seat), the user's decision of 2026-12-09 (#337): names built into fa18c-cockpit.json's cockpit.around and tested in test_cockpit.py, not a dimension",
	"layout.panel": "the detailed cockpit's instrument panel, built into fa18c-cockpit.glb by cockpit.py from these numbers and tested there (test_cockpit.py), not part of the exterior this check measures",
	"layout.details": "the detailed cockpit's small fittings (placards, stencils, rivets, the coiled lead), built into fa18c-cockpit.glb by details.py and tested there (test_cockpit.py), not part of the exterior this check measures",
	"overall.span.missiles": "needs the wingtip launchers and missiles (step 5, stores)",
	"nose.junction": "the radome's joint is a paint line, not a shape",
	"fittings.probe": "the research jet's probe doors (FS 128.5 to 188); the reference airframe has two doors there (layout.probe, checked there)",
	"lex.hardware": "the fleet fence's lengths (top 27.9 in) disagree with tp3111's model fence (22.58 in); the photos' top corners (layout.lex) stand 23.8 in apart, so the build follows tp3111 and the photos",
	"model.scale": "the wind-tunnel model's scale, not a dimension",
	"wing.areas": "cr201687's hinged surface areas, not built: the flaps', ailerons' and leading-edge flaps' edges stand on the hinge lines the photos show (layout.hinge, checked there)",
	"reference.gravity": "a moment reference, not a shape",
	"reference.station": "a moment reference; checked through reference.leading and reference.chord",
	"surfaces.lef.ground": "a flap schedule the engine applies",
	"surfaces.lef.fixed": "a flap schedule the engine applies",
	"surfaces.lef.check": "a flap schedule the engine applies",
	"surfaces.lef.differential": "a flap schedule the engine applies",
	"surfaces.tef.half": "a flap schedule the engine applies",
	"surfaces.tef.full": "a flap schedule the engine applies",
	"surfaces.droop.half": "a flap schedule the engine applies",
	"surfaces.droop.full": "a flap schedule the engine applies",
	"surfaces.trim": "a trim setting the engine applies",
	"surfaces.limits": "motion limits stay in code (Contract)",
	"datum.waterline": "the frame's definition",
	"datum.buttline": "the frame's definition",
	"datum.apex": "the frame's definition; checked through nose.apex",
	"wing.aspect": "checked through wing.root, wing.tip and the span",
	"wing.taper": "checked through wing.root and wing.tip",
	"wing.incidence": "no twist is published; checked as a flat chord plane through layout.wing's anhedral",
	"wing.dihedral": "cr201687's -3 deg: the photos put the tips about 5 in higher, so the build takes layout.wing's anhedral, checked there",
	"wing.chord": "checked through reference.chord",
	"fin.rudder": "cr201687's area; the rudders' outline is the photos' (layout.rudder, checked there), 6% larger",
	"engine.thrust": "where the flight model applies thrust, not a shape",
	"canopy": "the two-seat canopy's differences; this is the single-seat jet",
	"gravity@HARV phase 1, 60% fuel, clean, gear up": "a centre of gravity, not a shape",
	"gravity@HARV phases 2-3, 60% fuel, clean, gear up": "a centre of gravity, not a shape",
	"gravity@HARV simulation": "a centre of gravity, not a shape",
	"gravity@F-18B SRA, 66% fuel, clean, gear up": "a centre of gravity, not a shape",
	"layout.eye": "the design eye is a point the build writes as given",
	"layout.hardpoints": "store mounts the build writes as given, the fuselage ones draped onto the skin (shape.mount); step 5 checks them against the stores",
	"stores.lau116.length": "the LAU-116's body inside the nacelle behind its shut bay: not built; its exposed block and hooks are layout.stores.lau116's, checked there",
	"stores.lau116.width": "the LAU-116's body inside the nacelle behind its shut bay: not built; its exposed block and hooks are layout.stores.lau116's, checked there",
	"stores.lau116.height": "the LAU-116's body inside the nacelle behind its shut bay: not built; its exposed block and hooks are layout.stores.lau116's, checked there",
	"stores.lau115.rails": "which rail carries which missile, not a shape",
	"stores.tank.capacity": "a fuel capacity, not a shape: the tank's size is the photos' (layout.stores.tank)",
}


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def entries(facts):
	# Every entry a check must account for: dicts that cite a source, list
	# items that do, and layout's placements
	out = []

	def walk(o, path):
		if isinstance(o, dict):
			if "source" in o or (path.startswith("layout.") and path.count(".") == 1):
				out.append(path)
				return
			for k, v in o.items():
				if k not in ("about", "note", "where", "also", "unit"):
					walk(v, f"{path}.{k}" if path else k)
		elif isinstance(o, list):
			for item in o:
				if isinstance(item, dict) and "source" in item:
					out.append(f"{path}@{item.get('aircraft', item.get('station'))}")

	walk(facts, "")
	return out


def leading_sweep(quarter, aspect, taper):
	return math.degrees(math.atan(math.tan(math.radians(quarter)) + (4 / aspect) * 0.25 * (1 - taper) / (1 + taper)))


def hidden(glb, points):
	# The model's triangles no view can see, per part, [triangles, square
	# inches]: inside or against another part that moves with it, as
	# ../hidden.py judges them in Blender (the build removes them with it)
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE.parent / "hidden.py"), "--", str(glb), str(points)],
		capture_output=True, text=True)
	line = next((l for l in run.stdout.splitlines() if l.startswith("hidden ")), None)
	if run.returncode or line is None:
		raise RuntimeError(run.stdout[-2000:] + run.stderr[-2000:])
	return json.loads(line[len("hidden ") :])


class Jet:
	def __init__(self, glb, points):
		self.path = glb
		self.file = points
		self.model = verify.Model(glb)
		self.document = json.loads(Path(points).read_text())
		self.joints = verify.joints(self.document)
		self.cache = {}

	def parts(self, drives=None):
		# Every part, posed. The fuselage is the skin as the checks measure it:
		# each opening closed by the skin its door was cut from (plugs())
		# (drives["joints"], a joint's own value by name, a dict of numbers or lists)
		def frozen(value):
			return tuple(sorted((k, frozen(v)) for k, v in value.items())) if isinstance(value, dict) else tuple(value) if isinstance(value, list) else value
		key = frozen(drives or {})
		if key not in self.cache:
			parts = self.model.parts(verify.pose(self.joints, drives or {}))
			if "fuselage" in parts:
				parts = {**parts, "fuselage": np.concatenate([parts["fuselage"], self.plugs()])}
			self.cache[key] = parts
		return self.cache[key]

	def opened(self):
		# the fuselage as built, its openings open, at rest
		return self.model.parts(verify.pose(self.joints, {}))["fuselage"]

	def plugs(self, names=None):
		# The skin under each closed door (build.py wells() cuts it away, as
		# cut() copied it for the door): the door's outer face at rest moved
		# back in by the PROUD it stands off (none, but the probe's doors).
		# A door is its outer face, its inner face under it and a narrow edge
		# round its outline, square to both or drawn in toward the inner face:
		# its outer face is the large smooth face turned to the door's side
		# (down, or up for the speedbrake's and the probe's). Model frame
		if "plugs" not in self.cache:
			rest = self.model.parts(verify.pose(self.joints, {}))
			up = np.array([0.0, 1.0, 0.0]) @ FRAME.axes.T
			out = {}
			for name, below in FLUSH:
				if name not in rest:
					continue
				t = rest[name]
				n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
				area = np.linalg.norm(n, axis=1)
				n /= area[:, None]
				toward = (n @ up) * (-1 if below else 1)
				smooth = smoothed(t, n)
				faces = {g: (area[smooth == g].sum(), (area * toward)[smooth == g].sum()) for g in np.unique(smooth)}
				largest = max((size for size, turned in faces.values() if turned > 0.5 * size), default=0.0)
				outer = np.flatnonzero(np.isin(smooth, [g for g, (size, turned) in faces.items() if turned > 0.5 * size and size > OUTER * largest]))
				# moved back along each corner's normal, its faces' mean, as cut()
				# moved the skin out, so neighbouring faces stay joined
				key = lambda v: tuple(np.round(v, 7))
				normals = {}
				for tri, m in zip(t[outer], n[outer]):
					for v in tri:
						normals.setdefault(key(v), []).append(m)
				normals = {k: np.mean(v, 0) / np.linalg.norm(np.mean(v, 0)) for k, v in normals.items()}
				moved = np.array([[v - normals[key(v)] * PROUD.get(name, 0.0) * FRAME.unit for v in tri] for tri in t[outer]]).reshape(-1, 3, 3)
				out[name] = (t[outer], moved)
			self.cache["plugs"] = out
		chosen = [v[1] for k, v in self.cache["plugs"].items() if names is None or k in names]
		return np.concatenate(chosen) if chosen else np.zeros((0, 3, 3))

	def faces(self, name):
		# a door's outer face at rest, as built (model frame)
		self.plugs()
		return self.cache["plugs"][name][0]

	def shaded(self, name):
		# a part's triangles at rest as exported, its openings open, and each
		# corner's normal (model frame)
		i = self.model.index[name]
		mesh, W = self.model.nodes[i]["mesh"], self.model.rest[i]
		normals = self.model.normals[mesh]
		if any(n is None for n in normals):
			raise KeyError(f"{name}'s normals")
		tris = np.concatenate([t for t, _ in self.model.meshes[mesh]])
		return tris @ W[:3, :3].T + W[:3, 3], np.concatenate(normals) @ W[:3, :3].T

	def has(self, *names):
		return all(n in self.parts() for n in names)

	def tris(self, names, drives=None):
		parts = self.parts(drives)
		chosen = [parts[n] for n in names if n in parts]
		if not names:
			raise KeyError("not built: no parts asked for")
		if len(chosen) != len(names):
			raise KeyError(f"not built: {sorted(set(names) - set(parts))}")
		return np.concatenate(chosen)

	def textured(self, materials=("paint", "team"), names=None, drives=None):
		# The painted triangles at rest (or posed by drives), in stations,
		# waterlines and buttlines, with their corners' UVs: (triangles (N, 3,
		# 3), UVs (N, 3, 2)); of the named parts alone if names are given
		worlds = self.model.worlds(verify.pose(self.joints, drives) if drives else {})
		tris, uvs = [], []
		for i, n in enumerate(self.model.nodes):
			if n["mesh"] is None or i not in worlds or (names is not None and n["name"] not in names):
				continue
			W = worlds[i]
			for (t, material), uv in zip(self.model.meshes[n["mesh"]], self.model.uvs[n["mesh"]]):
				if uv is not None and material in materials:
					tris.append(FRAME.source((t @ W[:3, :3].T + W[:3, 3]).reshape(-1, 3)).reshape(-1, 3, 3))
					uvs.append(uv)
		if not tris:
			raise KeyError("no painted triangles with UVs")
		return np.concatenate(tris), np.concatenate(uvs)

	def points(self, names, drives=None):
		# every corner, in stations, waterlines and buttlines
		return FRAME.source(self.tris(names, drives).reshape(-1, 3))

	def cut(self, names, point, normal, drives=None):
		# a plane given in source coordinates (point, normal), crossing points in source coordinates
		segments = verify.cut(self.tris(names, drives), FRAME.model(point), FRAME.axes @ np.asarray(normal, float))
		return FRAME.source(segments.reshape(-1, 3))

	def worn(self, name, materials):
		# a part's triangles at rest in the given materials, (N, 3, 3) in source coordinates
		i = self.model.index[name]
		W = self.model.worlds({})[i]
		found = [t for t, material in self.model.meshes[self.model.nodes[i]["mesh"]] if material in materials]
		return FRAME.source((np.concatenate(found) @ W[:3, :3].T + W[:3, 3]).reshape(-1, 3)).reshape(-1, 3, 3) if found else np.zeros((0, 3, 3))

	def hinge(self, name):
		i = self.model.index[name]
		return FRAME.source(self.model.rest[i][:3, 3])


def loops(segments, tolerance=1e-6):
	# Chains a cut's segments (M, 2, D) into closed loops
	segments = [tuple(map(tuple, s)) for s in segments]
	ends = {}
	for k, (a, b) in enumerate(segments):
		for p in (a, b):
			ends.setdefault(tuple(np.round(p, 5)), []).append(k)
	used, out = set(), []
	for start in range(len(segments)):
		if start in used:
			continue
		used.add(start)
		loop = [segments[start][0], segments[start][1]]
		while True:
			key = tuple(np.round(loop[-1], 5))
			nxt = next((k for k in ends.get(key, []) if k not in used), None)
			if nxt is None:
				break
			used.add(nxt)
			a, b = segments[nxt]
			loop.append(b if tuple(np.round(a, 5)) == key else a)
		# and back from its first segment, which may lie part way along it
		while True:
			key = tuple(np.round(loop[0], 5))
			nxt = next((k for k in ends.get(key, []) if k not in used), None)
			if nxt is None:
				break
			used.add(nxt)
			a, b = segments[nxt]
			loop.insert(0, b if tuple(np.round(a, 5)) == key else a)
		out.append(np.array(loop))
	return out


def held(segments, centre, across, up):
	# The largest closed loop of a cut's segments (M, 2, 3) that holds
	# `centre`, in the cut's plane by its `across` and `up` directions: (its
	# points as [across, up] about the centre, its area), or None
	best = None
	for loop in loops(segments):
		x, y = (loop - centre) @ across, (loop - centre) @ up
		area = 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))
		# the centre inside it: a ray from it along `across` crosses it an odd number of times
		crossings = sum(1 for i in range(len(x)) if (y[i] > 0) != (y[i - 1] > 0) and x[i - 1] + (x[i] - x[i - 1]) * (0 - y[i - 1]) / (y[i] - y[i - 1]) > 0)
		if crossings % 2 and (best is None or area > best[1]):
			best = (np.c_[x, y], area)
	return best


def steepest(jet, names, origin, axis, across, up, stations):
	# The steepest change along a line of the named parts' section round it
	# (held(), cut square to it at each of the evenly spaced `stations` along
	# it from `origin`, source coordinates), in inches of its equivalent radius
	# (a circle's of its area) an inch: a casting flaring from one section to
	# another changes gently, one part butted on another steps
	radii = []
	for s in stations:
		best = held(jet.cut(names, origin + axis * s, axis).reshape(-1, 2, 3), origin + axis * s, across, up)
		if best is None:
			raise KeyError(f"no section of {', '.join(names)} round its line {s:.1f} in along it")
		radii.append(math.sqrt(best[1] / math.pi))
	return float(np.abs(np.diff(radii)).max() / (stations[1] - stations[0]))


def area_within(tris, origin, axis, lo, hi):
	# The area of the triangles ((N, 3, 3), source coordinates) whose middles
	# lie between lo and hi along a line from origin
	s = (tris.mean(1) - origin) @ axis
	t = tris[(s > lo) & (s < hi)]
	return float(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2)


def corners(outline, turn=20.0):
	# How many corners a closed outline ([x, y] points, its first repeated
	# last or not) turns through by more than `turn` degrees, the points along
	# its sides (a cut's segments meet there) passed over
	flat = np.asarray(outline, float)
	flat = flat[:-1] if np.allclose(flat[0], flat[-1]) else flat
	edges = np.roll(flat, -1, 0) - flat
	edges = edges[np.linalg.norm(edges, axis=1) > 1e-6]
	heading = np.arctan2(edges[:, 1], edges[:, 0])
	return int((np.abs(np.angle(np.exp(1j * (np.roll(heading, -1) - heading)))) > math.radians(turn)).sum())


def heights(tris, stations, buttlines, tilt=False):
	# A top-down height map: the highest waterline of the triangles (source
	# coordinates, (N, 3, 3)) over each (buttline, station) cell, NaN where
	# none. With tilt, also each cell's cosine of the slope of the triangle
	# that gives its height
	H = np.full((len(buttlines), len(stations)), np.nan)
	C = np.full_like(H, np.nan)
	s0, b0 = stations[0], buttlines[0]
	ds, db = stations[1] - stations[0], buttlines[1] - buttlines[0]
	keep = (tris[..., 0].max(1) >= stations[0]) & (tris[..., 0].min(1) <= stations[-1]) & (tris[..., 2].max(1) >= buttlines[0]) & (tris[..., 2].min(1) <= buttlines[-1])
	for t in tris[keep]:
		a, b, c = t[:, [0, 2]]
		i0 = max(int(np.floor((min(a[0], b[0], c[0]) - s0) / ds)), 0)
		i1 = min(int(np.ceil((max(a[0], b[0], c[0]) - s0) / ds)), len(stations) - 1)
		j0 = max(int(np.floor((min(a[1], b[1], c[1]) - b0) / db)), 0)
		j1 = min(int(np.ceil((max(a[1], b[1], c[1]) - b0) / db)), len(buttlines) - 1)
		if i1 < i0 or j1 < j0:
			continue
		gx, gy = np.meshgrid(stations[i0 : i1 + 1], buttlines[j0 : j1 + 1])
		v0, v1 = b - a, c - a
		d = v0[0] * v1[1] - v0[1] * v1[0]
		if abs(d) < 1e-12:
			continue
		px, py = gx - a[0], gy - a[1]
		u = (px * v1[1] - py * v1[0]) / d
		v = (v0[0] * py - v0[1] * px) / d
		inside = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
		h = t[0, 1] + u * (t[1, 1] - t[0, 1]) + v * (t[2, 1] - t[0, 1])
		sub = H[j0 : j1 + 1, i0 : i1 + 1]
		take = inside & ~(sub >= h)
		H[j0 : j1 + 1, i0 : i1 + 1] = np.where(take, h, sub)
		if tilt:
			n = np.cross(t[1] - t[0], t[2] - t[0])
			C[j0 : j1 + 1, i0 : i1 + 1] = np.where(take, abs(n[1]) / np.linalg.norm(n), C[j0 : j1 + 1, i0 : i1 + 1])
	return (H, C) if tilt else H


def shoelace(loop):
	# a closed 2D loop's area
	x, y = loop[:, 0], loop[:, 1]
	return abs((x[:-1] * y[1:] - x[1:] * y[:-1]).sum()) / 2


# The airframe's closed shells, the parts that must lie inside them at rest
# (stowed, or under the canopy), and the panels that lie flush on the skin
# with the side they face
HULL = ["fuselage", "lex_left", "lex_right", "inlet_left", "inlet_right", "wing_inner_left", "wing_inner_right", "canopy", "windscreen",
	"fin_left", "fin_right",
	# and the parts on the skin, where the hidden faces under them are gone
	"fairings_left", "fairings_right", "fairing_upper_left", "fairing_upper_right", "nose_tip", "lex_foot_left", "lex_foot_right", "fin_root_left", "fin_root_right", "fin_fairing_left", "fin_fairing_right", "keel", "fairing_cheek_left", "fairing_cheek_right",
	"antenna_chin", "antenna_dome", "antenna_dorsal", "antenna_spine", "antenna_ventral", "blade_nose", "temperature", "scoops_nacelle", "aoa_left", "aoa_right",
	"pitot_left", "pitot_right", "splitter_left", "splitter_right", "lex_fence_left", "lex_fence_right",
	"formation_body_left", "formation_body_right", "formation_fin_left", "formation_fin_right", "formation_left", "formation_right",
	"formation_tip_left", "formation_tip_right", "formation_undertip_left", "formation_undertip_right",
	"gun_fairing", "gun_cover", "antenna_shoulder_left", "antenna_shoulder_right", "antenna_seal_left", "antenna_seal_right"]
STOWED = [f"gear_{leg}_{piece}" for leg in ("left", "right", "nose") for piece in ("strut", "oleo", "wheel")] + [
	f"gear_{leg}_{piece}" for leg in ("left", "right") for piece in ("axle", "shock", "shock_can", "shock_piston", "brace", "brace_upper", "brace_fittings", "spool", "link", "crank", "casting", "rod", "tie", "tie_rod")] + ["gear_nose_brace", "gear_nose_brace_rod", "gear_nose_holdback"] + [
	"launch_bar", "gear_nose_lamps", "gear_nose_block", "lamp_gear_nose", "lamp_approach_green", "lamp_approach_amber", "lamp_approach_red", "probe", "probe_brace_upper", "probe_brace_lower", "lamp_probe",
	"speedbrake_actuator", "speedbrake_actuator_middle", "speedbrake_actuator_inner", "speedbrake_hose", "speedbrake_lug"]
# (the simple cockpit and pilot are held inside the hull by their own row,
# layout.cockpit's sections: their parts hug the glass, where a ray along an
# axis can slip through a seam of the hull's at the canopy's arch or its
# centreline and call a point inside it outside)
# how far a door's outer face stands off the skin it was cut from (build.py
# cut(): on it, flush; the probe's doors, a loft over the skin's rings, 0.15
# in off), and its inner face, or a well's wall's foot, inside it (UNDER)
PROUD = {"probe_door": 0.15, "probe_door_forward": 0.15}
UNDER = 0.1
# the doors whose edges are red, or the main gear's inner ones' dark (edged()),
# below a band of the outer face's paint (build.py cut()'s edge), each with its
# depth, in; the forward nose doors' and the main gear's outer ones' only along
# the seam they close on, their other edges white
_doors = FACTS["layout"]["gear"]["doors"]
EDGED = {"gear_door_inner_left": _doors["inner"]["forward"]["edge"], "gear_door_inner_right": _doors["inner"]["forward"]["edge"],
	"gear_door_outer_left": _doors["outer"]["edge"], "gear_door_outer_right": _doors["outer"]["edge"],
	"gear_nose_door_left": _doors["forward"]["depth"], "gear_nose_door_right": _doors["forward"]["depth"], "gear_nose_door_long": _doors["long"]["depth"]}
def edged(name):
	return "rubber" if name.startswith("gear_door_inner") else "edge"


# the drag brace's door is a tray: its rim's inside red, the walls standing in it
# white and the floor between them bare metal (layout.gear legs nose actuator)
TRAY = "gear_nose_door_brace"
# the finishes a leg's parts may show beside white and chrome, by its name
# less its side: hoses, seals, brackets and hollow pins' bores (layout.gear
# legs castings), the main shock's black body and its red label
_beside = {"strut": ("hub", "rubber"), "oleo": ("rubber",), "shock": ("red",), "shock_piston": ("rubber",), "brace_fittings": ("hub",), "axle": ("rubber",)}
LEG_FINISHES = {f"gear_{piece}": ("white", "chrome", *extra) for piece, extra in _beside.items()}
LEG_FINISHES.update({"gear_nose_strut": ("white", "chrome", "hub", "rubber"), "gear_nose_block": ("white", "hub", "rubber"), "gear_nose_brace_rod": ("white", "chrome", "hub", "rubber"),
	"gear_nose_brace": ("white", "chrome", "rubber"), "gear_nose_lamps": ("white", "hub"), "gear_nose_latch": ("white", "hub"), "gear_door_pad": ("white", "rubber"), "gear_door_lip": ("edge",), "gear_nose_aerial": ("white", "hub", "rubber", "paint"), "launch_bar": ("white", "hub", "rubber")})
# a part closed by another its left twin does without: the right fin's upper
# pod's aft end lies under the tail light's lens, its hidden faces gone
# A door's outer face (Jet.plugs()): what turns by less than PLIANT from one
# triangle to the next, deg (its edges, drawn in or square, turn by 60 and
# more), and holds more than OUTER of the largest such face's area, which a
# fitting on the door does not
PLIANT, OUTER = 45, 0.1
CLOSED = {"pod_right": ("lamp_position_tail",)}
LIPPED = ("gear_nose_door_left", "gear_nose_door_right", "gear_door_outer_left", "gear_door_outer_right")
EDGE_BAND = 0.1
FLUSH = [("speedbrake", False), ("gear_nose_door_left", True), ("gear_nose_door_right", True), ("gear_nose_door_long", True), ("gear_nose_door_brace", True),
	("gear_door_inner_left", True), ("gear_door_inner_right", True), ("gear_door_strip_left", True), ("gear_door_strip_right", True), ("gear_door_outer_left", True), ("gear_door_outer_right", True), ("probe_door", False), ("probe_door_forward", False)]
# The parts with no twin that stand to one side (what the canopy carries: the
# chart light on its left, the LOCK and SHOOT lights' box on its right; its
# actuator an inch to port; the fins' pods, the left's topmost longer: layout.pods
# measures each side's); every
# other one is symmetric about the centreline
# a store part's name, its station and its side of a twin (the contract's Stores)
STATION = re.compile(r"^((?:pylon|rack|rail|launcher|ejector|tank|brace))_([1-9])([a-d]?)$")
ONE_SIDED = {"gun_cover", "probe_lock", "antenna_dome", "antenna_ventral", "temperature", "vent_belly", "gear_nose_door_long", "gear_nose_lamps", "gear_nose_block", "lamp_gear_nose", "lamp_approach_green", "lamp_approach_amber", "lamp_approach_red", "lamp_position_tail", "pod_left", "pilot", "cockpit_canopy", "canopy_actuator", "canopy_actuator_tube", "gear_nose_aerial", "gear_nose_door_left", "gear_nose_latch_left", "probe", "probe_brace_upper", "probe_brace_lower", "lamp_probe", "probe_door", "probe_door_forward", "scoop", "scoop_cabin", "speedbrake_hose", "well_probe"}
# Each well (layout.wells): the doors that close its opening and the parts it
# holds at rest
WELLS = {f"main_{side}": ([f"gear_door_{d}_{side}" for d in ("inner", "strip", "outer")], [f"gear_{side}_{p}" for p in ("strut", "oleo", "wheel", "axle", "shock", "shock_can", "shock_piston", "brace", "brace_upper", "brace_fittings", "spool", "link", "crank", "casting", "rod", "tie", "tie_rod")] + [f"gear_door_pad_{side}"]) for side in ("left", "right")}
WELLS["nose"] = (["gear_nose_door_left", "gear_nose_door_right", "gear_nose_door_long", "gear_nose_door_brace"], ["gear_nose_strut", "gear_nose_oleo", "gear_nose_wheel", "gear_nose_brace", "gear_nose_brace_rod",
	"gear_nose_door_ramp", "gear_nose_lamps", "gear_nose_block", "lamp_gear_nose", "lamp_approach_green", "lamp_approach_amber", "lamp_approach_red", "launch_bar", "gear_nose_holdback", "gear_nose_latch_left", "gear_nose_latch_right"])
WELLS["speedbrake"] = (["speedbrake"], ["speedbrake_actuator", "speedbrake_actuator_middle", "speedbrake_actuator_inner", "speedbrake_hose", "speedbrake_lug"])
WELLS["probe"] = (["probe_door", "probe_door_forward"], ["probe_lock", "probe", "probe_brace_upper", "probe_brace_lower", "lamp_probe"])
# The gear's parts that meet by design, neither carrying the other: a side
# brace's foot on its bolt, a connecting link's end on its bell crank's pin,
# the spool on the clevis's lugs and the brace's foot in the spool's block,
# the bell crank's boss on its bracket and the bracket and the trailing arm
# both on the arm's pivot boss, the shock absorber's can on its eye at the
# arm's end where the axle's stub begins, the nose drag brace's eye on the
# web's pin, the nose block on the post, the nose lamps' lenses in their
# housing, the speedbrake actuator's eye on its lug's pin, the hook's
# hold-down damper on its trunnion in the keel's pivot fitting and the skin
# and its piston in its cylinder, the fitting, which turns with the hook's
# swing, up inside the skin (clearance(): each seat taken stowed, the swing's
# at a stop); the canopy's actuator's foot on its pin in the deck's bracket;
# the planing linkage's upper rod's foot against the bell crank's boss, on one
# bracket, its lower rod's eye on the bracket's pin, and that rod's far bracket
# round the arm's end, where the axle's housing turns
JOINED = [(f"gear_{side}_{a}", f"gear_{side}_{b}") for side in ("left", "right") for a, b in (("casting", "brace"), ("casting", "spool"), ("spool", "brace"), ("crank", "link"), ("crank", "tie"), ("casting", "crank"),
	("casting", "oleo"), ("shock_can", "oleo"), ("shock_can", "axle"), ("casting", "tie"), ("casting", "rod"), ("tie", "tie_rod"), ("rod", "tie_rod"), ("rod", "axle"))] + [("gear_nose_strut", "gear_nose_brace_rod"), ("gear_nose_strut", "gear_nose_block")] + [
	("gear_nose_lamps", lens) for lens in ("lamp_gear_nose", "lamp_approach_green", "lamp_approach_amber", "lamp_approach_red")] + [
	("speedbrake_lug", "speedbrake_actuator_inner")] + [("hook_rod", "hook_swing"), ("hook_rod", "fuselage"), ("hook_rod", "hook_piston"),
	("hook_piston", "hook_swing"), ("hook_piston", "fuselage"), ("hook_swing", "fuselage")] + [("canopy_actuator", "cockpit_panels"), ("probe_brace_upper", "probe_brace_lower")]
# a joint not made at its sweep's first pose, and the drive's value where it
# is: the lower rod's eye stands off the bracket's pin as the arm hangs in
# flight, and comes on it only while the arm is drawn up part-way (clearance())
MADE = {frozenset((f"gear_{side}_casting", f"gear_{side}_rod")): 0.35 for side in ("left", "right")}
# designed contacts whose crossing stays put in the named part's frame rather
# than the moving part's: the hook's damper's piston sliding in its cylinder,
# out through the skin and its pivot fitting (clearance())
SEATED = {frozenset(("hook_rod", "hook_piston")): "hook_rod", frozenset(("hook_piston", "fuselage")): "fuselage", frozenset(("hook_piston", "hook_swing")): "hook_swing"}
# how far a moving part's surface stands back from what it passes, in: each
# is pulled in by this before the crossings are sought (clearance())
SEAM = 0.1
# the steepest a casting's section may grow or shrink along it, in of its
# equivalent radius (the radius of a circle of its area) an inch: the hook's
# point flaring from its shank into its body (layout.hook head)
FLARE = 0.5
# Crossings signed off as hidden inside a main bay (user, 2026-11-14): the main
# shock absorber's white upper cylinder runs on up its line past its pin, the
# boss where it meets the skin, into the bay as far as its piston's travel
# needs, and the connecting link beside it passes through that hidden part;
# only above the pin, each pair's crossings in the shock's own frame
OVERLAPS = {frozenset((f"gear_{side}_{a}", f"gear_{side}_link")): f"gear_{side}_shock" for side in ("left", "right") for a in ("shock", "shock_piston")}
# A crossing signed off on the main leg's path (user, 2026-11-16, layout.motion
# braces): the side brace's foot's clevis, from its lower lug down the bolt to
# the end (layout.motion braces side foot), passes through the open inner door
# and the skin at the bay's edge mid-stroke. Only those points of the casting
# count as its, by how far down the foot's bolt they lie, along the spool's own
# line
FOOTED = {frozenset((f"gear_{side}_casting", other)): f"gear_{side}_spool" for side in ("left", "right") for other in (f"gear_door_inner_{side}", "fuselage")}
# and, since the leg was folded again (2026-12-26), the spool's body on that
# bolt, between the clevis's lugs, passes through the open inner door from
# 0.8 in short of the lower lug on
FOOTED.update({frozenset((f"gear_{side}_spool", f"gear_door_inner_{side}")): f"gear_{side}_spool" for side in ("left", "right")})
# how far short of the lower lug each part's crossing may start, in
SHORT = {"casting": 0.2, "spool": 0.9}


def afoot(pair, down, lower):
	# Whether each hit of a FOOTED pair, `down` the foot's bolt from the
	# spool's hinge (in), is the crossing signed off: from its part's own
	# start on, `lower` where the lower lug begins
	part = next(p for p in SHORT if any(name.endswith("_" + p) for name in pair))
	return np.asarray(down) >= lower - SHORT[part]


# The main legs stand up through their bays' roofs into the inlet ducts, out of
# sight (layout.inlet duct over, which bounds how far at rest): what a leg's
# part meets of its own side's bay and duct counts only under the roof, less
# this, in
ROOFED = 0.3


def roofs(points):
	# A main bay's roof by station, from its points (FS, WL, BL): the highest
	# at each ring over the leg's place, clear of the walls
	inside = points[(np.abs(points[:, 2]) > 8.0) & (np.abs(points[:, 2]) < 34.0)]
	stations = np.unique(inside[:, 0].round(2))
	return stations, np.array([inside[np.abs(inside[:, 0] - s) < 0.02][:, 1].max() for s in stations])


def overhead(pair, hits, tops):
	# Whether each hit (FS, WL, BL) of a pair of parts is a main leg's part
	# meeting its own side's bay or duct over the bay's roof; `tops` each
	# side's roofs()
	for side, (stations, heights) in tops.items():
		leg = [n for n in pair if n.startswith(f"gear_{side}_")]
		if leg and set(pair) - set(leg) <= {f"well_main_{side}", f"inlet_{side}"} and len(leg) == 1:
			return hits[:, 1] > np.interp(hits[:, 0], stations, heights) - ROOFED
	return np.zeros(len(hits), bool)


def ducted(name, points, hull, tops):
	# Which points (FS, WL, BL) of a part, outside the airframe, stand in the
	# inlet duct, open only ahead: a main leg's, over its own bay's roof, the
	# airframe over, under and to each side of them (layout.inlet duct over);
	# `tops` each side's roofs()
	side = re.match("gear_(left|right)_", name)
	if not side:
		return np.zeros(len(points), bool)
	stations, heights = tops[side[1]]
	return (points[:, 1] > np.interp(points[:, 0], stations, heights) - ROOFED) & enclosed(points, hull, (1, 2))


# how near a gear joint's keys read its turn, deg (build.py KEYED)
KEYED = math.degrees(0.0005)


def paced(rows, up, swing):
	# How far a part's turn may read off its schedule, `rows` of [share of the
	# leg's swing up, deg], at the row at `up`, deg: what it turns, at the
	# faster of its paces either side, in the slack two joints' keys leave in
	# the leg's own swing, deg, that says which share it is at
	paces = [abs(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(rows, rows[1:]) if up in (a[0], b[0])]
	return max(paces) * 2 * KEYED / swing


# how far from its hinge line a door's crossings of the skin round it are the
# hinge's own (its fittings, and the relief the skin is cut back by): the
# inner main doors turn about axes 1-2 in inside the skin (layout.gear doors),
# and the forward door's inboard edge, cast from the views from below, lies
# inboard of its fitted axis (2.3 in at the front corner, 0.3 at the aft), so
# that edge turns through the belly 2.0-2.4 in from the axis (FS 470-499)
HINGE = 2.5


def enclosed(points, tris, axes=(0, 1, 2)):
	# Whether each point (N, 3) is enclosed by the triangles (M, 3, 3): a ray
	# along each of the axes, both ways, meets one of them
	out = np.ones(len(points), bool)
	lo, hi = tris.min(1), tris.max(1)
	for axis in axes if len(points) else ():
		u, v = [i for i in range(3) if i != axis]
		# the triangles that can lie across this part's rays at all
		box = (lo[:, u] <= points[:, u].max()) & (hi[:, u] >= points[:, u].min()) & (lo[:, v] <= points[:, v].max()) & (hi[:, v] >= points[:, v].min())
		t, tl, th = tris[box], lo[box], hi[box]
		a, b, c = t[:, 0], t[:, 1], t[:, 2]
		d = (b[:, u] - a[:, u]) * (c[:, v] - a[:, v]) - (c[:, u] - a[:, u]) * (b[:, v] - a[:, v])
		flat = np.abs(d) < 1e-12
		d = np.where(flat, 1, d)
		for k, p in enumerate(points):
			if not out[k]:
				continue
			near = ~flat & (tl[:, u] <= p[u]) & (th[:, u] >= p[u]) & (tl[:, v] <= p[v]) & (th[:, v] >= p[v])
			if not near.any():
				out[k] = False
				continue
			an, bn, cn, dn = a[near], b[near], c[near], d[near]
			s = ((p[u] - an[:, u]) * (cn[:, v] - an[:, v]) - (cn[:, u] - an[:, u]) * (p[v] - an[:, v])) / dn
			r = ((bn[:, u] - an[:, u]) * (p[v] - an[:, v]) - (p[u] - an[:, u]) * (bn[:, v] - an[:, v])) / dn
			inside = (s >= 0) & (r >= 0) & (s + r <= 1)
			depth = an[:, axis] + s * (bn[:, axis] - an[:, axis]) + r * (cn[:, axis] - an[:, axis]) - p[axis]
			out[k] = (inside & (depth > 0)).any() and (inside & (depth < 0)).any()
	return out


# Oblique rays, none along an axis or in a plane the builds' faces lie in
OBLIQUE = np.array([[0.577, 0.601, 0.552], [-0.432, 0.742, -0.513], [0.811, -0.322, 0.488], [-0.263, -0.579, 0.772],
	[0.659, 0.207, -0.723], [-0.705, -0.461, -0.539], [0.134, -0.911, -0.390]])


def crossed(point, tris):
	# Whether a point lies inside closed triangles (source coordinates): an
	# odd count of crossings along most of the oblique rays
	a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
	e1, e2 = b - a, c - a
	odd = 0
	for d in OBLIQUE / np.linalg.norm(OBLIQUE, axis=1)[:, None]:
		q = np.cross(d, e2)
		det = (e1 * q).sum(1)
		ok = np.abs(det) > 1e-12
		inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
		s = point - a
		u = (s * q).sum(1) * inv
		w = np.cross(s, e1)
		v = (w @ d) * inv
		t = (e2 * w).sum(1) * inv
		odd += int((ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)).sum()) % 2
	return odd > len(OBLIQUE) // 2


def escaped(points, tris):
	# Which points lie outside closed triangles (source coordinates): those an
	# axis ray finds outside, judged again by their crossings along oblique
	# rays, since an axis ray can run down a seam where two parts meet
	out = ~enclosed(points, tris)
	out[out] = [not crossed(p, tris) for p in points[out]]
	return out


def smoothed(tris, normals):
	# Which smooth face each triangle belongs to, a number each: those joined
	# across shared sides that turn by less than PLIANT there
	sides = {}
	for k, tri in enumerate(tris):
		corners = [tuple(np.round(v / FRAME.unit, 3)) for v in tri]
		for i in range(3):
			sides.setdefault(frozenset((corners[i], corners[(i + 1) % 3])), []).append(k)
	face = list(range(len(tris)))

	def top(k):
		while face[k] != k:
			face[k] = face[face[k]]
			k = face[k]
		return k
	for first, *others in sides.values():
		for k in others:
			if normals[first] @ normals[k] > math.cos(math.radians(PLIANT)):
				face[top(k)] = top(first)
	return np.array([top(k) for k in range(len(tris))])


def outline(jet, name, normals=False):
	# A closed door's outline moved back to the skin it was cut from: its
	# outer face's edges no other face of it shares, every quarter inch along
	# them, moved in as plugs() moves its corners; not where two of its
	# panels, cut from the skin one by one, meet (the door goes on past the
	# edge there: just across it from its own face lies another of its
	# faces). Model frame; with `normals`, also the outward normal of the
	# face each point's edge bounds, in source coordinates
	t, moved = jet.faces(name), jet.plugs([name])
	key = lambda v: tuple(np.round(v, 7))
	back = {key(v): w for tri, shifted in zip(t, moved) for v, w in zip(tri, shifted)}
	count, owner = {}, {}
	for k_, tri in enumerate(t):
		for i in range(3):
			e = tuple(sorted((key(tri[i]), key(tri[(i + 1) % 3]))))
			count[e] = count.get(e, 0) + 1
			owner[e] = k_
	faces_ = FRAME.source(t.reshape(-1, 3)).reshape(-1, 3, 3)
	facing = outward(faces_)
	points, across, ups = [], [], []
	for e, k in count.items():
		if k != 1:
			continue
		a, b = back[e[0]], back[e[1]]
		a_, b_ = FRAME.source(np.array([e[0], e[1]]))
		face = faces_[owner[e]]
		away = np.cross(b_ - a_, np.cross(face[1] - face[0], face[2] - face[0]))
		away /= np.linalg.norm(away)
		if away @ (face.mean(0) - (a_ + b_) / 2) > 0:
			away = -away
		steps = max(1, int(np.ceil(np.linalg.norm(b - a) / (0.25 * FRAME.unit))))
		for f in np.linspace(0, 1, steps + 1):
			points.append(a + (b - a) * f)
			across.append(a_ + (b_ - a_) * f + away * 0.05)
			ups.append(facing[owner[e]])
	if not points:
		raise ValueError(f"{name} has no outline")
	kept = closest(np.array(across), faces_) >= 0.02
	points, ups = np.array(points)[kept], np.array(ups)[kept]
	if not len(points):
		raise ValueError(f"{name} has no outline")
	return (points, ups) if normals else points


def gap(facts=None):
	# The opening the long nose door leaves ahead of the drag brace's door, which
	# nothing closes (layout.gear legs nose actuator door bend): its plan's
	# corners, [FS, BL], the long door's aft edge first
	gear = (facts or FACTS)["layout"]["gear"]
	(_, inboard), (_, outboard) = gear["doors"]["long"]["hinge"], gear["doors"]["long"]["free"]
	bend = gear["legs"]["nose"]["actuator"]["door"]["bend"]
	return [list(outboard), list(inboard), [bend, inboard[1]], [bend, outboard[1]]]


def beside_gap(points, reach=0.15):
	# which of the points (source coordinates) stand on the edge of the gap
	# behind the long nose door, where no panel meets the door
	(f0, b0), (f1, b1), (bend, _), _ = gap()
	points = np.asarray(points, float)
	front = f0 + (f1 - f0) * (points[:, 2] - b0) / (b1 - b0)
	along = (points[:, 2] > min(b0, b1) - reach) & (points[:, 2] < max(b0, b1) + reach) & (points[:, 1] < 95)
	return along & ((np.abs(points[:, 0] - front) < reach) | (np.abs(points[:, 0] - bend) < reach))


def lid(jet, step=0.5):
	# The skin the gap behind the long nose door would have (model frame): from
	# the door's aft edge straight back to the edge the skin and the drag
	# brace's door start again at, each at the height it was built at
	(f0, b0), (f1, b1), (bend, _), _ = gap()
	near = FRAME.source(np.concatenate([jet.opened(), jet.plugs(["gear_nose_door_long", "gear_nose_door_brace"])]).reshape(-1, 3)).reshape(-1, 3, 3)
	near = near[(near[..., 0].max(1) > f0 - 5) & (near[..., 0].min(1) < bend + 5) & (near[..., 1].max(1) < 95) & (np.abs(near[..., 2]).min(1) < 12)]

	def low(fs, bl):
		# the lowest face over a point of the plan
		a, u, v = near[:, 0][:, [0, 2]], (near[:, 1] - near[:, 0])[:, [0, 2]], (near[:, 2] - near[:, 0])[:, [0, 2]]
		d = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
		ok = np.abs(d) > 1e-9
		p = np.array([fs, bl]) - a[ok]
		s, t = (p[:, 0] * v[ok, 1] - p[:, 1] * v[ok, 0]) / d[ok], (u[ok, 0] * p[:, 1] - u[ok, 1] * p[:, 0]) / d[ok]
		inside = (s > -1e-6) & (t > -1e-6) & (s + t < 1 + 1e-6)
		if not inside.any():
			raise KeyError(f"no skin at FS {fs:.2f}, BL {bl:.2f} beside the gap behind the long nose door")
		q = near[ok][inside]
		return float((q[:, 0, 1] + s[inside] * (q[:, 1, 1] - q[:, 0, 1]) + t[inside] * (q[:, 2, 1] - q[:, 0, 1])).min())
	rows = []
	for bl in np.linspace(b0, b1, int(math.ceil(abs(b1 - b0) / step)) + 1):
		front = f0 + (f1 - f0) * (bl - b0) / (b1 - b0)
		within = min(max(bl, min(b0, b1) + 0.02), max(b0, b1) - 0.02)
		rows.append(([front, low(front - 0.03, within), bl], [bend, low(bend + 0.03, within), bl]))
	tris = [t for (a, b), (c, d) in zip(rows, rows[1:]) for t in ((a, b, c), (b, d, c))]
	return FRAME.model(np.array(tris, float).reshape(-1, 3)).reshape(-1, 3, 3)


def seams(jet, name):
	# A closed door's seam as segments (M, 2, 3) in source coordinates: its
	# outer face's edges no other face of it shares, moved back to the skin
	# (outline()), but for those just across which another of its faces lies,
	# where its next panel goes on (build.py cut() lays no seam there)
	t, moved = jet.faces(name), jet.plugs([name])
	key = lambda v: tuple(np.round(v, 7))
	back = {key(v): w for tri, shifted in zip(t, moved) for v, w in zip(tri, shifted)}
	count, owner = {}, {}
	for k_, tri in enumerate(t):
		for i in range(3):
			e = tuple(sorted((key(tri[i]), key(tri[(i + 1) % 3]))))
			count[e] = count.get(e, 0) + 1
			owner[e] = k_
	faces_ = FRAME.source(t.reshape(-1, 3)).reshape(-1, 3, 3)
	out, across = [], []
	for e, k in count.items():
		if k != 1:
			continue
		a_, b_ = FRAME.source(np.array([e[0], e[1]]))
		face = faces_[owner[e]]
		away = np.cross(b_ - a_, np.cross(face[1] - face[0], face[2] - face[0]))
		away /= np.linalg.norm(away)
		if away @ (face.mean(0) - (a_ + b_) / 2) > 0:
			away = -away
		out.append(FRAME.source(np.array([back[e[0]], back[e[1]]])))
		across.append((a_ + b_) / 2 + away * 0.05)
	if not out:
		raise ValueError(f"{name} has no outline")
	return np.array(out)[closest(np.array(across), faces_) >= 0.02]


# Each side's hinged surfaces after the fixed panel they are cut from
# (build.py HINGED): a seam two surfaces share is drawn by the one first here
HINGED = [("wing_inner", ("flap_leading_inner", "flap_leading_outer", "flap_trailing", "aileron", "wing_outer")), ("fin", ("rudder",))]


def hinged(jet, families=None):
	# Each hinged surface's seam as built.py hinges() draws it: its edges
	# between a triangle lying on the panel it was cut from or on a surface
	# after it (HINGED; the triangle's middle within a hundredth of an inch
	# of one) and a triangle in the open (finish.bordering()), as {surface:
	# (segments (M, 2, 3), normals (M, 3))} in source coordinates, each
	# segment with its open triangle's outward normal; of other families
	# than HINGED if given
	key = ("hinged", repr(families))
	if key not in jet.cache:
		finish = finishing()
		rest = jet.model.parts(verify.pose(jet.joints, {}))
		out = {}
		for fixed, surfaces in families or HINGED:
			for side in ("left", "right"):
				family = [f"{fixed}_{side}"] + [f"{s}_{side}" for s in surfaces]
				missing = [n for n in family if n not in rest]
				if missing:
					raise KeyError(f"not built: {missing}")
				tris = {n: FRAME.source(rest[n].reshape(-1, 3)).reshape(-1, 3, 3) for n in family}
				for k, name in enumerate(family[1:], 1):
					t = tris[name]
					drawn = {family[0], *family[k + 1:]}
					centres = t.mean(1)
					on = {n: closest(centres, tris[n]) < 0.01 for n in family if n != name}
					lying = np.where(np.any([on[n] for n in drawn], 0), 1, np.where(np.any(list(on.values()), 0), -1, 0))
					index = {}
					faces = [[index.setdefault(tuple(np.round(v, 5)), len(index)) for v in tri] for tri in t]
					corners = np.zeros((len(index), 3))
					for v, i in index.items():
						corners[i] = v
					owners = {}
					for j, f in enumerate(faces):
						for i in range(3):
							owners.setdefault(tuple(sorted((f[i], f[(i + 1) % 3]))), []).append(j)
					edges = finish.bordering(faces, lying.tolist())
					if not edges:
						raise ValueError(f"{name} lies against none of {sorted(drawn)}: no seam round it")
					open_ = [next(j for j in owners[e] if lying[j] == 0) for e in edges]
					laid_, order = finish.settled([[corners[a], corners[b]] for a, b in edges])
					out[name] = (laid_, outward(t[open_])[order])
		jet.cache[key] = out
	return jet.cache[key]


TONES = {}


WEAR = {}


def photographed(points, normals):
	# The photos' fine detail build.py lays (grained(), layout.paint.grain) at
	# points of the skin, source coordinates: a factor a point, and how far a
	# photo read the skin there, 0 to 1
	spec = FACTS["layout"]["paint"].get("grain")
	if not spec:
		return np.ones(len(points)), np.zeros(len(points))
	return finishing().grained(points, normals, sheet("grain"), spec, sheet("wear"), FACTS["layout"]["paint"]["wear"], sheet("inner") if "inner" in spec else None)


def shown(points, normals):
	# What build.py lays from the photos, their wear (worn(), layout.paint.wear)
	# by their fine detail (photographed()), at points of the skin, source
	# coordinates, a factor a point
	spec = FACTS["layout"]["paint"].get("wear")
	if not spec:
		return np.ones(len(points))
	return finishing().worn(points, normals, sheet("wear"), spec) * photographed(points, normals)[0]


def sheet(name):
	# A sheet read off the photos beside this file (wear.png, grain.png, inner.png)
	if name not in WEAR:
		from PIL import Image
		WEAR[name] = np.asarray(Image.open(HERE / (name + ".png")))
	return WEAR[name]


def laid(jet, points, normals):
	# The photos' wear and detail (shown()) by the panels' tones build.py lays (weathering(), finish.tones()) at points
	# (N, 3) on skin of the normals given, source coordinates: stepping across
	# the lines layout.panels gives, each keyed by its place among them
	# (build.py given_lines()), and each closed door's and hinged surface's
	# seam, keyed by its name (finish.named()); in Blender's axes, whose
	# handedness decides which side of a line steps up
	finish = finishing()
	wear = FACTS["layout"]["weathering"]
	if jet.path not in TONES:
		given = given_lines(FACTS["layout"]["panels"])
		segments = [np.array([(a, b) for l in given for a, b in zip(l, l[1:])], float)]
		keys = [np.concatenate([np.full(len(l) - 1, k) for k, l in enumerate(given)])]
		for name, _ in FLUSH:
			if jet.has(name):
				door = seams(jet, name)
				segments.append(door)
				keys.append(np.full(len(door), finish.named(name)))
		for name, (seam_, _) in hinged(jet).items():
			segments.append(seam_)
			keys.append(np.full(len(seam_), finish.named(name)))
		segments, keys = np.concatenate(segments), np.concatenate(keys)
		TONES[jet.path] = (segments, finish.joined(segments, keys))
	segments, chains = TONES[jet.path]
	blender = lambda v: np.stack([-v[..., 0], -v[..., 2], v[..., 1]], -1)
	tones = finish.tones(blender(np.asarray(points, float)), blender(np.asarray(normals, float)), blender(segments), chains, wear["tone"], wear["reach"])
	# the dirt along each, which comes and goes by its place on the jet
	middle = np.array([FRAME.origin[0], 0.0, -FRAME.origin[1]])
	return shown(points, normals) * tones * finish.grimed(blender(np.asarray(points, float)) + middle, blender(segments) + middle, wear["seams"])


def rim(jet, name):
	# How far a closed door's outline, moved back to the skin it was cut
	# from, stands off what closes the skin round it, at its furthest, in
	# inches: the skin as built, with the gun's plate, behind which the probe's
	# forward door starts, and the cover behind it, which the door rises beside, and where it borders another
	# door, that door's closed face moved back the same way
	points = outline(jet, name)
	skin = np.concatenate([jet.opened(), jet.plugs([n for n, _ in FLUSH if n != name])] + ([jet.parts()[n] for n in ("gun_cover", "gun_fairing")] if name == "probe_door_forward" else []) +
		([lid(jet)] if name in ("gear_nose_door_long", "gear_nose_door_brace") else []))
	lo, hi = points.min(0) - 0.05, points.max(0) + 0.05
	skin = skin[((skin.max(1) >= lo) & (skin.min(1) <= hi)).all(1)]
	return float(closest(FRAME.source(points), FRAME.source(skin.reshape(-1, 3)).reshape(-1, 3, 3)).max())


def depths(jet, name, finish):
	# How deep each corner of a door's faces in a finish lies under its
	# outer face at rest, inches
	t = jet.model.parts(verify.pose(jet.joints, {}), materials=(finish,)).get(name)
	if t is None or not len(t):
		raise KeyError(f"{name} has no faces in {finish}")
	face = FRAME.source(jet.faces(name).reshape(-1, 3)).reshape(-1, 3, 3)
	return closest(FRAME.source(t.reshape(-1, 3)), face)


def stacked(jet, doors):
	# How many points on each door's closed face, its faces' middles and
	# halfway to their corners, more than 0.15 in in from its outline (where
	# neighbours meet), have another of the doors' closed faces on them: two
	# doors cut from one band of skin lie on each other
	count = 0
	for d in doors:
		t = FRAME.source(jet.plugs([d]).reshape(-1, 3)).reshape(-1, 3, 3)
		middle = t.mean(1)
		own = np.concatenate([middle[:, None, :], (middle[:, None, :] + t) / 2], 1).reshape(-1, 3)
		line = FRAME.source(outline(jet, d))
		own = own[np.array([np.linalg.norm(line - p, axis=1).min() for p in own]) > 0.15]
		others = jet.plugs([o for o in doors if o != d])
		if len(own) and len(others):
			count += int((closest(own, FRAME.source(others.reshape(-1, 3)).reshape(-1, 3, 3)) < 0.01).sum())
	return count


# The parts that lie against each other's skin, each pair seen from above,
# below and outboard: where two lie within half an inch of each other, one
# stays on top
SEAMS = [("inlet", "fuselage"), ("lex", "fuselage"), ("lex", "inlet"), ("lex", "wing_inner"), ("wing_inner", "fuselage"), ("flap_leading_inner", "lex")]


def seam(a, b, every, view, step=0.5, near=0.5):
	# The area (square inches) where two parts (triangles, source coordinates)
	# lying within `near` of each other cross back and forth, seen from a view
	# ("above", "below", "outboard" on the right): over their overlap, where
	# either is the outermost of `every` part, two cells in from its edge
	# (where they meet or cross along a line), the cells in which the one
	# mostly beneath stands on top. A near-level crossing shows as a ragged
	# line; one hidden beneath another part, or one crossing steeply, does not
	axes = [0, 2, 1] if view == "outboard" else [0, 1, 2]
	flip = -1.0 if view == "below" else 1.0

	def seen(tris):
		t = tris[..., axes].copy()
		t[..., 1] *= flip
		return t

	a, b, every = seen(a), seen(b), seen(every)
	lo = np.maximum(a.reshape(-1, 3).min(0), b.reshape(-1, 3).min(0))
	hi = np.minimum(a.reshape(-1, 3).max(0), b.reshape(-1, 3).max(0))
	if (hi[[0, 2]] - lo[[0, 2]] < 2 * step).any():
		return 0.0
	stations, across = np.arange(lo[0], hi[0], step), np.arange(lo[2], hi[2], step)
	ha, hb, top = heights(a, stations, across), heights(b, stations, across), heights(every, stations, across)
	d = ha - hb
	zone = np.isfinite(d) & (np.abs(d) < near) & (np.fmax(ha, hb) >= top - 1e-6)
	inner = zone.copy()
	for _ in range(2):
		z = inner.copy()
		inner[1:] &= z[:-1]
		inner[:-1] &= z[1:]
		inner[:, 1:] &= z[:, :-1]
		inner[:, :-1] &= z[:, 1:]
	return float(min((inner & (d > 0)).sum(), (inner & (d < 0)).sum()) * step * step)


def segment_distance(point, segments):
	# A point's (2) distance to the nearest of segments (N, 2, 2)
	a, b = segments[:, 0], segments[:, 1]
	e = b - a
	t = np.clip(((point - a) * e).sum(1) / np.maximum((e * e).sum(1), 1e-12), 0, 1)
	return float(np.linalg.norm(a + t[:, None] * e - point, axis=1).min())


def inside_polygon(point, polygon):
	# Whether a point (2) lies inside a closed polygon (N, 2), by crossings
	x, y = point
	a, b = polygon, np.roll(polygon, -1, axis=0)
	cross = (a[:, 1] > y) != (b[:, 1] > y)
	at = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / np.where(b[:, 1] != a[:, 1], b[:, 1] - a[:, 1], 1)
	return bool(np.count_nonzero(cross & (at > x)) % 2)


def outside(hull, parts):
	# How far the furthest of `parts` (points, FS WL BL) stands outside a
	# station's section `hull` (its segments' ends in pairs, as Jet.cut gives
	# them): past the outermost of the hull's crossings at its waterline on
	# its side, or over the section's top. Only the outermost crossing bounds
	# the section, so a surface inside it (the skin under the canopy's edge)
	# narrows nothing; a point with no crossing on its side at its waterline
	# is left unjudged
	segments = hull.reshape(-1, 2, 3)
	low, high = segments[:, :, 1].min(axis=1), segments[:, :, 1].max(axis=1)
	top, worst = float(hull[:, 1].max()), 0.0
	for wl, bl in parts[:, 1:]:
		if wl > top:
			worst = max(worst, wl - top)
			continue
		across = segments[(low <= wl) & (high >= wl) & (high > low)]
		a, b = across[:, 0], across[:, 1]
		crossings = a[:, 2] + (b[:, 2] - a[:, 2]) * (wl - a[:, 1]) / (b[:, 1] - a[:, 1])
		side = crossings[np.sign(crossings) == (np.sign(bl) or 1)]
		if len(side):
			worst = max(worst, abs(bl) - float(np.abs(side).max()))
	return worst


def inside_segments(point, segments):
	# Whether a point (2) lies inside a closed outline given as segments (N, 2,
	# 2) in any order, by crossings
	x, y = point
	a, b = segments[:, 0], segments[:, 1]
	cross = (a[:, 1] > y) != (b[:, 1] > y)
	at = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / np.where(b[:, 1] != a[:, 1], b[:, 1] - a[:, 1], 1)
	return bool(np.count_nonzero(cross & (at > x)) % 2)


def lines(tris, view, stations, across):
	# The skin's fixed lines seen from a view ("above" and "below": waterline at
	# fixed buttlines; "outboard" on the right: buttline at fixed waterlines),
	# as heights over (across, stations), NaN off the skin
	axes = [0, 2, 1] if view == "outboard" else [0, 1, 2]
	flip = -1.0 if view == "below" else 1.0
	t = tris[..., axes].copy()
	t[..., 1] *= flip
	return heights(t, stations, across) * flip


def bends(H, step, free, jump=0.6):
	# Each line's bend (degrees) at each station, the stations an inch apart:
	# over 4 in either side, and the same again where more than 60% of it lies
	# within 2 in (a crease; else 0: a smooth curve keeps only half its bend in
	# the inner window). Lines are averaged over 3 in first, against the
	# loft's facets, so a sharp kink reads at about five-sixths of its angle;
	# a station counts only where its window is whole and free (one mask, or
	# one per line)
	# of the skin's edges (free), on a face within 35 deg of the view (the
	# surface across the line no steeper than 0.7, step apart) and on one
	# surface (no step over jump inches; None where no step is an edge, so a
	# cliff reads as the bend it is). Returns [(line, station's index, bend, crease)]
	slope = np.abs(np.gradient(H, step, axis=0))
	out = []
	for j in range(1, len(H) - 1):
		raw = H[j]
		h = np.convolve(np.pad(raw, 1, mode="edge"), np.ones(3) / 3, mode="valid")
		for i in range(7, len(raw) - 7):
			w = slice(i - 7, i + 8)
			if not (free[j] if free.ndim == 2 else free)[w].all() or not np.isfinite(H[j - 1:j + 2, w]).all() or (slope[j, w] > 0.7).any() or (jump is not None and (np.abs(np.diff(raw[w])) > jump).any()):
				continue

			def bend(b):
				return math.degrees(math.atan((h[i + b] - h[i]) / b) - math.atan((h[i] - h[i - b]) / b))

			wide, narrow = bend(4), bend(2)
			out.append((j, i, wide, wide if abs(narrow) > 0.6 * abs(wide) else 0.0))
	return out


def turns(h, noise=0.05):
	# A line's turns, as (index, +1 for a hump or -1 for a dip), each standing
	# noise above or below the run either side of it, alternating
	out, kind, best = [], 0, 0
	for i in range(1, len(h)):
		if kind == 0:
			if abs(h[i] - h[0]) > noise:
				kind = 1 if h[i] > h[0] else -1
				best = int(np.argmax(h[:i + 1]) if kind == 1 else np.argmin(h[:i + 1]))
		elif kind * (h[i] - h[best]) > 0:
			best = i
		elif kind * (h[best] - h[i]) > noise:
			out.append((best, kind))
			kind, best = -kind, i
	return out


def arch(points, spread=75.0, spacing=0.05, step=0.25, reach=2):
	# The most a single skin's section (source points, FS WL BL) turns at one
	# place beyond its own curve, in degrees, over the part within `spread`
	# degrees of its top seen from the section's middle: the points taken
	# round that middle in order, those within `spacing` inches of the last
	# kept merged (a face's diagonal cuts it a second time), resampled every
	# `step` inches along it, and each turn between the chords taken against
	# the median of those within `reach` either side. A polygon's corner
	# shows; the section's own curve does not, nor the fold between a thin
	# face's two triangles, a few thousandths of an inch off it, which turned
	# the cut 2-5 deg from one edge to the next all over a smooth arch
	if len(points) < 3:
		return math.inf
	p = np.asarray(points, float)[:, 1:]
	middle = p.mean(axis=0)
	angle = np.degrees(np.arctan2(p[:, 1] - middle[1], p[:, 0] - middle[0]))
	p = p[np.argsort(angle)][np.abs(np.sort(angle)) <= spread]
	kept = [p[0]] if len(p) else []
	for q in p[1:]:
		if np.hypot(*(q - kept[-1])) >= spacing:
			kept.append(q)
	if len(kept) < 3:
		return math.inf
	kept = np.array(kept)
	length = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(kept, axis=0).T))])
	along = np.arange(0.0, length[-1], step)
	if len(along) < 3:
		return math.inf
	q = np.stack([np.interp(along, length, kept[:, 0]), np.interp(along, length, kept[:, 1])], axis=1)
	runs = np.diff(q, axis=0)
	turns = np.degrees(np.diff(np.unwrap(np.arctan2(runs[:, 1], runs[:, 0]))))
	return float(max(abs(t - np.median(turns[max(0, i - reach):i + reach + 1])) for i, t in enumerate(turns)))


def interp(keys, x):
	# a joint's schedule read at x: piecewise linear, held at the ends
	return float(np.interp(x, [k[0] for k in keys], [k[1] for k in keys]))


# The most any one place may bend in swing()'s reading, deg over 8 in: the
# photos' knots scatter 0.3-0.5 in, which asks for no bend at all, and a faired
# bottom reads 1.1-2.2 at its worst; a bump 12 in long reads 2.2 at 0.1 in deep,
# 3.2 at 0.15 and 7.5 at 0.35 (test_check.py SwingTest). The rms rows alone
# passed a crease of 5.9 deg along the main gear bay's edge, and any single kink
BENT = 3.0


def swing(jet, stations, buttlines):
	# How the skin's bottom bends along the stations under each buttline (both
	# sides): its slope over 4 in, that slope's change over the next 8 in
	# (deg), less its own mean over 4 ft, so a steady curve reads 0 and a line
	# bending up and down reads its swing; the rms over every buttline and
	# station, and the largest. The lowest crossing of each buttline below WL
	# 95 in each station's cut of the fuselage, at 1 in steps
	stations = np.asarray(stations, float)
	cuts = [jet.cut(["fuselage"], [s, 100, 0], [1, 0, 0]).reshape(-1, 2, 3) for s in stations]
	out = []
	for b in buttlines:
		for sign in (1.0, -1.0):
			h = np.full(len(stations), np.nan)
			for i, q in enumerate(cuts):
				a, c = q[:, 0], q[:, 1]
				across = (a[:, 2] - sign * b) * (c[:, 2] - sign * b) <= 0
				f = (sign * b - a[across, 2]) / np.where(c[across, 2] != a[across, 2], c[across, 2] - a[across, 2], 1)
				wl = a[across, 1] + f * (c[across, 1] - a[across, 1])
				wl = wl[wl < 95]
				if len(wl):
					h[i] = wl.min()
			if np.isnan(h).any():
				raise KeyError(f"no skin under BL {sign * b:g} at FS {stations[np.isnan(h)][0]:g}")
			slope = np.degrees(np.arctan((h[4:] - h[:-4]) / 4.0))           # at stations[2:-2]
			bend = slope[8:] - slope[:-8]                                   # at stations[6:-6]
			mean = np.array([bend[max(0, i - 24): i + 25].mean() for i in range(len(bend))])
			out.append(bend - mean)
	out = np.concatenate(out)
	return float(np.sqrt(np.mean(out ** 2))), float(np.abs(out).max())


def crosswise(jet, stations, reach):
	# How the skin's bottom bends across the buttlines at each station, from
	# BL -reach to reach: the lowest crossing below WL 95 every inch, its
	# slope over 2 in, that slope's change over the next 2 in (deg); the rms
	# over every place, the largest and where (FS, BL). A soft groove's
	# curve reads a few degrees; a fold, a step or a flat band's edge reads
	# tens
	buttlines = np.arange(-reach, reach + 0.01, 1.0)
	out, worst, where = [], 0.0, None
	for s in stations:
		q = jet.cut(["fuselage"], [s, 100, 0], [1, 0, 0]).reshape(-1, 2, 3)
		a, c = q[:, 0], q[:, 1]
		h = np.full(len(buttlines), np.nan)
		for i, b in enumerate(buttlines):
			hit = (a[:, 2] - b) * (c[:, 2] - b) <= 0
			f = (b - a[hit, 2]) / np.where(c[hit, 2] != a[hit, 2], c[hit, 2] - a[hit, 2], 1)
			wl = a[hit, 1] + f * (c[hit, 1] - a[hit, 1])
			wl = wl[wl < 95]
			if len(wl):
				h[i] = wl.min()
		if np.isnan(h).any():
			raise KeyError(f"no skin under BL {buttlines[np.isnan(h)][0]:g} at FS {s:g}")
		slope = np.degrees(np.arctan((h[2:] - h[:-2]) / 2.0))
		bend = np.abs(slope[2:] - slope[:-2])                        # at buttlines[2:-2]
		out.append(bend)
		k = int(np.argmax(bend))
		if bend[k] > worst:
			worst, where = float(bend[k]), (float(s), float(buttlines[k + 2]))
	out = np.concatenate(out)
	return float(np.sqrt(np.mean(out ** 2))), worst, where


def closest(points, tris, chunk=256, which=False):
	# Each point's distance (N) to the nearest of the triangles (M, 3, 3): the
	# closest point on each triangle by Ericson's regions, taken in his order,
	# each point and triangle keeping the first region it falls in; with
	# `which`, also the nearest triangle's index
	a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
	ab, ac, bc = b - a, c - a, c - b
	safe = lambda v: np.where(v == 0, 1e-20, v)
	out = np.full(len(points), np.inf)
	index = np.zeros(len(points), np.int64)
	for start in range(0, len(points), chunk):
		q = points[start : start + chunk, None, :]
		ap, bp, cp = q - a, q - b, q - c
		d1, d2 = (ab * ap).sum(-1), (ac * ap).sum(-1)
		d3, d4 = (ab * bp).sum(-1), (ac * bp).sum(-1)
		d5, d6 = (ab * cp).sum(-1), (ac * cp).sum(-1)
		va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
		total = safe(va + vb + vc)
		regions = [
			((d1 <= 0) & (d2 <= 0), lambda: a + 0 * q),
			((d3 >= 0) & (d4 <= d3), lambda: b + 0 * q),
			((vc <= 0) & (d1 >= 0) & (d3 <= 0), lambda: a + ab * (d1 / safe(d1 - d3))[..., None]),
			((d6 >= 0) & (d5 <= d6), lambda: c + 0 * q),
			((vb <= 0) & (d2 >= 0) & (d6 <= 0), lambda: a + ac * (d2 / safe(d2 - d6))[..., None]),
			((va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0), lambda: b + bc * ((d4 - d3) / safe((d4 - d3) + (d5 - d6)))[..., None]),
		]
		x = a + ab * (vb / total)[..., None] + ac * (vc / total)[..., None]
		done = np.zeros(x.shape[:2], bool)
		for inside, point in regions:
			take = inside & ~done
			if take.any():
				x = np.where(take[..., None], point(), x)
			done |= take
		gaps = np.linalg.norm(x - q, axis=-1)
		out[start : start + chunk] = gaps.min(1)
		index[start : start + chunk] = gaps.argmin(1)
	return (out, index) if which else out


def face(q, tris, near):
	# The index of the triangle nearest q among those `near` marks: the
	# nearest by its centre was a flap's end face 3 in from a line on its top,
	# a large triangle whose centre lay nearer than the small ones under the
	# line, and the paint was read sideways across the end
	pick = np.flatnonzero(near)
	return int(pick[closest(np.asarray(q, float)[None], tris[pick], which=True)[1][0]])


def across(triangle, count=5):
	# Points across a triangle (3, 3) at its middle, `count` evenly from its
	# longest edge, at the middle's place along it, to the side opposite: the
	# points build.py casts a strip too narrow for the bake its light at
	# (finish.across())
	t = np.asarray(triangle, float)
	a, b = max(((0, 1), (1, 2), (2, 0)), key=lambda e: np.sum((t[e[1]] - t[e[0]]) ** 2))
	c = 3 - a - b
	ab = t[b] - t[a]
	length = ab @ ab
	if length <= 1e-18:
		return np.repeat(t.mean(0)[None], count, axis=0)
	along = float(np.clip((t.mean(0) - t[a]) @ ab / length, 0, 1))
	level = float(np.clip((t[c] - t[a]) @ ab / length, 0, 1))
	if along <= level:
		far = t[a] + (t[c] - t[a]) * (along / level if level > 1e-12 else 1.0)
	else:
		far = t[c] + (t[b] - t[c]) * ((along - level) / max(1 - level, 1e-12))
	near = t[a] + ab * along
	return near + (far - near) * np.linspace(0, 1, count)[:, None]


def unoccluded(tris, points, normals, rays=32):
	# The ambient occlusion at points (N, 3) facing their normals (N, 3), as
	# build.py occlusion() casts it: the share of the rays over the
	# hemisphere about the normal, cosine weighted (a sunflower's), that no
	# triangle (M, 3, 3) stops, each from a tenth of a millimetre off the face
	# (Moller-Trumbore), all of a point's rays at once against the triangles
	# with a corner in front of its plane: no ray over the hemisphere meets
	# one wholly behind it. Inches
	k = np.arange(rays) + 0.5
	radius, turn = np.sqrt(k / rays), k * math.pi * (3 - math.sqrt(5))
	disc = np.c_[radius * np.cos(turn), radius * np.sin(turn), np.sqrt(1 - radius * radius)]
	tris = np.asarray(tris, float)
	out = np.empty(len(points))
	for i, (p, n) in enumerate(zip(np.asarray(points, float), np.asarray(normals, float))):
		n = n / np.linalg.norm(n)
		t = np.cross(n, [1.0, 0.0, 0.0] if abs(n[0]) < 0.9 else [0.0, 1.0, 0.0])
		t /= np.linalg.norm(t)
		origin = p + n * 0.1 / 25.4
		near = tris[((tris - origin) @ n > 0).any(1)]
		a = near[:, 0]
		e1, e2 = near[:, 1] - a, near[:, 2] - a
		s = origin - a
		q = np.cross(s, e1)
		far = (e2 * q).sum(1)
		seen = 0
		for d in np.array_split(disc @ np.array([t, np.cross(n, t), n]), max(1, rays // 8)):
			pvec = np.cross(d[:, None, :], e2[None])
			det = np.einsum("rmk,mk->rm", pvec, e1)
			ok = np.abs(det) > 1e-12
			inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
			u, v = np.einsum("rmk,mk->rm", pvec, s) * inv, (q @ d.T).T * inv
			seen += int((~(ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (far[None] * inv > 1e-9)).any(1)).sum())
		out[i] = seen / rays
	return out


def apart(one, other):
	# How far two parts (triangles, (N, 3, 3)) stand apart at their nearest:
	# 0 where a corner of either lies inside the other (they cross), else every
	# corner of each against the other's triangles near it (a triangle near by
	# its own bounds: a long face's corners can lie far off while it passes
	# close)
	def near(tris, other_tris):
		low, high = other_tris.reshape(-1, 3).min(0) - 2.0, other_tris.reshape(-1, 3).max(0) + 2.0
		return tris[(tris.max(1) >= low).all(-1) & (tris.min(1) <= high).all(-1)]

	a, b = near(one, other), near(other, one)
	if not len(a) or not len(b):
		return float("inf")
	corners = lambda tris: np.unique(tris.reshape(-1, 3), axis=0)
	if enclosed(corners(one), other).any() or enclosed(corners(other), one).any():
		return 0.0
	return float(min(closest(corners(one), b).min(), closest(corners(other), a).min()))


def through(one, other, margin=1e-4, chunk=512):
	# Where two parts' surfaces cross (triangles (N, 3, 3) and (M, 3, 3)): each
	# point where an edge of either passes through a triangle of the other,
	# clear of the triangle's edges and of the edge's ends by a margin (a share
	# of each), so faces that only touch, or lie on one another, do not count
	# (K, 3)
	out = []
	for a, b in ((one, other), (other, one)):
		if not len(a) or not len(b):
			continue
		low, high = b.reshape(-1, 3).min(0), b.reshape(-1, 3).max(0)
		a = a[(a.max(1) >= low).all(-1) & (a.min(1) <= high).all(-1)]
		if not len(a):
			continue
		low, high = a.reshape(-1, 3).min(0), a.reshape(-1, 3).max(0)
		b = b[(b.max(1) >= low).all(-1) & (b.min(1) <= high).all(-1)]
		if not len(b):
			continue
		starts, ends = a.reshape(-1, 3), a[:, [1, 2, 0]].reshape(-1, 3)
		lows, highs = np.minimum(starts, ends), np.maximum(starts, ends)
		corner, first, second = b[:, 0], b[:, 1] - b[:, 0], b[:, 2] - b[:, 0]
		tlow, thigh = b.min(1), b.max(1)
		for s in range(0, len(starts), chunk):
			i, j = np.nonzero((lows[s : s + chunk, None] <= thigh[None]).all(-1) & (highs[s : s + chunk, None] >= tlow[None]).all(-1))
			if not len(i):
				continue
			p, d = starts[s + i], ends[s + i] - starts[s + i]
			e1, e2 = first[j], second[j]
			h = np.cross(d, e2)
			det = (e1 * h).sum(-1)
			scale = np.linalg.norm(d, axis=-1) * np.linalg.norm(e1, axis=-1) * np.linalg.norm(e2, axis=-1)
			ok = np.abs(det) > 1e-9 * np.maximum(scale, 1e-30)
			inverse = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
			o = p - corner[j]
			u = (o * h).sum(-1) * inverse
			q = np.cross(o, e1)
			v = (d * q).sum(-1) * inverse
			t = (e2 * q).sum(-1) * inverse
			hit = ok & (u > margin) & (v > margin) & (u + v < 1 - margin) & (t > margin) & (t < 1 - margin)
			out.append(p[hit] + d[hit] * t[hit, None])
	return np.concatenate(out) if out else np.zeros((0, 3))


def shrunk(tris, by):
	# A closed part (triangles (N, 3, 3), faces turned out) pulled in by `by`:
	# each corner moved so that every face it touches steps in by `by` as
	# nearly as one move can (least squares over the faces' normals: a box's
	# corner goes in along all three), the seam a real part keeps from what it
	# passes. A corner part way along a straight edge moves square to the edge
	# alone: where three planes meet along it (two plates touching), what they
	# cannot agree on, over the thousandths their normals lean along the edge,
	# threw it up to 49 in along
	flat = tris.reshape(-1, 3)
	_, index = np.unique(np.round(flat, 7), axis=0, return_inverse=True)
	index = index.reshape(-1)
	n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	n /= np.maximum(np.linalg.norm(n, axis=1), 1e-30)[:, None]
	n = np.repeat(n, 3, axis=0)
	a = np.zeros((index.max() + 1, 3, 3))
	b = np.zeros((index.max() + 1, 3))
	np.add.at(a, index, n[:, :, None] * n[:, None, :])
	np.add.at(b, index, -by * n)
	move = (np.linalg.pinv(a, rcond=1e-2) @ b[:, :, None])[:, :, 0]
	return (flat + move[index]).reshape(-1, 3, 3)


def inverted(tris, spread=0.05, thinnest=0.001 * FRAME.unit):
	# A part's closed islands turned inward (triangles (N, 3, 3), model frame):
	# each one's signed volume, negative. An island is closed enough to judge
	# where the volume barely moves (by `spread` of itself) as its origin moves
	# round its box: a closed surface's volume holds wherever it is taken from,
	# where an open shell's (an inlet's skin and duct, a well) swings with it.
	# The cull's few cut faces leave a closed part's under 1%. Islands are
	# faces joined across shared edges, as the build's are: a face touching
	# an island only at its corners (the cabin scoop's side triangles at its
	# door's) is an island of its own. An island pressed flat, thinner than
	# `thinnest` (twice its volume over its area, a slab's thickness), has no
	# inside to turn and is not judged: the simple cockpit's trim lays a
	# large piece's corner past the wall onto it, a sliver whose volume is
	# the rounding of its corners
	flat = np.round(tris.reshape(-1, 3), 6)
	_, index = np.unique(flat, axis=0, return_inverse=True)
	index = index.reshape(-1, 3)
	parent = np.arange(len(index))

	def find(i):
		while parent[i] != i:
			parent[i] = parent[parent[i]]
			i = parent[i]
		return i
	edges = {}
	for f, (a, b, c) in enumerate(index):
		for p, q in ((a, b), (b, c), (c, a)):
			first = edges.setdefault((min(p, q), max(p, q)), f)
			parent[find(f)] = find(first)
	root = np.array([find(f) for f in range(len(index))])
	out = []
	for r in np.unique(root):
		t = tris[root == r]
		lo, hi = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
		volumes = []
		for o in ((lo + hi) / 2, lo, hi, np.array([lo[0], hi[1], lo[2]]), np.array([hi[0], lo[1], hi[2]])):
			a, b, c = t[:, 0] - o, t[:, 1] - o, t[:, 2] - o
			volumes.append(float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6))
		area = float(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2)
		if volumes[0] < 0 and max(volumes) - min(volumes) <= spread * abs(volumes[0]) and 2 * abs(volumes[0]) >= thinnest * area:
			out.append(volumes[0])
	return out


def crowded(tris):
	# How many of a part's edges more than two of its triangles (N, 3, 3)
	# have a side on, its corners merged to 1e-4 in: a file's own corners are
	# split at every seam
	_, corner = np.unique(np.round(tris.reshape(-1, 3), 4), axis=0, return_inverse=True)
	corner = corner.reshape(-1, 3)
	sides = np.sort(np.concatenate([corner[:, [a, b]] for a, b in ((0, 1), (1, 2), (2, 0))]), axis=1)
	_, count = np.unique(sides[sides[:, 0] != sides[:, 1]], axis=0, return_counts=True)
	return int((count > 2).sum())


def walls(jet):
	# No wall stands inside the wings and fins, whose pieces are merged across
	# one: each a single skin, no more than two of whose faces meet at an edge
	# (of the parts whose pieces only touch, along an edge or a face, the
	# hidden triangles' row judges the walls)
	for name in [f"{panel}_{side}" for panel in ("wing_inner", "wing_outer", "fin") for side in ("left", "right")]:
		yield result("shape.hidden", f"edges of {name} where more than two of its faces meet", 0, crowded(jet.points([name]).reshape(-1, 3, 3)), 0, "edges")


SLIVER = 0.01 * FRAME.unit ** 2   # the least face whose finish shows: a texel of the paint is 0.11 in across


def layered(tris):
	# How much of a part's faces (triangles (N, 3, 3), in) lies on others of it,
	# in one plane to 0.004 in and facing the same way, judged at points spread
	# over each: two pieces laid over each other so shade each other black in
	# the bake, and fight for the picture where their finishes differ
	area = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]) / 2
	size = np.linalg.norm(area, axis=1)
	tris, normal, size = tris[size > 0.01], area[size > 0.01] / size[size > 0.01][:, None], size[size > 0.01]
	if not len(tris):
		return 0.0
	order = np.argsort(tris[:, :, 0].min(1))
	tris, normal, size = tris[order], normal[order], size[order]
	low, high = tris.min(1), tris.max(1)
	longest = (high[:, 0] - low[:, 0]).max()
	spread = np.array([(a, b, 10 - a - b) for a in range(1, 9) for b in range(1, 10 - a)]) / 10
	total = 0.0
	for i, t in enumerate(tris):
		# those whose boxes meet its own, among those starting near it
		first, last = np.searchsorted(low[:, 0], (low[i, 0] - longest - 0.004, high[i, 0] + 0.004))
		near = first + np.flatnonzero((normal[first:last] @ normal[i] > 0.99999) & (low[first:last] < high[i] + 0.004).all(1) & (high[first:last] > low[i] - 0.004).all(1))
		near = near[(near != i) & (np.abs(np.einsum("jkc,jc->jk", t - tris[near][:, :1], normal[near])).max(1) < 0.004)]
		points, covered = spread @ t, np.zeros(len(spread), bool)
		for j in near:
			sides = np.roll(tris[j], -1, axis=0) - tris[j]
			covered |= (np.array([np.cross(side, points - corner) @ normal[j] / np.linalg.norm(side) for side, corner in zip(sides, tris[j])]) > 0.002).all(0)
		total += size[i] * covered.mean()
	return float(total)


def boundary(tris):
	# The corners of a shell's edge (triangles (N, 3, 3)): those on a side
	# only one triangle has
	key = lambda v: tuple(np.round(v, 7))
	count = {}
	for t in tris:
		for a, b in ((0, 1), (1, 2), (2, 0)):
			e = frozenset((key(t[a]), key(t[b])))
			count[e] = count.get(e, 0) + 1
	return np.array(sorted({v for e, k in count.items() if k == 1 for v in e})).reshape(-1, 3)


def pinned(jet, pin, names, drives, steps=81):
	# How far apart a pin (a point in the model frame at rest) stands, carried
	# from rest by each of the named nodes through a drive's stroke (drives:
	# value to {drive: value}) at `steps` steps: the most, in inches. A
	# linkage's members, each carrying their shared pin, drift apart between
	# keys that read their motions at different shares
	index = jet.model.index
	rest = jet.model.worlds(verify.pose(jet.joints, {}))
	homes = [np.linalg.inv(rest[index[n]]) @ np.append(pin, 1.0) for n in names]
	worst = 0.0
	for d in np.linspace(0, 1, steps):
		w = jet.model.worlds(verify.pose(jet.joints, drives(float(d))))
		at = [(w[index[n]] @ h)[:3] for n, h in zip(names, homes)]
		worst = max(worst, max(float(np.linalg.norm(p - at[0])) for p in at[1:]) / FRAME.unit)
	return worst


# The missiles the loadout hangs on the jet (our own builds, ../missiles), as
# the game ships them
ROUNDS = HERE.parent.parent / "web" / "src" / "assets"


def hung(seat):
	# A round laid on its seat as the engine lays it (web/src/game/hang.ts
	# place): the missile's own mount on the seat's, its nose along the
	# seat's forward, its lugs toward its up. Its triangles in the model frame
	model = verify.Model(str(ROUNDS / f"{seat['kind']}.glb"))
	mount = np.array(json.loads((ROUNDS / f"{seat['kind']}.json").read_text())["points"]["mount"], float)
	f = np.array(seat["forward"], float)
	f /= np.linalg.norm(f)
	u = np.array(seat["up"], float)
	u -= f * (u @ f)
	u /= np.linalg.norm(u)
	R = np.stack([f, u, np.cross(f, u)], 1)
	return model.triangles() @ R.T + (np.array(seat["mount"], float) - R @ mount)


def hump(skin, body, sign, spec):
	# How a fairing (triangles) stands on a rounded skin (layout.antennas
	# shoulder), every inch along it: where its crest stands furthest off the
	# skin, square to it, how far, and how wide it is along the skin there. The
	# skin under it is gone (its hidden faces): a curve through what lies
	# beside it, 3 in inboard and 2 out, carries on under (within 0.05 in of the
	# skin as it was before the fairing)
	best, reach = (math.nan, 0.0, 0.0), spec["width"] / 2 + spec["seal"] + 0.2
	for station in np.arange(spec["along"][0][0] + 1, spec["along"][-1][0] - 1, 0.5):
		middle = float(np.interp(station, [a[0] for a in spec["along"]], [a[1] for a in spec["along"]]))
		beside = np.r_[np.linspace(-reach - 3, -reach, 8), np.linspace(reach, reach + 2, 6)]
		tops = np.array([max(vertical(skin, station, sign * (middle + b)), default=math.nan) for b in beside])
		curve = np.polynomial.Polynomial.fit(beside, tops, 4)
		lean = math.atan(-curve.deriv()(0.0))
		near = body.reshape(-1, 3)
		near = near[np.abs(near[:, 0] - station) < 0.6]
		if not len(near):
			continue
		aside, over = near[:, 2] * sign - middle, near[:, 1] - curve(0.0)
		height = float((over * math.cos(lean) + aside * math.sin(lean)).max())
		if height > best[1]:
			best = (float(station), height, float(np.ptp(aside * math.cos(lean) - over * math.sin(lean))))
	return best


def gun_fairing(jet):
	# The gun's muzzle fairing (layout.gun), cast down onto 0.15 in apart: the plate's ends and width; how far it stands off the skin at its
	# aft edge's middle, the skin's top line there drawn through its heights
	# ahead of the plate and behind its cover; and each opening's ends and
	# sides, where the cast falls a quarter inch and more under the plate's own
	# surface (a smooth one fitted to what lies clear of the openings), and its
	# depth
	g = FACTS["layout"]["gun"]
	half = np.array(g["outline"], float)
	front, back, wide = half[0, 0], half[-1, 0], half[-1, 1]
	fairing = jet.points(["gun_fairing"]).reshape(-1, 3, 3)
	plate = fairing.reshape(-1, 3)
	yield result("layout.gun", "muzzle fairing's front", front, plate[:, 0].min(), 0.3, "FS in")
	yield result("layout.gun", "muzzle fairing's aft edge", back, plate[:, 0].max(), 0.3, "FS in")
	for side, sign in (("left", -1), ("right", 1)):
		yield result("layout.gun", f"muzzle fairing's aft corner on the {side}", wide, float((plate[:, 2] * sign).max()), 0.3, "BL in")
	skin = jet.points(["fuselage"]).reshape(-1, 3, 3)
	stations = np.r_[np.arange(front - 7, front - 0.5, 0.5), np.arange(g["cover"] + 0.5, g["cover"] + 7, 0.5)]
	tops = np.array([max(vertical(skin, s, 0.03), default=math.nan) for s in stations])
	line = np.polynomial.Polynomial.fit(stations, tops, 3)
	yield result("layout.gun", "muzzle fairing's rise off the skin at its aft edge's middle", g["rise"], float(vertical(fairing, back - 0.1, 0.03).max() - line(back - 0.1)), 0.2, "in")
	cover = jet.points(["gun_cover"]).reshape(-1, 3, 3)
	yield result("layout.gun", "the skin's cover behind it level with it at its aft edge", 0.0, float(vertical(cover, back + 0.1, 0.03).max() - vertical(fairing, back - 0.1, 0.03).max()), 0.1, "in")
	yield result("layout.gun", "the skin's cover back on the skin at its aft end", 0.0, float(vertical(cover, g["cover"] - 0.1, 0.03).max() - vertical(skin, g["cover"] + 0.1, 0.03).max()), 0.1, "in")
	places = np.array([(f, b) for f in np.arange(front + 0.1, back, 0.15) for b in np.arange(-wide, wide + 0.05, 0.15) if abs(b) < np.interp(f, half[:, 0], half[:, 1]) - 0.15])
	top = plate[:, 1].max() + 5
	k, bary = hits(fairing, np.stack([places[:, 0], np.full(len(places), top), places[:, 1]], -1), np.array([0.0, -1.0, 0.0]))
	yield result("layout.gun", "muzzle fairing's outline, the share of it nothing fills", 0.0, float((k < 0).mean()), 0.005, "share")
	places, bary, t = places[k >= 0], bary[k >= 0], fairing[k[k >= 0]]
	level = t[:, 0, 1] * (1 - bary.sum(1)) + t[:, 1, 1] * bary[:, 0] + t[:, 2, 1] * bary[:, 1]
	openings = [("port", np.array(g["port"]["outline"], float)), ("right vent", np.array(g["vent"]["outline"], float)), ("left vent", np.array(g["vent"]["outline"], float) * [1, -1])]
	clear = np.ones(len(places), bool)
	for _, ring in openings:
		clear &= ~((places >= ring.min(0) - 0.4) & (places <= ring.max(0) + 0.4)).all(1)
	f, b = (places[:, 0] - front) / (back - front), places[:, 1] / wide
	powers = [(i, j) for i in range(5) for j in range(0, 7, 2) if i + j <= 6]
	terms = np.stack([f ** i * b ** j for i, j in powers], -1)
	smooth = np.linalg.lstsq(terms[clear], level[clear], rcond=None)[0]
	depth = terms @ smooth - level
	yield result("layout.gun", "muzzle fairing's plate even clear of its openings, its spread", 0.0, float(depth[clear].std()), 0.05, "in")
	for name, ring in openings:
		low, high = ring.min(0), ring.max(0)
		within = ((places >= low - 0.8) & (places <= high + 0.8)).all(1) & (depth > 0.25)
		if not within.any():
			yield result("layout.gun", f"muzzle fairing's {name}", 1, 0, 0, "present")
			continue
		at_ = places[within]
		yield result("layout.gun", f"muzzle fairing's {name}, its front", low[0], float(at_[:, 0].min()), 0.35, "FS in")
		# a vent's ramp comes up to the plate over its last inch
		yield result("layout.gun", f"muzzle fairing's {name}, its aft end", high[0], float(at_[:, 0].max()), 0.35 if name == "port" else 1.0, "FS in")
		# and is widest there
		yield result("layout.gun", f"muzzle fairing's {name}, its left side", low[1], float(at_[:, 1].min()), 0.6 if name == "left vent" else 0.4, "BL in")
		yield result("layout.gun", f"muzzle fairing's {name}, its right side", high[1], float(at_[:, 1].max()), 0.6 if name == "right vent" else 0.4, "BL in")
		deep = g["port"]["depth"][1]
		if name != "port":
			# a vent leans in under a plate that rises that way: straight down
			# it is deeper by what the plate rises over its lean
			f_, b_ = (low[0] - front) / (back - front), np.abs(ring[ring[:, 0] < low[0] + 0.1][:, 1]).mean() / wide
			rises = -sum(c * f_ ** i * j * b_ ** (j - 1) for c, (i, j) in zip(smooth, powers) if j) / wide
			lean = math.radians(g["vent"]["lean"])
			deep = g["vent"]["depth"] * (math.cos(lean) + math.sin(lean) * rises)
		yield result("layout.gun", f"muzzle fairing's {name}, its depth", deep, float(depth[within].max()), 0.4, "in")


def own_colours(jet):
	# The parts with a colour of their own (layout.paint parts), read off the
	# paint's atlas at the middles of their faces turned up or out: red over
	# blue and the lightness, the middle of each, against the colour's (a
	# worn coat's patches cover too little to move the middle, a stained end is
	# left out and read by itself at its start), and the worn share itself; then
	# the soot in the gun's vents, black at its start and gone at its end
	# (layout.paint parts gun soot)
	paint = FACTS["layout"]["paint"]
	colour = atlas(jet.path, colour=True)
	if colour is None:
		return
	luma = np.array([0.299, 0.587, 0.114])
	spread = np.array([(a, b, 6 - a - b) for a in range(1, 5) for b in range(1, 6 - a)]) / 6

	def read(names):
		tris, uvs = jet.textured(("paint",), names)
		points = np.einsum("pk,tkj->tpj", spread, uvs).reshape(-1, 2)
		area = np.repeat(np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2, len(spread))
		return np.stack([sample(colour[..., i], points) for i in range(3)], -1), area, np.einsum("pk,tkj->tpj", spread, tris).reshape(-1, 3)

	def middle(values, area):
		order = np.argsort(values)
		return float(values[order][np.searchsorted(np.cumsum(area[order]), area.sum() / 2)])
	for key, spec in paint["parts"].items():
		if not isinstance(spec, dict):
			continue
		want = np.array(spec["colour"], float)
		for name in spec["names"]:
			rgb, area, points = read([name])
			if "soot" in spec:
				clean = points[:, 0] > spec["soot"]["to"] + 0.5
				black = (points[:, 0] > FACTS["layout"]["gun"]["vent"]["dark"]) & (points[:, 0] < FACTS["layout"]["gun"]["vent"]["dark"] + 0.5) & (np.abs(points[:, 2]) > 5.2) & (np.abs(points[:, 2]) < 6.8)
				if not black.any():
					raise ValueError(f"no paint on {name}'s vents' ramps")
				rubber = float(np.array(paint["gear"]["rubber"], float) @ luma / (want @ luma))
				yield result("paint.parts", f"{name}'s soot at its start against its clean metal", round(rubber, 3), middle(rgb[black] @ luma, area[black]) / middle(rgb[clean] @ luma, area[clean]), 0.3, "share")
				rgb, area = rgb[clean], area[clean]
			if "stain" in spec:
				clean, start = points[:, 0] > spec["stain"]["to"], points[:, 0] < spec["stain"]["from"] + 0.8
				if not clean.any() or not start.any():
					raise ValueError(f"no paint on {name}'s stained end, or none past it")
				yield result("paint.parts", f"{name}'s stain at its start, its lightness", round(float(np.array(spec["stain"]["colour"], float) @ luma) / 255, 3), middle(rgb[start] @ luma, area[start]), 0.06, "share")
				rgb, area = rgb[clean], area[clean]
			yield result("paint.parts", f"{name}'s paint, red over blue, the middle one", round(want[0] / want[2], 3), middle(rgb[:, 0] / np.maximum(rgb[:, 2], 1e-3), area), 0.05, "share")
			yield result("paint.parts", f"{name}'s paint, its lightness", round(float(want @ luma) / 255, 3), middle(rgb @ luma, area), 0.06, "share")
			if "worn" in spec:
				# past half way from the coat, as it reads under the jet's weathering, to the paler one
				half = middle(rgb @ luma, area) * (1 + np.array(spec["worn"]["colour"], float) @ luma / (want @ luma)) / 2
				yield result("paint.parts", f"{name}'s share worn through", spec["worn"]["share"], float(area[rgb @ luma > half].sum() / area.sum()), 0.1, "share")


def panels_along(tris, axis):
	# The panels a strip is laid in, end to end: how many runs its triangles
	# (N, 3, 3) make along a direction, and the gaps between them
	along = tris @ axis
	spans = sorted(zip(along.min(1), along.max(1)))
	runs, gaps = [list(spans[0])], []
	for low, high in spans[1:]:
		if low > runs[-1][1] + 0.05:
			gaps.append(float(low - runs[-1][1]))
			runs.append([low, high])
		runs[-1][1] = max(runs[-1][1], high)
	return len(runs), gaps


def vertical(tris, x, z):
	# The heights (y) where a vertical line at (x, z) crosses the triangles
	# (N, 3, 3), each in the frame's [x, y, z]
	a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
	d = (b[:, 0] - a[:, 0]) * (c[:, 2] - a[:, 2]) - (c[:, 0] - a[:, 0]) * (b[:, 2] - a[:, 2])
	ok = np.abs(d) > 1e-12
	a, b, c, d = a[ok], b[ok], c[ok], d[ok]
	s = ((x - a[:, 0]) * (c[:, 2] - a[:, 2]) - (c[:, 0] - a[:, 0]) * (z - a[:, 2])) / d
	t = ((b[:, 0] - a[:, 0]) * (z - a[:, 2]) - (x - a[:, 0]) * (b[:, 2] - a[:, 2])) / d
	inside = (s >= 0) & (t >= 0) & (s + t <= 1)
	return (a[:, 1] + s * (b[:, 1] - a[:, 1]) + t * (c[:, 1] - a[:, 1]))[inside]


def carrier(part):
	# What a store part hangs from: a pylon from the wing (the centreline's
	# from the fuselage), a rack, a tank or a BRU-32 from its pylon, a side
	# rail from its rack, a sway brace pad from its BRU-32, a LAU-116 from the
	# fuselage, a wingtip rail from the outer wing
	kind, station, point = STATION.match(part).groups()
	station = int(station)
	side = "left" if station < 5 else "right"
	if kind == "rail" and station in (1, 9):
		return f"wing_outer_{side}"
	if kind in ("rack", "tank") or (kind == "ejector" and station not in (4, 6)):
		return f"pylon_{station}"
	if kind == "brace":
		return f"ejector_{station}"
	if kind in ("rail", "launcher"):
		return f"rack_{station}"
	if kind == "pylon":
		return "fuselage" if station == 5 else f"wing_inner_{side}"
	return "fuselage"


def seated(part, skin, stations, plane=None):
	# How far a thin part standing on the skin (a fin; triangles, source
	# coordinates) stands off it at its foot, the furthest over the stations:
	# at each, on each side of the part's own mid-plane (through its middle,
	# square to its thinnest direction), the section's corners lowest along the
	# part's span (within a tenth of an inch), each against the skin's top at
	# its buttline. 0 or less where every foot lies on or in the skin, NaN
	# where no station cuts the part. Lowest by waterline instead, a face
	# slanting down into the skin was judged halfway up, and a face meeting
	# another part (a fin's root on a fairing under it) was judged at the
	# closing face between them. plane: the part's mid-plane as a point on it
	# and its normal, or the triangles whose own mid-plane it is; the part's
	# by default
	if isinstance(plane, tuple):
		centre, normal = (np.asarray(v, float) for v in plane)
		normal = normal / np.linalg.norm(normal)
	else:
		points = (part if plane is None else plane).reshape(-1, 3)
		centre = points.mean(0)
		normal = np.linalg.svd(points - centre, full_matrices=False)[2][-1]
	span = np.cross(normal, [1.0, 0.0, 0.0])
	span = span / np.linalg.norm(span) * (1.0 if span[1] >= 0 else -1.0)
	worst = np.nan
	for station in stations:
		ends = verify.cut(part, [station, 0.0, 0.0], [1.0, 0.0, 0.0]).reshape(-1, 3)
		if not len(ends):
			continue
		offsets, along = (ends - centre) @ normal, ends @ span
		for sign in (1.0, -1.0):
			on = sign * offsets >= 0
			if not on.any():
				continue
			for foot in ends[on & (along <= along[on].min() + 0.1)]:
				# a foot over a hole in the skin stands in it: the hole is skin
				# the part encloses, which a part lifted off the skin would not
				if holed(skin, station, foot[2]):
					continue
				top = heights(skin, np.array([station - 0.01, station, station + 0.01]), np.array([foot[2], foot[2] + 0.01]))[0][1]
				worst = foot[1] - top if np.isnan(worst) else max(worst, foot[1] - top)
	return worst


# How far the skin's top drops at the edge of a hole in it, inches: more than
# any step its own shape takes over a quarter inch
DROP = 2.0
DEEP = 6.0   # inches under the skin on both sides that a top read through a hole lies (holed())


def holed(skin, station, buttline, reach=8.0, step=0.25):
	# Whether the skin has a hole at a station and buttline: the build leaves
	# none of the skin a closed part encloses (a fin's root fairing:
	# ../hidden.py), and through the hole the top read is whatever lies below
	# (the far skin, a duct). A quadratic across the buttlines within reach is
	# fitted to the skin's tops, those lying no more than DROP under it; a hole
	# is a top further under the fit, with skin on both sides of it
	buttlines = buttline + np.arange(-reach, reach + step / 2, step)
	tops = heights(skin, np.array([station - 0.01, station, station + 0.01]), buttlines)[:, 1]
	k = len(buttlines) // 2
	found = np.isfinite(tops)
	if found.sum() < 3:
		return False
	# a top read far below the skin on both sides of it (the floor, a duct)
	# is a hole however the skin beside it curves: beside a fin's root
	# fairing the nacelle's shoulder falls away within an inch or two
	# outboard of the hole, under the fit below, which then missed it
	with np.errstate(invalid="ignore"):
		if np.isfinite(tops[k]) and (tops[:k] > tops[k] + DEEP).any() and (tops[k + 1 :] > tops[k] + DEEP).any():
			return True
	# from the upper half of the tops (a fit to them all bends down into the
	# hole), then every top within DROP of the fit, until that settles
	keep = found & (tops >= np.median(tops[found]))
	for _ in range(6):
		fit = np.polyval(np.polyfit(buttlines[keep] - buttline, tops[keep], 2), buttlines - buttline)
		settled = found & (tops >= fit - DROP)
		if (settled == keep).all():
			break
		keep = settled
	return bool(keep[:k].any() and keep[k + 1 :].any() and (not np.isfinite(tops[k]) or tops[k] < fit[k] - DROP))


def waves(H, stations, free, span=40.0, jump=0.6, step=None):
	# Each line's waves: a dip between two humps, or a hump between two dips,
	# the three turns within 2 * span inches, over a run of stations free of
	# the skin's edges (free: one mask, or one per line), on the skin
	# throughout and on one surface (no step over jump inches between
	# neighbours: where a line leaves one surface for another). With step (the
	# lines' spacing), only on a face within 35 deg of the view (the surface
	# across the line no steeper than 0.7), as bends() reads it: on a steeper
	# face a sideways wiggle of hundredths shows as tenths, and the view across
	# it measures it squarely. Lines are averaged over 3 stations first, against
	# the loft's facets. Returns [(line, station, +1 hump or -1 dip, its height
	# above or depth below the lower or higher of the turns either side)]
	out = []
	slope = np.abs(np.gradient(H, step, axis=0)) if step is not None and len(H) > 1 else None
	for j, raw in enumerate(H):
		ok = np.isfinite(raw) & (free[j] if free.ndim == 2 else free)
		if slope is not None:
			ok &= ~(slope[j] > 0.7)
		step = np.abs(np.diff(np.where(np.isfinite(raw), raw, 0.0))) > jump
		i = 0
		while i < len(raw):
			if not ok[i]:
				i += 1
				continue
			k = i + 1
			while k < len(raw) and ok[k] and not step[k - 1]:
				k += 1
			h = np.convolve(np.pad(raw[i:k], 1, mode="edge"), np.ones(3) / 3, mode="valid")
			found = [(a, s) for a, s in turns(h) if 0 < a < len(h) - 1]
			for (a, _), (b, s), (c, _) in zip(found, found[1:], found[2:]):
				if stations[i + c] - stations[i + a] <= 2 * span:
					out.append((j, float(stations[i + b]), s, float(min(abs(h[b] - h[a]), abs(h[b] - h[c])))))
			i = k
	return out


def beneath(points, decals):
	# Which points of the skin lie within a marking's box (marking_laid())
	out = np.zeros(len(points), bool)
	for m in decals:
		away = np.asarray(points, float) - m["centre"]
		tall, wide = np.array(m["ink"].shape) / MARKING
		out |= (np.abs(away @ m["across"]) < wide / 2) & (np.abs(away @ m["up"]) < tall / 2) & (np.abs(away @ m["normal"]) < 3)
	return out


def dashes(seen, contrast, step, under=None):
	# Where a marking hides a stretch of a line the photos carry the rest of,
	# up to 6 in long or of any length mostly within its box (under, beneath()), build.py draws it (panels()): how dark each such
	# stretch reads, the median of its points' paint against the skin beside
	# them (contrast), from how far the photos read each point of the line,
	# step inches apart (seen, 0 to 1). A line the photos show less than half
	# of is a drawn line, its bare stretches the rule, and is left out
	seen, contrast = np.asarray(seen, float), np.asarray(contrast, float)
	bare, reach, out = seen <= 0.05, max(1, int(round(2 / step))), []
	under = np.zeros(len(seen), bool) if under is None else np.asarray(under, bool)
	if not len(seen) or bare.mean() > 0.5:
		return out
	edges = np.flatnonzero(np.diff(np.r_[False, bare, False].astype(int))).reshape(-1, 2)
	for a, b in edges:
		before, after = seen[max(0, a - reach):a], seen[b:b + reach]
		hidden = under[a:b].mean() > 0.5 or ((b - a) * step <= 6 and len(before) and len(after) and min(before.max(), after.max()) > 0.6)
		if hidden and np.isfinite(contrast[a:b]).any():
			out.append(float(np.nanmedian(contrast[a:b])))
	return out


def given_lines(p):
	# The panel lines layout.panels gives, in the order build.py
	# given_lines() keys them: those cast by hand, the mirrored ones as given
	# and mirrored, then those marked in the photos (cast), the mirror
	# images of those the jet carries on both sides, and the joints, whole
	mirrored = p.get("mirrored", [])
	cast = p.get("cast", [])
	return (p.get("lines", []) + mirrored + [[(a, w, -b) for a, w, b in l] for l in mirrored]
		+ [c["points"] for c in cast] + [[(a, w, -b) for a, w, b in c["points"]] for c in cast if c.get("mirror")] + p.get("joints", []))


def panel_lines(skin, p):
	# Each panel line layout.panels gives against the skin's triangles, keyed
	# as build.py given_lines() counts them, each its furthest point off the
	# skin (the build refuses a point more than an inch off: on_parts())
	for k, line in enumerate(given_lines(p)):
		corners = np.array(line, float)
		dense = np.concatenate([np.linspace(q, r, max(2, int(np.ceil(np.linalg.norm(r - q) / 0.5)) + 1)) for q, r in zip(corners, corners[1:])])
		low, high = dense.min(0) - 3, dense.max(0) + 3
		# every triangle whose box meets the line's (a large one may have no corner near it)
		near = skin[((skin.min(1) <= high) & (skin.max(1) >= low)).all(1)]
		if not len(near):
			raise KeyError(f"no skin near panel line {k}")
		yield result("layout.panels", f"panel line {k} (FS {line[0][0]:.0f}-{line[-1][0]:.0f}) off the skin, the furthest", 0.0, float(surface_distance(dense, near).max()), 1.0)


def skin_top(tris, station, buttline):
	# The highest of the triangles (N, 3, 3; FS, WL, BL) over a station and
	# buttline: where a vertical line there meets each, the highest
	# waterline, or None where it meets none
	a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
	det = (b[:, 0] - a[:, 0]) * (c[:, 2] - a[:, 2]) - (c[:, 0] - a[:, 0]) * (b[:, 2] - a[:, 2])
	ok = np.abs(det) > 1e-12
	safe = np.where(ok, det, 1.0)
	u = ((station - a[:, 0]) * (c[:, 2] - a[:, 2]) - (c[:, 0] - a[:, 0]) * (buttline - a[:, 2])) / safe
	v = ((b[:, 0] - a[:, 0]) * (buttline - a[:, 2]) - (station - a[:, 0]) * (b[:, 2] - a[:, 2])) / safe
	inside = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
	if not inside.any():
		return None
	return float((a[:, 1] + u * (b[:, 1] - a[:, 1]) + v * (c[:, 1] - a[:, 1]))[inside].max())


def thickness(q):
	# A wing section's thickness as a share of its chord, and the chord
	# fraction where it is thickest (q: a cut's points, FS and WL first):
	# twice its lower skin's depth under the chord line from the leading edge
	# to the trailing edge. The NACA 65A sections are symmetric, and near the
	# root the upper skin stands above the airfoil (layout.wing root)
	front, back = q[np.argmin(q[:, 0])], q[np.argmax(q[:, 0])]
	chord = back[0] - front[0]
	thickest, where = 0.0, 0.0
	for x in np.linspace(front[0] + chord * 0.05, back[0] - chord * 0.05, 60):
		near = q[np.abs(q[:, 0] - x) < chord * 0.012]
		if not len(near):
			continue
		depth = 2 * (front[1] + (back[1] - front[1]) * (x - front[0]) / chord - near[:, 1].min())
		if depth > thickest:
			thickest, where = depth, (x - front[0]) / chord
	return thickest / chord, where


def surface_distance(points, tris, chunk=256):
	# Each point's (N, 3) distance to the nearest of the triangles (M, 3, 3):
	# to the plane where the point stands over a triangle, else to its edges
	out = np.full(len(points), np.inf)
	a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
	n = np.cross(b - a, c - a)
	size = np.linalg.norm(n, axis=1)
	keep = size > 1e-12
	if not keep.any():
		return out
	a, b, c, n = a[keep], b[keep], c[keep], n[keep] / size[keep, None]
	v0, v1 = b - a, c - a
	d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
	den = d00 * d11 - d01 * d01

	def edge(p, s0, s1):
		e = s1 - s0
		t = np.clip(((p[:, None] - s0[None]) * e[None]).sum(-1) / np.maximum((e * e).sum(1), 1e-12)[None], 0, 1)
		return np.linalg.norm(s0[None] + t[..., None] * e[None] - p[:, None], axis=-1)

	for i in range(0, len(points), chunk):
		p = points[i:i + chunk]
		w = p[:, None] - a[None]
		h = (w * n[None]).sum(-1)
		q = w - h[..., None] * n[None]
		d20, d21 = (q * v0[None]).sum(-1), (q * v1[None]).sum(-1)
		u, v = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
		over = (u >= 0) & (v >= 0) & (u + v <= 1)
		rim = np.minimum(np.minimum(edge(p, a, b), edge(p, b, c)), edge(p, c, a))
		out[i:i + chunk] = np.where(over, np.abs(h), rim).min(1)
	return out


def standing(points, tris, chunk=256):
	# Each point's (N, 3) distance from the nearest of the triangles (M, 3, 3),
	# negative where it lies behind that triangle's face, inside what it
	# bounds. Source coordinates mirror the model's frame, so an outward
	# face's cross product there points in
	out = np.full(len(points), -np.inf)
	a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
	n = -np.cross(b - a, c - a)
	size = np.linalg.norm(n, axis=1)
	keep = size > 1e-12
	if not keep.any():
		return out
	a, b, c, n = a[keep], b[keep], c[keep], n[keep] / size[keep, None]
	v0, v1 = b - a, c - a
	d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
	den = d00 * d11 - d01 * d01

	def edge(p, s0, s1):
		e = s1 - s0
		t = np.clip(((p[:, None] - s0[None]) * e[None]).sum(-1) / np.maximum((e * e).sum(1), 1e-12)[None], 0, 1)
		return np.linalg.norm(s0[None] + t[..., None] * e[None] - p[:, None], axis=-1)

	for i in range(0, len(points), chunk):
		p = points[i:i + chunk]
		w = p[:, None] - a[None]
		h = (w * n[None]).sum(-1)
		q = w - h[..., None] * n[None]
		d20, d21 = (q * v0[None]).sum(-1), (q * v1[None]).sum(-1)
		u, v = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
		over = (u >= 0) & (v >= 0) & (u + v <= 1)
		d = np.where(over, np.abs(h), np.minimum(np.minimum(edge(p, a, b), edge(p, b, c)), edge(p, c, a)))
		k = d.argmin(1)
		rows = np.arange(len(p))
		out[i:i + chunk] = d[rows, k] * np.where(h[rows, k] < 0, -1.0, 1.0)
	return out


def proud(tris, behind, step=0.05):
	# How far the triangles (N, 3, 3) that face aft (within 30 deg of it: a
	# ramp turned further, a fillet drawing in, is no end) stand proud of what
	# lies behind them, the furthest: each one's corners, edges' middles and middle,
	# from the nearest of `behind` (M, 3, 3) reaching more than `step` in aft
	# of it or turned forward back to back with it, where it stands outside
	# that (a face's hidden part, inside the parts behind it, stands proud of
	# nothing). A face turned aft's cross product points forward here
	# (standing())
	n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	size = np.linalg.norm(n, axis=1)
	t = tris[(size > 1e-12) & (n[:, 0] < -math.cos(math.radians(30)) * size)]
	if not len(t):
		return 0.0
	m = np.cross(behind[:, 1] - behind[:, 0], behind[:, 2] - behind[:, 0])
	forward = m[:, 0] > 0.5 * np.linalg.norm(m, axis=1)
	points = np.concatenate([t.reshape(-1, 3), t.mean(1), ((t + np.roll(t, -1, axis=1)) / 2).reshape(-1, 3)])
	worst = 0.0
	for station in np.unique(np.round(points[:, 0], 2)):
		here = points[np.abs(points[:, 0] - station) < 0.006]
		later = behind[(behind[:, :, 0].max(1) > station + step) | (forward & (np.abs(behind[:, :, 0] - station) < step).all(1))]
		if len(later):
			worst = max(worst, float(standing(here, later).max()))
	return worst


def outward(tris):
	# Unit normals out of the jet for triangles (N, 3, 3) as it reads in
	# source coordinates, where their cross products point in (the
	# coordinates mirror the model's frame)
	n = -np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


def folds(tris):
	# The sharpest fold between two of the triangles (N, 3, 3) that share an
	# edge: the angle between their normals, degrees (0 lying flat; slivers
	# passed over)
	n = outward(tris)
	edges = {}
	for i, t in enumerate(np.round(tris, 4)):
		for a, b in ((0, 1), (1, 2), (2, 0)):
			edges.setdefault(tuple(sorted((tuple(t[a]), tuple(t[b])))), []).append(i)
	pairs = np.array([faces for faces in edges.values() if len(faces) == 2], int).reshape(-1, 2)
	# a sliver's direction is its rounding's (under a thousandth of a square
	# inch: the speedbrake's opening cuts some at its corners)
	area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2
	pairs = pairs[(area[pairs] > 1e-3).all(1)] if len(pairs) else pairs
	if not len(pairs):
		return 0.0
	return float(np.degrees(np.arccos(np.clip((n[pairs[:, 0]] * n[pairs[:, 1]]).sum(1), -1.0, 1.0))).max())


def averted(tris, normals, over=60.0, least=0.05):
	# The triangles (N, 3, 3) of more than `least` square inches with a corner
	# whose normal (N, 3, 3) stands over `over` degrees off their own, model
	# frame: a corner of the skin shaded as if it faced away, a dark notch
	# (how many, and the middle of the one furthest off)
	face = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	twice = np.maximum(np.linalg.norm(face, axis=1), 1e-30)
	corners = normals / np.maximum(np.linalg.norm(normals, axis=2, keepdims=True), 1e-12)
	facing = np.einsum("tk,tvk->tv", face / twice[:, None], corners).min(1)
	bad = np.flatnonzero((twice / 2 > least * FRAME.unit ** 2) & (facing < math.cos(math.radians(over))))
	return len(bad), tris[bad[np.argmin(facing[bad])]].mean(0) if len(bad) else None


def poking(inner, skin):
	# How far a cut through a part's inner pieces (points (N, 2): buttline,
	# waterline) reaches below the skin's cut under them (segments (M, 2, 2)),
	# at the most; None where no skin lies under any of them
	worst = None
	for b, w in inner:
		(b0, w0), (b1, w1) = skin[:, 0].T, skin[:, 1].T
		on = (np.minimum(b0, b1) <= b) & (np.maximum(b0, b1) >= b) & (b0 != b1)
		if on.any():
			below = (w0[on] + (w1[on] - w0[on]) * (b - b0[on]) / (b1[on] - b0[on])).min() - w
			worst = below if worst is None else max(worst, below)
	return worst


# The nacelles' skin round the main gear's openings and the cheek station:
# stations, waterlines and buttlines either side of the centreline
SMOOTH = ((455.0, 600.0), (60.0, 100.0), (15.0, 50.0))
SHOULDER = ((622.0, 687.0), 112.0, 26.0)   # the nacelles' shoulders aft: FS between, WL above, BL outboard of


def shading(tris, normals):
	# How triangles (N, 3, 3) shade as exported, each corner with its own
	# normal (N, 3, 3), model frame: (the triangles of no area, under a
	# thousandth of an inch across their longest edge; the worst angle between a
	# corner's normal and its triangle's, degrees, and that triangle; the worst
	# turn between two triangles sharing an edge shaded smooth, its ends
	# carrying one normal in both, degrees, and the first of the two)
	face = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	twice = np.linalg.norm(face, axis=1)
	longest = np.max([np.linalg.norm(tris[:, k] - tris[:, (k + 1) % 3], axis=1) for k in range(3)], axis=0)
	flat = twice < 0.001 * FRAME.unit * np.maximum(longest, 1e-12)
	unit = face / np.where(flat, 1.0, twice)[:, None]
	corners = normals / np.maximum(np.linalg.norm(normals, axis=2, keepdims=True), 1e-12)
	off = np.degrees(np.arccos(np.clip(np.einsum("tk,tvk->tv", unit, corners), -1.0, 1.0))).max(1)
	off[flat] = 0.0
	worst = int(np.argmax(off)) if len(off) else None
	# the edges, by their ends' places (to a hundredth of a millimetre)
	key = np.round(tris / 1e-5).astype(np.int64)
	edges = {}
	for i in np.flatnonzero(~flat):
		for a, b in ((0, 1), (1, 2), (2, 0)):
			ends = sorted(((tuple(key[i, a]), a), (tuple(key[i, b]), b)))
			edges.setdefault((ends[0][0], ends[1][0]), []).append((i, ends[0][1], ends[1][1]))
	turn, where = 0.0, None
	for pair in edges.values():
		if len(pair) != 2:
			continue
		(i, a0, b0), (j, a1, b1) = pair
		if (corners[i, a0] @ corners[j, a1]) < 0.9999 or (corners[i, b0] @ corners[j, b1]) < 0.9999:
			continue
		angle = float(np.degrees(np.arccos(np.clip(unit[i] @ unit[j], -1.0, 1.0))))
		if angle > turn:
			turn, where = angle, i
	return int(flat.sum()), (float(off[worst]) if worst is not None else 0.0), worst, turn, where


def hard(tris, normals, least=20.0):
	# The edges along which triangles, each corner with its own normal (both
	# (N, 3, 3), model frame), show as a hard line: two sharing an edge turn
	# over `least` degrees across it and carry normals of their own at both
	# its ends. Their length (metres), the sharpest's turn (degrees) and its
	# middle
	face = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	twice = np.linalg.norm(face, axis=1)
	unit = face / np.maximum(twice, 1e-15)[:, None]
	corners = normals / np.maximum(np.linalg.norm(normals, axis=2, keepdims=True), 1e-12)
	key = np.round(tris / 1e-5).astype(np.int64)
	edges = {}
	for i in np.flatnonzero(twice > 1e-10):
		for a, b in ((0, 1), (1, 2), (2, 0)):
			ends = sorted(((tuple(key[i, a]), a), (tuple(key[i, b]), b)))
			edges.setdefault((ends[0][0], ends[1][0]), []).append((i, ends[0][1], ends[1][1]))
	length, sharpest, where = 0.0, 0.0, None
	for pair in edges.values():
		if len(pair) != 2:
			continue
		(i, a0, b0), (j, a1, b1) = pair
		angle = float(np.degrees(np.arccos(np.clip(unit[i] @ unit[j], -1.0, 1.0))))
		if angle <= least or (corners[i, a0] @ corners[j, a1]) > 0.9999 or (corners[i, b0] @ corners[j, b1]) > 0.9999:
			continue
		length += float(np.linalg.norm(tris[i, a0] - tris[i, b0]))
		if angle > sharpest:
			sharpest, where = angle, (tris[i, a0] + tris[i, b0]) / 2
	return length, sharpest, where


def lip(inner, outer, turns, width=2.0):
	# The least by which points `inner` stand outside points `outer` round
	# an axis, each set given as (up, out) from it: at each of the angles
	# `turns` (degrees from straight up, + out), the nearest of inner's
	# within width/2 degrees against the furthest of outer's; NaN where no
	# angle has both
	def round_(points):
		return np.degrees(np.arctan2(points[:, 1], points[:, 0])), np.hypot(points[:, 0], points[:, 1])

	a, r = round_(np.asarray(inner, float).reshape(-1, 2))
	b, q = round_(np.asarray(outer, float).reshape(-1, 2))
	least = [float(r[np.abs(a - t) <= width / 2].min() - q[np.abs(b - t) <= width / 2].max()) for t in turns
		if (np.abs(a - t) <= width / 2).any() and (np.abs(b - t) <= width / 2).any()]
	return min(least) if least else float("nan")


LENSES = {"lamp_position_lex_left": "port", "lamp_position_lex_right": "starboard", "lamp_position_fold_left": "port", "lamp_position_fold_right": "starboard",
	"lamp_position_tail": "tail", "lamp_strobe_left": "strobe", "lamp_strobe_right": "strobe"}   # each lens and the finish its glass wears (layout.lights lenses)


def colours(path):
	# Each material's base colour factor in a GLB, linear: {name: (r, g, b)}
	data = Path(path).read_bytes()
	length = int.from_bytes(data[12:16], "little")
	gltf = json.loads(data[20:20 + length])
	return {m.get("name"): tuple(m.get("pbrMetallicRoughness", {}).get("baseColorFactor", (1.0, 1.0, 1.0, 1.0))[:3]) for m in gltf.get("materials", [])}


def glass(jet):
	# The glass (layout.glass): the canopy's clear acrylic and the
	# windscreen's gold each carry their face-on transmission as their base
	# colour (their measured colour at the share a pane of the plastic's
	# index passes face on, 2n/(n^2+1); linear, as the engine reads it), the
	# index as their IOR (KHR_materials_ior), and are marked see-through; the
	# windscreen's reflection carries its measured colour as the material's
	# specular colour (KHR_materials_specular), the canopy's none (white); the
	# fixed windscreen wears only its own glass, the canopy the clear glass
	# and its frame's paint
	data = Path(jet.path).read_bytes()
	length = int.from_bytes(data[12:16], "little")
	materials = {m.get("name"): m for m in json.loads(data[20:20 + length]).get("materials", [])}
	index = FACTS["layout"]["glass"]["index"]
	for name in ("glass", "windscreen"):
		want = np.asarray(FACTS["layout"]["glass"][name], float) * 2 * index / (index * index + 1)
		m = materials.get(name, {})
		got = np.asarray(m.get("pbrMetallicRoughness", {}).get("baseColorFactor", (math.inf,) * 4)[:3], float)
		yield result("layout.glass", f"{name}'s base colour off its face-on transmission, linear", 0.0, float(np.abs(got - want).max()), 0.002, "")
		got = m.get("extensions", {}).get("KHR_materials_ior", {}).get("ior", 1.5)
		yield result("layout.glass", f"{name}'s refractive index (IOR)", index, got, 0.0005, "")
		yield result("layout.glass", f"{name} marked see-through ({m.get('alphaMode', 'OPAQUE')})", 1, int(m.get("alphaMode") == "BLEND"), 0, "")
		want = np.asarray(FACTS["layout"]["glass"]["reflection"] if name == "windscreen" else (1.0, 1.0, 1.0), float)
		got = np.asarray(m.get("extensions", {}).get("KHR_materials_specular", {}).get("specularColorFactor", (1.0, 1.0, 1.0)), float)
		yield result("layout.glass", f"{name}'s reflection colour off its measured reflection, linear", 0.0, float(np.abs(got - want).max()), 0.002, "")
	for part, worn in (("windscreen", ["paint", "windscreen"]), ("canopy", ["glass", "paint"])):
		got = wears(jet, part)
		yield result("layout.glass", f"{part} wearing {', '.join(worn)}" + ("" if got == worn else f" (it wears {', '.join(got)})"), 1, int(got == worn), 0, "")


def lining(jet):
	# The skin's inside (build.py LINING): the paint, double-sided, carries
	# the cockpit's black (layout.panel finishes black), linear, as its extras'
	# `lining`, which the engine draws on its back faces; and nothing else in
	# the file carries extras but the exporter's names for a mesh's shape keys
	# (`targetNames`, the flex morph's, which three.js reads), so it writes no
	# stray custom property
	data = Path(jet.path).read_bytes()
	length = int.from_bytes(data[12:16], "little")
	gltf = json.loads(data[20:20 + length])
	materials = {m.get("name"): m for m in gltf.get("materials", [])}
	paint = materials.get("paint", {})
	c = np.asarray(FACTS["layout"]["panel"]["finishes"]["colours"]["black"], float) / 255
	want = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
	got = np.asarray(paint.get("extras", {}).get("lining", (math.inf,) * 3), float)
	yield result("layout.glass", "paint's lining off the cockpit's black, linear", 0.0, float(np.abs(got - want).max()) if got.shape == want.shape else math.inf, 0.002, "")
	yield result("layout.glass", "paint double-sided, so its lining draws", 1, int(bool(paint.get("doubleSided"))), 0, "")
	stray = [f"{kind} {item.get('name', index)}" for kind in ("scenes", "nodes", "meshes", "materials", "skins", "textures", "images")
		for index, item in enumerate(gltf.get(kind, [])) if item.get("extras") and not (kind == "materials" and item.get("name") == "paint" and set(item["extras"]) == {"lining"})
		and not (kind == "meshes" and set(item["extras"]) == {"targetNames"})]
	stray += ["asset"] * bool(gltf.get("asset", {}).get("extras")) + ["file"] * bool(gltf.get("extras"))
	yield result("layout.glass", f"extras on anything but the paint's lining{': ' + ', '.join(stray[:6]) if stray else ''}", 0, len(stray), 0, "items")


TAILED = (318.0, 45.0, 0.25)   # the station the glass over the canopy's lining is looked through from aft of, the shallowest look down (degrees) that meets the lining or the shelf ahead of it wherever it goes in, and the inches between looks


def tailed(jet):
	# The sights through the tail of the canopy's glass, from above and all
	# round, that meet none of what the canopy carries: with it up there is
	# nothing else behind them but the sky. (how many, of how many); the
	# canopy's parts ride it together, so as they stand at rest
	station, least, step = TAILED
	worn = {material for _, material in jet.model.meshes[jet.model.nodes[jet.model.index["canopy"]]["mesh"]]}
	rest = verify.pose(jet.joints, {})
	clear = FRAME.source(jet.model.parts(rest, {"glass"})["canopy"].reshape(-1, 3)).reshape(-1, 3, 3)
	metal = np.concatenate([jet.model.parts(rest, worn - {"glass"})["canopy"], jet.tris(["cockpit_canopy"])])
	metal = FRAME.source(metal.reshape(-1, 3)).reshape(-1, 3, 3)
	clear, metal = (t[t[..., 0].max(1) > low] for t, low in ((clear, station), (metal, station - 20)))
	points = []
	for t in clear:
		count = int(np.ceil(np.linalg.norm(np.roll(t, -1, axis=0) - t, axis=1).max() / step)) + 1
		share = np.array([(i + 1 / 3, j + 1 / 3) for i in range(count) for j in range(count - i)]) / count
		points.append(t[0] + share[:, :1] * (t[1] - t[0]) + share[:, 1:] * (t[2] - t[0]))
	points = np.concatenate(points)
	points = points[points[:, 0] > station]
	points = points[np.unique(np.floor(points / step), axis=0, return_index=True)[1]]   # one a cell of the glass, however finely it is cut
	missed = 0
	looks = [(e, a) for e in (least, 60.0, 80.0) for a in range(0, 360, 30)]
	for above, round_ in np.radians(looks):
		look = np.array([math.cos(above) * math.cos(round_), -math.sin(above), math.cos(above) * math.sin(round_)])
		missed += int((hits(metal, points - look * 0.05, look)[0] < 0).sum())
	return missed, len(points) * len(looks)


def banded(strap, screen, frame, pane, c):
	# The metal either side of the canopy's bow (layout.canopy band), from its
	# triangles in stations, waterlines and buttlines: the windscreen's strap
	# and its glass (screen), the canopy's bow frame and its glass (pane). How
	# wide each is along the skin, square to the bow, on the centreline and at
	# two heights on each side, from its glass's edge to where the two meet; and
	# the pane's lower forward corner: how far its lower edge there stands
	# above the same edge a corner's radius further aft
	band = c["band"]
	places = [("on the centreline", [0, 0, 0.01], [0, 0, 1], 0)] + [(f"at WL {w}, {side}", [0, w, 0], [0, 1, 0], sign) for w in (146.0, 153.0) for side, sign in (("left", -1), ("right", 1))]

	def along(tris, point, normal, sign):
		# where a part's section there starts and ends, near the bow
		cut = verify.cut(tris, np.array(point, float), normal).reshape(-1, 3)
		cut = cut[(np.abs(cut[:, 0] - c["bow"]["station"]) < 12) & (cut[:, 2] * sign >= 0)] if len(cut) else cut
		return (cut[np.argmin(cut[:, 0])], cut[np.argmax(cut[:, 0])]) if len(cut) else (np.full(3, math.nan),) * 2

	def square(a, b, tris, end, point, normal, sign):
		# how far apart two points are, square to the part's edge at the bow
		# (its section's end) as it runs an inch above and below
		apart = b - a
		if sign:
			low, high = (along(tris, np.array(point) + np.array(normal) * k, normal, sign)[end] for k in (-1, 1))
			edge = (high - low) / np.linalg.norm(high - low)
			apart = apart - edge * (apart @ edge)
		return float(np.linalg.norm(apart))
	for where, *place in places:
		(ahead, met), (_, clear) = (along(t, *place) for t in (strap, screen))
		(joined, _), (glass, _) = (along(t, *place) for t in (frame, pane))
		yield result("layout.canopy", f"the windscreen's strap {where}, its width", band["across"]["windscreen"], square(clear, met, strap, 1, *place) if ahead[0] <= clear[0] + 0.05 else math.nan, 0.15, "in")
		yield result("layout.canopy", f"the canopy's bow frame {where}, its width", band["across"]["canopy"], square(joined, glass, frame, 0, *place), 0.15, "in")
		yield result("layout.canopy", f"the canopy's bow frame off the windscreen's strap {where}", 0.0, joined[0] - met[0], 0.15, "FS in")
	corners, radius = pane.reshape(-1, 3), band["corner"]
	for side, sign in (("left", -1), ("right", 1)):
		low = corners[corners[:, 2] * sign > 0]
		start = low[np.argmin(low[:, 0] + np.where(low[:, 1] < c["sill"][0][1] + 2 * radius, 0, 1e3)), 0] if len(low) else math.nan
		foot = lambda a, b: float(np.min(low[(low[:, 0] >= start + a) & (low[:, 0] <= start + b), 1], initial=math.inf))
		yield result("layout.canopy", f"the canopy pane's lower forward corner, {side}: its lower edge there above its line aft of it", 0.6 * radius, foot(0, 0.15 * radius) - foot(radius, 1.7 * radius), 0.4 * radius, "in")


def mounted(frame, pane, c):
	# What the canopy carries on its bow frame (layout.panel canopy) against
	# the frame's metal and the glass aft of it, their triangles in stations,
	# waterlines and buttlines: the fittings whose feet stand nearer the glass
	# than the metal (built where a wider frame had been, all of them did, and
	# showed from the seat as handles and mirrors hung on the bare glass), and
	# how far the feet that end on the skin stand off the metal
	m = c["mirrors"]
	feet = [("the lights' box", c["lights"]["mount"]), ("the chart light", c["chart"]["mount"])]
	for name, mount, links in zip(("the centre mirror", "the left mirror", "the right mirror"), m["mounts"], m["links"], strict=True):
		feet += [(name, mount)] + [(name, end) for _, end in links]
	lugs = [("the left hand-hold" if side > 0 else "the right hand-hold", [s, w, side * b]) for s, w, b in c["handholds"]["lugs"] for side in (1, -1)]
	points = np.array([p for _, p in feet + lugs], float)
	metal, glass = closest(points, frame), closest(points, pane)
	hung = sorted({name for (name, _), on, off in zip(feet + lugs, metal, glass) if not on < off})
	yield result("layout.canopy", f"fittings on the bow nearer the glass than the frame's metal{': ' + ', '.join(hung) if hung else ''}", 0, len(hung), 0, "fittings")
	yield result("layout.canopy", "the bow's fittings' feet off the frame's metal, the most", 0.0, float(metal[: len(feet)].max()), 0.25)   # an arm's end its own radius inside the skin


def wears(jet, name):
	# the materials a part's faces wear, by name
	mesh = jet.model.nodes[jet.model.index[name]]["mesh"]
	if mesh is None:
		raise KeyError(f"{name} has no mesh")
	return sorted({str(material) for _, material in jet.model.meshes[mesh]})


def lenses(jet):
	# The lamps' lenses (layout.lights lenses): each wears its glass's finish,
	# the finish's base colour the colour the photos read unlit (in linear
	# light, as build.py lays it), and each its measured size: the LEX lenses'
	# and the strobes' length along the station and width up the side (the
	# LEX's narrowed near its aft end, 5/6 of the way aft, a ring ahead of its
	# rounding), the tail light's across both ways, the fold lights' across
	L = FACTS["layout"]["lights"]["lenses"]
	base = colours(jet.path)
	for finish, colour in L["colours"].items():
		c = np.asarray(colour, float) / 255
		want = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
		got = np.asarray(base.get(finish, (math.inf,) * 3), float)
		yield result("layout.lights", f"{finish} lenses' base colour off the photos', linear", 0.0, float(np.abs(got - want).max()), 0.002, "")
	for part, finish in LENSES.items():
		worn = wears(jet, part)
		yield result("layout.lights", f"{part} wearing {finish}" + ("" if worn == [finish] else f" (it wears {', '.join(worn)})"), 1, int(worn == [finish]), 0, "")
	for side in ("left", "right"):
		for key, size in ((f"position_lex_{side}", L["lex"]), (f"strobe_{side}", L["strobe"])):
			p = jet.points([f"lamp_{key}"])
			length = p[:, 0].max() - p[:, 0].min()
			yield result("layout.lights", f"{key} lens's length", size["length"], length, 0.3)
			yield result("layout.lights", f"{key} lens's width", size["width"], p[:, 1].max() - p[:, 1].min(), 0.3)
			if "proud" in size:
				# how far it stands off its fin's face: the most over the least
				# of its corners' distances from it, its back a little under it
				yield result("layout.lights", f"{key} lens's height off its fin", size["proud"], float(closest(np.unique(p, axis=0), jet.points([f"fin_{side}"]).reshape(-1, 3, 3)).max()), 0.1)
			if "aft" in size:
				# its lower edge level: its middle falls as it narrows
				low = [jet.cut([f"lamp_{key}"], [p[:, 0].min() + length * share, 0, 0], [1, 0, 0])[:, 1].min() for share in (0.1, 0.8)]
				yield result("layout.lights", f"{key} lens's lower edge's fall from its forward end to near its aft", 0.7 * (size["fall"] - size["width"] * (1 - size["aft"]) / 1.7), low[0] - low[1], 0.12)
				ring = jet.cut([f"lamp_{key}"], [p[:, 0].min() + length * 5 / 6, 0, 0], [1, 0, 0])
				yield result("layout.lights", f"{key} lens's width near its aft end (5/6 of the way aft)", size["width"] * size["aft"], ring[:, 1].max() - ring[:, 1].min(), 0.15)
		p = jet.points([f"lamp_position_fold_{side}"])
		yield result("layout.lights", f"position_fold_{side} lens across", L["fold"]["width"], p[:, 2].max() - p[:, 2].min(), 0.3)
	p = jet.points(["lamp_position_tail"])
	for i, word in ((1, "up"), (2, "across")):
		yield result("layout.lights", f"tail light's lens {word}", L["tail"]["diameter"], p[:, i].max() - p[:, i].min(), 0.3)


def buried(jet, part, carrier, outward, reach=1.0):
	# The share of a flush lens's or strip's outer face (its faces turned
	# toward `outward`, model frame) lying under the skin of what it stands
	# on: a ray out along each such face's normal from its middle that meets
	# the carrier within `reach` inches. A plate laid as a chord across a
	# curved face sinks its middle under it
	t, c = jet.tris([part]), jet.tris([carrier])
	low, high = t.reshape(-1, 3).min(0) - 3 * FRAME.unit, t.reshape(-1, 3).max(0) + 3 * FRAME.unit
	c = c[(c.min(1) <= high).all(-1) & (c.max(1) >= low).all(-1)]   # the carrier's triangles whose bounds meet the lens's
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	area = np.linalg.norm(n, axis=1) / 2
	unit = n / np.maximum(2 * area, 1e-12)[:, None]
	outer = (unit @ outward > 0.3) & (area > 0)
	if not outer.any():
		return math.nan
	# but not the wall round its edge, which on a sloping skin turns some way
	# outward too, and out along whose normals the slope below it lies
	middle = (unit[outer] * area[outer, None]).sum(0)
	outer &= unit @ (middle / np.linalg.norm(middle)) > 0.6
	under = sum(area[k] for k in np.nonzero(outer)[0]
		if (d := first_hit(c, t[k].mean(0) + unit[k] * 1e-6, unit[k])) is not None and d < reach * FRAME.unit)
	return float(under / area[outer].sum())


def aloft(t, c, reach=3.0):
	# How far a plate laid on a skin stands off it, the furthest: its faces
	# (N, 3, 3) turned the skin's way out beneath it (the skin's triangles `c`
	# within `reach` inches, their normals' mean), each from its middle back
	# along its own normal to the skin, in inches; NaN when none turns that
	# way. A flat plate on a curved face stands off it along one side
	if not len(t):
		return math.nan
	low, high = t.reshape(-1, 3).min(0) - reach * FRAME.unit, t.reshape(-1, 3).max(0) + reach * FRAME.unit
	c = c[(c.min(1) <= high).all(-1) & (c.max(1) >= low).all(-1)]
	m = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]).sum(0)
	outward = m / max(np.linalg.norm(m), 1e-12)
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	area = np.linalg.norm(n, axis=1) / 2
	unit = n / np.maximum(2 * area, 1e-12)[:, None]
	outer = (unit @ outward > 0.3) & (area > 0)
	if not outer.any():
		return math.nan
	found = [d for k in np.nonzero(outer)[0] if (d := first_hit(c, t[k].mean(0), -unit[k])) is not None and d < reach * FRAME.unit]
	return max(found) / FRAME.unit if found else math.nan


def first_hit(tris, origin, direction):
	# The distance along a ray to the nearest triangle it meets (model units), or None
	v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
	e1, e2 = v1 - v0, v2 - v0
	p = np.cross(direction, e2)
	det = (e1 * p).sum(1)
	ok = np.abs(det) > 1e-12
	inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
	s = origin - v0
	u = (s * p).sum(1) * inv
	q = np.cross(s, e1)
	v = (direction * q).sum(1) * inv
	d = (e2 * q).sum(1) * inv
	met = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (d > 1e-9)
	return float(d[met].min()) if met.any() else None


def slot_open(tris, ends, side, outboard=4.0, above=6.0):
	# A slot cut down through a surface along the line between two ends ([FS,
	# WL, BL] each): (the least a ray straight down from above the line falls
	# past the line before meeting anything, inf for a miss; the most the
	# surface `outboard` inches outboard of the line lies below it), at 19
	# points along the line
	drops, beside = [], []
	down = np.array([0.0, -1.0, 0.0])
	for t in np.linspace(0.05, 0.95, 19):
		q = ends[0] + (ends[1] - ends[0]) * t
		for origin, out in ((q, drops), (q + [0, 0, outboard * side], beside)):
			d = first_hit(tris, origin + [0, above, 0], down)
			out.append(math.inf if d is None else d - above)
	return min(drops), max(beside)


def speckle(tris, uvs, image):
	# How far the paint down a duct stands apart round one stretch of it: the
	# atlas's brightness where rays square from its axis (layout.inlet duct
	# sections) meet its walls, 48 round it every 2 in, the 5th to 95th in a
	# hundred over each 8 in, the widest, and where. The light fades evenly down
	# a duct; a bake with a sample or none finding the sky speckles it
	run = np.array(FACTS["layout"]["inlet"]["duct"]["sections"], float)
	side = np.sign(tris[..., 2].mean())
	widest = (0.0, None)
	for start in range(470, 534, 8):
		seen = []
		for station in range(start, start + 8, 2):
			centre = np.array([station, np.interp(station, run[:, 0], run[:, 2]), side * np.interp(station, run[:, 0], run[:, 1])])
			for turn in np.linspace(0, 2 * math.pi, 48, endpoint=False):
				k, at = hits(tris, centre[None], np.array([0.0, math.cos(turn), math.sin(turn)]))
				if k[0] >= 0:
					uv = uvs[k[0]]
					seen.append(float(sample(image, (uv[0] + at[0] @ (uv[1:] - uv[0]))[None])[0]))
		if len(seen) < 96:
			raise ValueError(f"only {len(seen)} of 192 rays meet the duct's walls at FS {start}-{start + 8}")
		widest = max(widest, (float(np.ptp(np.percentile(seen, [5, 95]))), start), key=lambda w: w[0])
	return widest


def hits(tris, origins, direction):
	# Where rays from each origin (N, 3) along one direction first meet the
	# triangles: (triangle index, barycentric (u, v)) per ray, index -1 for a miss
	v0, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	p = np.cross(direction, e2)
	det = (e1 * p).sum(1)
	ok = np.abs(det) > 1e-12
	inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
	q = np.cross(e1, direction)
	out, bary = np.full(len(origins), -1), np.zeros((len(origins), 2))
	for i, o in enumerate(origins):
		s = o - v0
		u = (s * p).sum(1) * inv
		c = np.cross(s, e1)
		v = (direction * c).sum(1) * inv
		d = (e2 * c).sum(1) * inv
		met = ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (d > 1e-9)
		if met.any():
			k = int(np.argmin(np.where(met, d, np.inf)))
			out[i], bary[i] = k, (u[k], v[k])
	return out, bary


def open_to(tris, points, normals, count=200):
	# Whether anything outside the jet can see each point of its faces (N, 3,
	# the frame's [FS, WL, BL], normals outward): one of `count` directions
	# spread evenly over the sphere, on the face's own side, meets none of the
	# triangles
	i = np.arange(count) + 0.5
	polar, turn = np.arccos(1 - 2 * i / count), 2 * np.pi * i / ((1 + math.sqrt(5)) / 2)
	directions = np.stack([np.cos(turn) * np.sin(polar), np.sin(turn) * np.sin(polar), np.cos(polar)], -1)
	origins, found = points + normals * 0.01, np.zeros(len(points), bool)
	if not len(points):
		return found
	low, high = tris.min(1), tris.max(1)
	near = tris[((low <= points.max(0) + 3) & (high >= points.min(0) - 3)).all(1)]
	for d in directions:
		# most rays stop at the next face along: only the rest try the whole jet
		left = np.flatnonzero(~found & (normals @ d > 0.02))
		if len(left):
			left = left[hits(near, origins[left], d)[0] < 0]
		if len(left):
			found[left[hits(tris, origins[left], d)[0] < 0]] = True
	return found


def head_on(tris, origin, direction):
	# Where a ray first meets the triangles (model frame), as a station, and
	# whether that face stands across the jet's axis, its normal within 37 deg
	# of it (a cap across a duct; a wall lies along it); None for a miss
	k, bary = hits(tris, origin[None], direction)
	if k[0] < 0:
		return None
	t = tris[k[0]]
	n = np.cross(t[1] - t[0], t[2] - t[0])
	point = t[0] + (t[1] - t[0]) * bary[0, 0] + (t[2] - t[0]) * bary[0, 1]
	return float(FRAME.source(point[None])[0, 0]), bool(abs(n[0]) > 0.8 * np.linalg.norm(n))


def axial(points):
	# Points by their engine's axis (engine.buttline, engine.angle;
	# layout.nozzle waterline): their stations, how far each lies off it, in,
	# and its turn round it, degrees clockwise from the top seen from behind
	engine = FACTS["engine"]
	axis = value(engine["buttline"]) * 12 - (points[:, 0] - value(FACTS["reference"]["station"])) * math.tan(math.radians(value(engine["angle"])))
	up, out = points[:, 1] - FACTS["layout"]["nozzle"]["waterline"], points[:, 2] - np.sign(points[:, 2]) * axis
	return points[:, 0], np.hypot(up, out), np.degrees(np.arctan2(out, up)) % 360


def spokes(turns, gap=0.5):
	# How many groups turns round an axis make, a group's neighbours more than
	# `gap` degrees from it
	a = np.sort(np.asarray(turns, float))
	return int((np.append(np.diff(a), a[0] + 360 - a[-1]) > gap).sum()) if len(a) else 0


def works(jet, side):
	# What a tailpipe shows from behind (layout.burner holder, turbine): the
	# flameholder's rings, open between and inside; the spray bars and the
	# mixer's plates; the cone, the frame's struts and the last stage's blades
	b = FACTS["layout"]["burner"]
	h, t, casing = b["holder"], b["turbine"], b["liner"][1]
	row = lambda label, want, have, within, unit="in": result("layout.burner", f"{side} engine's {label}", want, float(have), within, unit)
	station, off, turn = axial(jet.points([f"turbine_{side}"]))
	at = lambda want: np.abs(station - want) < 0.02
	ring = off[at(b["flameholder"]) & (off > h["outer"][0] - 0.05)]
	yield row("flameholder's outer ring's inner radius", h["outer"][0], ring.min(), 0.05)
	yield row("flameholder's outer ring's outer radius", h["outer"][1], ring.max(), 0.05)
	inner = (station > h["aft"] - 2 * (h["inner"][1] - h["inner"][0])) & (off < h["inner"][1] + 0.05) & (off > h["inner"][0] - 0.05)
	yield row("flameholder's inner ring's inner radius", h["inner"][0], off[inner].min(), 0.05)
	yield row("flameholder's inner ring's outer radius", h["inner"][1], off[inner].max(), 0.05)
	yield row("flameholder's inner ring's aft face", h["aft"], station[inner].max(), 0.05, "FS in")
	bars, plates, blades = h["bars"], h["lobes"], t["blades"]
	yield row("spray bars", bars["count"], spokes(turn[at(bars["station"]) & (np.abs(off - bars["reach"]) < 0.05)]), 0, "bars")
	yield row("mixer's plates", plates["count"], spokes(turn[at(plates["station"]) & (np.abs(off - plates["radius"]) < 0.05)], 2.0), 0, "plates")
	yield row("turbine blades", blades["count"], spokes(turn[at(blades["stations"][1]) & (np.abs(off - casing) < 0.05)]), 0, "blades")
	yield row("turbine frame's struts", t["frame"]["struts"], spokes(turn[at(t["frame"]["stations"][0]) & (np.abs(off - casing) < 0.05)]), 0, "struts")
	yield row("exhaust cone's tip", t["cone"][2], station[off < 0.1].max(), 0.05, "FS in")
	# up the pipe along the axis, 72 rays at each radius: inside the inner ring
	# and between the two nothing stands across at the flameholder but the link
	# and the braces (4 parts in 100 of the way round at the radius, and 8), and
	# every ray ends on the pipe's own parts
	names = sorted(jet.parts())
	owner = np.concatenate([np.full(len(p), i) for i, p in enumerate(jet.tris([n]) for n in names)])
	every = jet.tris(names)
	sign = 1 if side == "right" else -1
	slope = math.tan(math.radians(value(FACTS["engine"]["angle"])))
	aft = b["liner"][0] + 20
	axis = value(FACTS["engine"]["buttline"]) * 12 - (aft - value(FACTS["reference"]["station"])) * slope
	direction = FRAME.axes @ np.array([-1.0, 0.0, sign * slope])
	direction /= np.linalg.norm(direction)
	allowed = {names.index(n) for n in (f"turbine_{side}", "fuselage")}
	beside = 0
	for label, radius, least in (("inside the flameholder's inner ring", h["inner"][0] - 0.6, 1.0), ("between the flameholder's rings", (h["inner"][1] + h["outer"][0]) / 2, 0.8)):
		a = np.radians(np.arange(72) * 5.0 + 1.3)
		origins = FRAME.model(np.c_[np.full(72, aft), FACTS["layout"]["nozzle"]["waterline"] + radius * np.cos(a), sign * axis + radius * np.sin(a)])
		k, _ = hits(every, origins, direction)
		beside += sum(int(i < 0 or owner[i] not in allowed) for i in k)
		past = [i >= 0 and FRAME.source(every[i]).max(0)[0] < b["flameholder"] - 3 for i in k]
		yield row(f"share of rays {label} that pass it, short of {least:g}", 0.0, max(0.0, least - float(np.mean(past))), 0.0, "of the rays")
	yield row("rays up the pipe meeting another part or none", 0, beside, 0, "rays")


def strays(jet, name, stations, count=24, beyond=(), without=()):
	# Rays from a duct's axis meeting another part (but one of `beyond`, what
	# stands at its end), or nothing, before the
	# duct's own faces, or meeting those from behind (turned away from the
	# duct, the bake shades them from outside it, at the occlusion's floor):
	# from the middle of its section at each station (the cut's loop smallest
	# across, inside an outer skin's), `count` of them aft and sideways; a
	# station the duct does not reach counts every ray. The parts named in
	# `without` stop none
	names = [n for n in sorted(jet.parts()) if n not in without]
	tris = [jet.tris([n]) for n in names]
	owner = np.concatenate([np.full(len(t), i) for i, t in enumerate(tris)])
	every = np.concatenate(tris)
	turns = [(math.sqrt(1 - z * z), z, 2.39996 * i) for i, z in enumerate(np.linspace(0.05, 1.0, count))]
	directions = [FRAME.axes @ np.array([z, r * math.cos(a), r * math.sin(a)]) for r, z, a in turns]
	origins, stray = [], 0
	for station in stations:
		q = jet.cut([name], [station, 100, 0], [1, 0, 0])
		found = [l for l in loops(q[:, 1:].reshape(-1, 2, 2)) if len(l) > 8] if len(q) else []
		if not found:
			stray += count
			continue
		loop = min(found, key=lambda l: float(np.ptp(l, axis=0).sum()))
		origins.append([station, *loop.mean(0)])
	if not origins:
		return stray
	# the faces within 60 in of the origins: a ray that goes further has left the duct
	source = FRAME.source(every.reshape(-1, 3)).reshape(-1, 3, 3)
	lo, hi = np.min(origins, 0) - 60, np.max(origins, 0) + 60
	near = ((source.max(1) >= lo) & (source.min(1) <= hi)).all(1)
	every, owner = every[near], owner[near]
	origins = FRAME.model(np.array(origins))
	normals = np.cross(every[:, 1] - every[:, 0], every[:, 2] - every[:, 0])
	for direction in directions:
		met = hits(every, origins, direction / np.linalg.norm(direction))[0]
		k = np.maximum(met, 0)
		stray += int(((met < 0) | ~np.isin(owner[k], [names.index(n) for n in (name, *beyond)]) | (normals[k] @ direction > 0)).sum())
	return stray


def undrawn(names):
	# The parts named that the game leaves undrawn while the gear's doors are
	# shut (web/src/game/joints.ts bays()): the stowed legs and what they
	# carry, their doors and strips drawn
	return tuple(n for n in names if n.startswith("gear_") and not n.startswith("gear_door"))


def glimpsed(jet, view, face, middle, radius):
	# What the camera of `view` (layout.inlet duct view) sees of the engine's
	# face up the right duct: the share of 144 points over the face (its
	# station, its middle as (WL, BL), its radius) it sees, the fan standing in
	# it, and how far the duct's floor's edge across it stands under where the
	# photo has it at each of its points (down the picture), inches at the face
	names = [n for n in sorted(jet.parts()) if n not in undrawn(jet.parts())]
	tris = [FRAME.source(jet.tris([n]).reshape(-1, 3)).reshape(-1, 3, 3) for n in names]
	owner = np.concatenate([np.full(len(t), i) for i, t in enumerate(tris)])
	every = np.concatenate(tris)
	eye = np.array(view["eye"], float)
	near = (every[..., 0].max(1) > eye[0]) & (every[..., 0].min(1) < face + 10) & (every[..., 2].max(1) > 0) & (every[..., 2].min(1) < 60)
	every, owner = every[near], owner[near]
	fan = names.index("fan_right")
	seen = lambda aim: (lambda k: k >= 0 and owner[k] == fan)(int(hits(every, eye[None], aim / np.linalg.norm(aim))[0][0]))
	points = [(face, middle[0] + r * math.sin(t), middle[1] + r * math.cos(t)) for r in radius * np.sqrt((np.arange(6) + 0.5) / 6) for t in np.arange(24) * math.pi / 12]
	share = float(np.mean([seen(np.array(p) - eye) for p in points]))
	# the picture's axes, ahead of the camera, to its right and up, worked out
	# as (FS, BL, WL), then in this frame's order
	across, above, roll = np.radians(view["turn"])
	ahead = np.array([math.cos(above) * math.cos(across), math.cos(above) * math.sin(across), math.sin(above)])
	right = np.array([ahead[1], -ahead[0], 0.0]) / math.hypot(ahead[0], ahead[1])
	up = np.cross(right, ahead)
	right, up = right * math.cos(roll) + up * math.sin(roll), up * math.cos(roll) - right * math.sin(roll)
	ahead, right, up = (v[[0, 2, 1]] for v in (ahead, right, up))
	(u0, v0), (u1, v1, wide) = view["middle"], view["ring"]
	aim = lambda u, v: ahead + right * (u - u0) / view["focal"] + up * (v0 - v) / view["focal"]
	# the fan with nothing before it: where it ends of itself, by its rim, no
	# floor hides it, so the photo's edge is judged there no lower than that
	alone = every[owner == fan]
	bare = lambda aim: int(hits(alone, eye[None], aim / np.linalg.norm(aim))[0][0]) >= 0
	def foot(sees, u):
		low, high = v1, v1 + math.sqrt(max(wide ** 2 - (u - u1) ** 2, 0.0))   # down the column, from the circle's middle to its foot
		if not sees(aim(u, low)):
			return -math.inf
		for _ in range(9):
			between = (low + high) / 2
			low, high = (between, high) if sees(aim(u, between)) else (low, between)
		return low
	off = [(foot(seen, u) - min(v, foot(bare, u))) * radius / wide for u, v in view["floor"]]
	return share, off


def overlap(jet, name, parts, stations):
	# How far the corners of the parts named stand over the floor of a duct
	# they reach into, at most, inches: at each station, those within 2 in of
	# it that lie inside its section (the cut's loop smallest across), over the
	# section's lowest point; none inside, zero
	corners = np.unique(jet.points(list(parts)).round(3), axis=0)
	most = 0.0
	for station in stations:
		q = jet.cut([name], [station, 100, 0], [1, 0, 0])
		loop = min((l for l in loops(q[:, 1:].reshape(-1, 2, 2)) if len(l) > 8), key=lambda l: float(np.ptp(l, axis=0).sum()))
		at = corners[np.abs(corners[:, 0] - station) <= 2][:, 1:]
		a, b = loop, np.roll(loop, -1, 0)
		crossed = (a[None, :, 0] > at[:, None, 0]) != (b[None, :, 0] > at[:, None, 0])
		with np.errstate(divide="ignore", invalid="ignore"):
			where = a[None, :, 1] + (at[:, None, 0] - a[None, :, 0]) * (b - a)[None, :, 1] / (b - a)[None, :, 0]
		inside = (crossed & (at[:, None, 1] < where)).sum(1) % 2 == 1
		if inside.any():
			most = max(most, float(at[inside, 0].max() - loop[:, 0].min()))
	return most


def shades(jet, image, name, eyes, aims, keep):
	# The atlas's brightness where rays from each eye toward each aim (source
	# frame) first meet the named part, with where they meet it: (values,
	# points); a ray meeting another part first, or meeting it where keep(point)
	# is false, left out
	names = sorted(jet.parts())
	tris = [FRAME.source(jet.tris([n]).reshape(-1, 3)).reshape(-1, 3, 3) for n in names]
	owner = np.concatenate([np.full(len(t), i) for i, t in enumerate(tris)])
	every = np.concatenate(tris)
	own, uvs = jet.textured(names=[name])
	values, points = [], []
	for eye in eyes:
		for aim in aims:
			d = (aim - eye) / np.linalg.norm(aim - eye)
			k, bary = hits(every, eye[None], d)
			if k[0] < 0 or names[owner[k[0]]] != name:
				continue
			t = every[k[0]]
			point = t[0] + (t[1] - t[0]) * bary[0, 0] + (t[2] - t[0]) * bary[0, 1]
			if not keep(point):
				continue
			j, b = hits(own, (point - 0.2 * d)[None], d)
			if j[0] < 0:
				continue
			uv = uvs[j[0], 0] * (1 - b[0].sum()) + uvs[j[0], 1] * b[0, 0] + uvs[j[0], 2] * b[0, 1]
			values.append(float(sample(image, uv[None])[0]))
			points.append(point)
	return np.array(values), np.array(points).reshape(-1, 3)


def atlas(path, material="paint", colour=False, slot="baseColorTexture"):
	# A material's atlas a GLB carries (the paint's, or the stores' own), or
	# the map in another slot of its, as brightness 0..1 (H, W), or with colour
	# as sRGB 0..1 (H, W, 3); None for a draft, unpainted, or a slot without one
	import io
	from PIL import Image
	data = Path(path).read_bytes()
	length = int.from_bytes(data[12:16], "little")
	gltf = json.loads(data[20:20 + length])
	start = 20 + length
	binary = data[start + 8:]
	materials = {m.get("name"): m for m in gltf.get("materials", [])}
	texture = materials.get(material, {}).get("pbrMetallicRoughness", {}).get(slot)
	if texture is None:
		return None
	image = gltf["images"][gltf["textures"][texture["index"]]["source"]]
	view = gltf["bufferViews"][image["bufferView"]]
	raw = binary[view.get("byteOffset", 0): view.get("byteOffset", 0) + view["byteLength"]]
	return np.asarray(Image.open(io.BytesIO(raw)).convert("RGB" if colour else "L"), float) / 255


def overlaid(uvs, size):
	# The texels of an atlas `size` a side whose middles two or more of the
	# triangles (UVs, N, 3, 2) hold: one's paint shows on the other there
	held = np.zeros((size, size), np.uint8)
	for corners in uvs * size:
		low = np.clip(np.floor(corners.min(0)).astype(int), 0, size)
		high = np.clip(np.ceil(corners.max(0)).astype(int) + 1, 0, size)
		x, y = np.meshgrid(np.arange(low[0], high[0]) + 0.5, np.arange(low[1], high[1]) + 0.5)
		sides = [(b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) for a, b in zip(corners, np.roll(corners, -1, 0))]
		inside = np.minimum.reduce(sides) > 0.01
		inside |= np.maximum.reduce(sides) < -0.01
		held[low[1]:high[1], low[0]:high[0]] += inside
	return int((held > 1).sum())


UNTEXTURED = ("glass", "windscreen", "lights", "burner", "display") + tuple(FACTS["layout"]["lights"]["lenses"]["colours"])   # the materials the engine draws itself: the lenses' too

MARKING = 20   # pixels per inch the markings' ink is drawn at (build.py's)
MARGIN = 2.0   # inches of paint round a marking's box its check reads
# and round those with something else so near: the serial number under the
# type, the grey beyond the stars' blue band, the slot over the ramp's panels
MARGINS = {"type": 0.7, "stars": 0.4, "ramp": 0.3, "chips": 0.15, "primer": 0.15, "hole": 0.7}
STEPS = dict.fromkeys(("blade_not", "blade_paint", "blade_scar", "chips", "hole", "nick", "port", "primer", "tape"), 0.1)   # inches between the points a marking is read at, for those under an inch high or wide (others 0.25)
SLOTTED = {"ramp": 0.25}   # the brightness (its panels 0.42 at their darkest, the slot 0.16) under which the margin over a marking is the dark of the LEX's root slot (layout.lex slot), whose edge crosses it, and is left out
FINE = 0.15    # inches round a marking's fine lines its check reads them among
FAINT = 0.15   # the change in the paint's brightness under which a marking is read in one colour
BORDER = 1.2   # inches inside a marking's box its inner correlation leaves out: the walkway's 1 in outline
BLUR = 0.15    # inches: the blur a marking's ink is read against, the atlas's texel (0.11 in)
SOFT = 0.08    # inches: the blur fine lines and small spots are read against: the build's own, half a texel, and the reading's between texels. At a texel's a dot an inch over read darker than black, and lines close together ran into one
EDGE = 0.1     # inches either side of a marking's edges its contrast leaves out: about the atlas's texel (0.117 in at 8192). At 0.4, for the 4096 atlas's 0.35 in, the number's 0.55 in strokes and the type's 0.27 in ones kept no ink to read


def finishing():
	# finish.py, the paint's drawing and weathering, loaded from beside this
	# file (run with -I, the script's own folder is off the path)
	import importlib.util
	if "finish" not in sys.modules:
		spec = importlib.util.spec_from_file_location("finish", HERE / "finish.py")
		module = importlib.util.module_from_spec(spec)
		sys.modules["finish"] = module
		spec.loader.exec_module(module)
	return sys.modules["finish"]


def paint_at(tris, uvs, image, points, direction, near):
	# The atlas's brightness where rays from points (N, 3) along a direction
	# first meet the near triangles (a mask), with the triangle each meets
	# and where: (values, triangle index or -1, hit points); NaN for a miss
	k, bary = hits(tris[near], points, direction)
	values, index, at = np.full(len(points), np.nan), np.full(len(points), -1), np.full((len(points), 3), np.nan)
	met = k >= 0
	if met.any():
		i = np.flatnonzero(near)[k[met]]
		u, v = bary[met].T
		values[met] = sample(image, uvs[i, 0] * (1 - u - v)[:, None] + uvs[i, 1] * u[:, None] + uvs[i, 2] * v[:, None])
		index[met] = i
		at[met] = tris[i, 0] + (tris[i, 1] - tris[i, 0]) * u[:, None] + (tris[i, 2] - tris[i, 0]) * v[:, None]
	return values, index, at


def markings_drawn(jet, image, colour=None):
	F = FACTS
	tris, uvs = jet.textured()
	normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	normals = normals / np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]
	# each marking (layout.markings) drawn where its place puts it and the
	# right way round, in its ink: the atlas read over the marking's box
	# and MARGIN of paint round it, laid flat on the skin at its place and
	# cast from its face (the texels within 1.5 in of that plane, as the
	# build paints them), against the figure's ink (finish.py) at the same
	# points, their correlation (a marking 3 in off its place, or NAVY
	# reversed, correlates under 0.5; the margin holds a placard's own
	# edges, whose lettering is finer than a texel); and the ink against
	# the paint round it, the median read where the ink covers all within
	# EDGE against where it covers none within EDGE (across its edges the
	# atlas's texel blurs the two together, and a straight line through
	# every read took the ink 30% too light). One of several laid at one
	# place (an antenna's primer, scuffs and wear, a vent's mesh, bars and
	# slots) is read with the others' inks taken out (tinted()): each
	# multiplies the paint, whichever was laid first; and clear of any ink that
	# leaves less than half of it, or of one painted its own colour, through
	# which nothing reads. One painted its own colour is read against the
	# fins' band it lies on (on their outer faces alone), or against the paint
	# round it where it lies on none. One the paint's
	# brightness hardly shows (FAINT: worn paint, of another hue) is read by
	# its hue: the one of `colour`'s channels (a function giving the atlas's)
	# it changes most, over the brightness, which takes the shade out
	laid = [marking_laid(key, spec, place, tris, normals) for key, spec in F["layout"].get("markings", {}).items() if isinstance(spec, dict) and "places" in spec for place in spec["places"]]
	for m in laid:
		key, spec, place, label, centre, normal, across, up = (m[k] for k in ("key", "spec", "place", "label", "centre", "normal", "across", "up"))
		margin = MARGINS.get(key, MARGIN)
		pad = int(round(margin * MARKING))
		ink = np.pad(m["ink"], pad)
		h, w = ink.shape
		length, height = w / MARKING, h / MARKING
		step = STEPS.get(key, 0.25)
		gx, gy = np.meshgrid(np.arange(step / 2, length, step), np.arange(step / 2, height, step))
		u, v = gx.ravel() / length, gy.ravel() / height
		read = np.c_[1 - u if place.get("mirror") else u, v]
		expected = sample(blurred(ink), read)
		reach = int(round(EDGE * MARKING))
		core, clear = sample(eroded(ink >= 0.999, reach), read) >= 0.999, sample(eroded(ink <= 0.001, reach), read) >= 0.999
		flat = centre + (u - 0.5)[:, None] * length * across - (v - 0.5)[:, None] * height * up
		near = ((tris.min(1) <= flat.max(0) + 4) & (tris.max(1) >= flat.min(0) - 4)).all(1)
		j, bj = hits(tris[near], flat + (spec.get("depth", 1.5) + 0.5) * normal, -normal)
		met = j >= 0
		i = np.where(near)[0][np.maximum(j, 0)]
		point = tris[i, 0] + (tris[i, 1] - tris[i, 0]) * bj[:, :1] + (tris[i, 2] - tris[i, 0]) * bj[:, 1:]
		met &= np.abs((point - centre) @ normal) < spec.get("depth", 1.5)
		# (its ink, not the margin round it, which reaches past a small blade)
		drawn = expected > 0.25
		if met[drawn].sum() < 0.5 * drawn.sum():
			raise ValueError(f"the {label} lies off the painted skin: {met[drawn].sum()} of its ink's {drawn.sum()} points on it")
		uv = uvs[i[met], 0] * (1 - bj[met].sum(1))[:, None] + uvs[i[met], 1] * bj[met, :1] + uvs[i[met], 2] * bj[met, 1:]
		bright = np.array([0.299, 0.587, 0.114])
		shown, inked, channel = sample(image, uv), expected[met], None
		banded = F["layout"]["markings"].get("band") if "ink" not in spec else None
		banded = banded and place["face"] in ("right", "left") and normal[2] * centre[2] > 0 and banded["waterlines"][0] < place["at"][1] < banded["waterlines"][1]
		target = float(np.array(spec["ink"]) @ bright) if "ink" in spec else float(np.array(spec["colour"]) @ bright) / (float(np.array(F["layout"]["markings"]["band"]["colour"]) @ bright) if banded else 255 * float(np.median(shown[clear[met]])))
		if "ink" in spec and colour is not None and abs(1 - target) < FAINT:
			channel = int(np.argmax(np.abs(np.array(spec["ink"]) / target - 1)))
			shown, target = sample(colour()[..., channel], uv) / np.maximum(shown, 1e-3), float(spec["ink"][channel] / target)
		beside = ((gx < margin) | (gx > length - margin) | (gy < margin) | (gy > height - margin)).ravel()[met]
		seen, alone = ~(beside & (shown < SLOTTED.get(key, -1.0))), True
		facing = normals[i[met]] * np.sign(normals[i[met]] @ normal)[:, None]
		for other in laid:
			if other is not m:
				left = tinted(other, point[met], facing, bright)
				alone &= bool((left > 0.999).all())
				if np.array(other["spec"].get("ink", [0, 0, 0])) @ bright < 0.5:
					seen &= left > 0.98
				else:
					shown = shown / (left if channel is None else tinted(other, point[met], facing, np.eye(3)[channel]) / left)
		shown, inked = shown[seen], inked[seen]
		lighter = -1 if target > 1 else 1
		core, clear = core[met][seen], clear[met][seen]
		if core.sum() < 10:
			# lines too fine to hold a point EDGE in from both their edges: the
			# paint among them alone, clear of the ends of them all, as the bare
			# paint round them would answer for lines drawn in their gaps; and
			# their ink fitted against how much of it each point's blur holds,
			# read at none and at all. A line of a texel or two reads 0.6-0.8 where
			# it belongs, 0.2 a tenth of an inch along, less than nothing in a gap
			fine = int(round(FINE * MARKING))
			inked = sample(blurred(ink, SOFT), read)[met][seen]
			among, where = sample(eroded(eroded(ink <= 0.001, fine) < 0.5, 2 * fine), read)[met][seen] > 0.5, "among its fine lines against their ink"
			if among.sum() < 10:
				# a small spot (a drain's port, a chip), with no lines to lie among
				among, where = np.ones(len(shown), bool), "over its spot and round it against its ink"
			yield result("layout.markings", f"{label}: the paint {where} drawn there ({among.sum()} points), their correlation", 1.0, float(-lighter * np.corrcoef(shown[among], inked[among])[0, 1]), 0.5, "share")
			rise, bare = np.polyfit(inked, shown, 1)
			yield result("layout.markings", f"{label}: its fine lines' ink against the paint round them, fitted ({seen.sum()} points)", target, float((bare + rise) / bare), 0.12, "share")
			continue
		yield result("layout.markings", f"{label}: the paint over its box and round it against its ink drawn there ({seen.sum()} points), their correlation", 1.0, float(-lighter * np.corrcoef(shown, inked)[0, 1]), 0.3, "share")
		# and inside its box clear of its border, where the drawing
		# varies at what a texel holds: over the box and round it the
		# walkway's outline outweighed its stripes, falling the wrong way
		# (a placard's lettering, finer than a texel, is left out, and one read
		# through another's ink, whose lines' blur stays in it)
		inner = ((gx > margin + BORDER) & (gx < length - margin - BORDER) & (gy > margin + BORDER) & (gy < height - margin - BORDER)).ravel()[met][seen]
		if alone and inner.sum() > 20 and np.std(inked[inner]) > 0.1:
			yield result("layout.markings", f"{label}: the paint inside its box, {BORDER} in clear of its border, against its ink drawn there ({inner.sum()} points), their correlation", 1.0, float(-lighter * np.corrcoef(shown[inner], inked[inner])[0, 1]), 0.3, "share")
		if clear.sum() < 10:
			raise ValueError(f"the {label}: {clear.sum()} points clear of its ink, {EDGE} in from its edges")
		yield result("layout.markings", f"{label}: its ink against the paint round it ({core.sum()} and {clear.sum()} points)", target, float(np.median(shown[core]) / np.median(shown[clear])), 0.06, "share")


def marking_laid(key, spec, place, tris, normals):
	# A marking at one of its places (layout.markings), laid flat on the skin
	# there as the build lays it: its label, the place's middle on the skin,
	# the way out of it, the ways across and up it as it is read, and its ink
	face, (a, b) = place["face"], place["at"]
	label = f"{key} on the {face}" + (f" at {a:g}, {b:g}" if sum(p["face"] == face for p in spec["places"]) > 1 else "")
	if face in ("right", "left"):
		side = 1.0 if face == "right" else -1.0
		start, aim, reference = np.array([a, b, place.get("from", side * 400.0)]), np.array([0.0, 0.0, -side]), np.array([0.0, 1.0, 0.0])
	else:
		start, aim, reference = np.array([a, 400.0 if face == "top" else -200.0, b]), np.array([0.0, -1.0 if face == "top" else 1.0, 0.0]), np.array([-1.0, 0.0, 0.0])
	k, bary = hits(tris, start[None], aim)
	if k[0] < 0:
		raise KeyError(f"no painted skin under the {label}")
	t = tris[k[0]]
	centre = t[0] + (t[1] - t[0]) * bary[0, 0] + (t[2] - t[0]) * bary[0, 1]
	normal = normals[k[0]] * -np.sign(normals[k[0]] @ aim)
	up = reference - normal * (reference @ normal)
	up /= np.linalg.norm(up)
	across = np.cross(normal, up)   # source axes are left-handed: across reads left to right seen from outside
	turn = math.radians(place.get("turn", 0.0))
	up, across = up * math.cos(turn) - across * math.sin(turn), across * math.cos(turn) + up * math.sin(turn)
	ink = traced_ink(place, centre, across, up) if spec["kind"] == "traced" else marking_ink(spec, aft=across[0] < 0)
	return {"key": key, "spec": spec, "place": place, "label": label, "centre": centre, "normal": normal, "across": across, "up": up, "ink": ink}


def blurred(ink, blur=BLUR):
	# A marking's ink as the atlas can hold it, blurred by about a texel: the
	# placard's lettering, finer than one, read as noise against it
	from PIL import Image, ImageFilter
	return np.asarray(Image.fromarray((ink * 255).round().astype(np.uint8)).filter(ImageFilter.GaussianBlur(blur * MARKING)), float) / 255


def tinted(marking, points, facing, weights):
	# How much of the paint's brightness, its red, green and blue so weighted, a
	# marking's ink leaves at points of the skin (marking_laid(); the way each
	# faces out): 1 clear of it, as on a thin blade's other side, and none of it
	# under one painted its own colour
	pad = int(round(2 * BLUR * MARKING))
	ink = blurred(np.pad(marking["ink"], pad))
	h, w = ink.shape
	off = points - marking["centre"]
	u, v = off @ marking["across"] * MARKING / w + 0.5, 0.5 - off @ marking["up"] * MARKING / h
	on = (np.abs(off @ marking["normal"]) < marking["spec"].get("depth", 1.5)) & (u > 0) & (u < 1) & (v > 0) & (v < 1) & (facing @ marking["normal"] > 0.2)
	out = np.ones(len(points))
	if on.any():
		u, v = u[on], v[on]
		out[on] = 1 - sample(ink, np.c_[1 - u if marking["place"].get("mirror") else u, v]) * (1 - float(np.array(marking["spec"].get("ink", [0, 0, 0])) @ weights))
	return out


def eroded(mask, reach):
	# A boolean image held only where all within `reach` pixels (a square)
	# holds too
	out = mask.copy()
	for _ in range(reach):
		inner = out.copy()
		inner[1:] &= out[:-1]
		inner[:-1] &= out[1:]
		inner[:, 1:] &= out[:, :-1]
		inner[:, :-1] &= out[:, 1:]
		inner[1:, 1:] &= out[:-1, :-1]
		inner[1:, :-1] &= out[:-1, 1:]
		inner[:-1, 1:] &= out[1:, :-1]
		inner[:-1, :-1] &= out[1:, 1:]
		inner[0], inner[-1], inner[:, 0], inner[:, -1] = False, False, False, False
		out = inner
	return out.astype(float)


SHADE = {"edge": "red", "rubber": "dark"}


def edges_red(jet):
	F = FACTS
	# the edged doors' edges red or dark (EDGED, edged(); layout.paint gear):
	# the atlas's colour across their edge faces, red over green, the median
	# (the shade alike on both)
	colour = atlas(jet.path, colour=True)
	for name in EDGED:
		red = np.array(F["layout"]["paint"]["gear"][edged(name)], float)
		_, edge_uvs = jet.textured((edged(name),), [name])
		if not len(edge_uvs):
			raise KeyError(f"{name} has no faces in {edged(name)}")
		middle = edge_uvs.mean(1)
		rgb = np.stack([sample(colour[..., c], middle) for c in range(3)], -1)
		yield result("paint.gear", f"{name}'s {SHADE[edged(name)]} edges ({len(middle)} faces): their colour's red over its green, the median", red[0] / red[1], float(np.median(rgb[:, 0] / np.maximum(rgb[:, 1], 1e-3))), 0.25 * red[0] / red[1], "share")


def greyed(jet):
	# the landing gear's white and chrome drawn in the jet's blue-grey: the
	# area of their faces, read at points spread over each, whose colour is
	# bluer than either finish comes (blue over red by 8 of 255, where white's
	# is 2, chrome's 3 and the greys' 17 and 19, 9 in the deepest corner's
	# dark, finish.depth()). A face narrowing to a point
	# over many texels held none past the bake's reach and drew the atlas's
	# fill, a thin line down a strut (build.py lend(), finish.tapering())
	colour = atlas(jet.path, colour=True)
	names = [n["name"] for n in jet.model.nodes if n["mesh"] is not None and n["name"].startswith("gear_") and "door" not in n["name"]]
	tris, uvs = jet.textured(("white", "chrome"), names)
	area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2
	spread = np.array([(a, b, 20 - a - b) for a in range(1, 19) for b in range(1, 20 - a)]) / 20
	points = np.einsum("pk,tkj->tpj", spread, uvs).reshape(-1, 2)
	blue = (sample(colour[..., 2], points) - sample(colour[..., 0], points)).reshape(len(tris), -1) > 8 / 255
	yield result("paint.gear", "landing gear's white and chrome drawn in the jet's grey", 0.0, float((blue.mean(1) * area).sum()), 0.1, "sq in")


def bordering(jet, image, light):
	# the paint beside the glass as light as the paint round it: the area of
	# the painted faces within 2 in of their own part's glass whose mean
	# brightness, the paint's by the occlusion's in its surface map (light), lies over 25% under the middle one of the paint within 3 in
	# facing their way (slivers of the canopy's frame a tenth of an inch wide,
	# under half a texel of the surface map, see 15-23% less of the sky than the
	# skin beside them and are rightly darker). The bake sampled faces there under a texel wide under
	# the glass, at near a third of their light: dark slivers beside the
	# canopy's glass (build.py lend(), shadowed()). One face alone, touching
	# the glass at a corner, showed at 0.17 sq in
	worlds = jet.model.worlds({})
	spread = np.array([(a, b, 12 - a - b) for a in range(1, 11) for b in range(1, 12 - a)]) / 12
	dark, count = 0.0, 0
	for i, n in enumerate(jet.model.nodes):
		if n["mesh"] is None or i not in worlds:
			continue
		W = worlds[i]
		panes = [FRAME.source((t @ W[:3, :3].T + W[:3, 3]).reshape(-1, 3)).reshape(-1, 3, 3) for t, material in jet.model.meshes[n["mesh"]] if material in ("glass", "windscreen")]
		if not panes or not any(material == "paint" for _, material in jet.model.meshes[n["mesh"]]):
			continue
		tris, uvs = jet.textured(("paint",), [n["name"]])
		beside = np.min([closest(p, np.concatenate(panes)) for p in (*tris.transpose(1, 0, 2), tris.mean(1))], axis=0) < 2
		cross = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
		area = np.linalg.norm(cross, axis=1) / 2
		facing, middle = cross / np.maximum(2 * area, 1e-12)[:, None], tris.mean(1)
		read = np.einsum("pk,tkj->tpj", spread, uvs).reshape(-1, 2)
		grey = (sample(image, read) * sample(light, read)).reshape(len(tris), -1).mean(1)
		for k in np.flatnonzero(beside & (area > 1e-4)):
			near = np.flatnonzero((np.linalg.norm(middle - middle[k], axis=1) < 3) & (facing @ facing[k] > 0.9))
			near = near[np.argsort(grey[near])]
			weight = np.cumsum(area[near])
			count += 1
			if grey[k] < 0.75 * grey[near[np.searchsorted(weight, weight[-1] / 2)]]:
				dark += float(area[k])
	if not count:
		raise ValueError("no painted face lies beside the glass")
	yield result("paint", f"paint within 2 in of the glass ({count} faces) drawn over 25% darker than the paint round it", 0.0, dark, 0.1, "sq in")


def capped(jet):
	# the radome's tip cap (layout.paint cap) its own colour ahead of its
	# joint and the radome grey behind it: the atlas's colour at the middle
	# of each fuselage face 1-8 in ahead of the joint (clear of the tip's
	# point and the joint's line) and 2-12 in behind it, red over blue, the
	# median (the shading alike on both: the cap's greige reads 1.06, the
	# greys 0.78-0.80)
	F = FACTS
	cap, paint, finish = F["layout"]["paint"]["cap"], F["layout"]["paint"], finishing()
	colour = atlas(jet.path, colour=True)
	tris, uvs = jet.textured(names=["fuselage"])
	ratio = lambda c: c[0] / c[2]
	grey = (ratio(paint["upper"]) + ratio(paint["lower"])) / 2
	middle_ = tris.mean(1)
	ahead = finish.ahead(cap, middle_[:, 0], middle_[:, 1])   # inches ahead of the joint, which leans
	for what, low, high, want in (("ahead of its joint", 1, 8, ratio(cap["colour"])), ("behind its joint", -12, -2, grey)):
		pick = (ahead > low) & (ahead < high)
		if not pick.any():
			raise KeyError(f"no fuselage faces {low:g} to {high:g} in ahead of the joint")
		middle = uvs[pick].mean(1)
		rgb = np.stack([sample(colour[..., c], middle) for c in range(3)], -1)
		yield result("paint.cap", f"radome's tip cap: the paint {what} ({int(pick.sum())} faces), red over blue, the median", want, float(np.median(rgb[:, 0] / np.maximum(rgb[:, 2], 1e-3))), 0.08, "share")
	# the joint itself, high and low on each side: the dark sealant where it
	# leans to, against the paint half an inch clear of it either way
	scatter = np.random.default_rng(3).dirichlet([1, 1, 1], 60)
	near = np.abs(ahead) < 6
	points, where = np.einsum("pk,tkc->tpc", scatter, tris[near]).reshape(-1, 3), np.einsum("pk,tkc->tpc", scatter, uvs[near]).reshape(-1, 2)
	tone, off = sample(colour.mean(-1), where), finish.ahead(cap, points[:, 0], points[:, 1])
	half = cap["seam"]["width"] / 2
	for what, on in (("top", points[:, 1] > cap["waterline"] + 4), ("bottom", points[:, 1] < cap["waterline"] - 4)):
		dark, beside = tone[on & (np.abs(off) < half * 0.6)], tone[on & (np.abs(off) > half + 0.4) & (np.abs(off) < half + 2)]
		if not len(dark) or not len(beside):
			raise KeyError(f"no paint at the cap's joint near its {what}")
		yield result("paint.cap", f"radome's tip cap: its joint near the {what}, darker than half the paint beside it", 1, int(np.median(dark) < 0.6 * np.median(beside)), 0, "")


def detailed_paint(jet, image):
	# The photos' own panel lines, fasteners and scuffs (layout.paint.grain,
	# grain.png, and inner.png the fins' inner faces) in the paint: on each
	# side, and on each fin's inner face, over a grid of the skin a photo of
	# that side read, the paint's log brightness held against its own mean
	# within an inch and a half, against the sheet's held the same way,
	# their correlation; and the sheet's laid 2 in up, which must not match
	# (laid 2 in aft it matches itself by half, its longest lines running fore
	# and aft). Only marks count, reads where the sheet stands MARKED off its
	# middle, and as many of the rest
	if not FACTS["layout"]["paint"].get("grain"):
		return
	step, tile, spec = 0.125, 12.0, FACTS["layout"]["paint"]["grain"]
	# each face: its side, the way it looks along BL, and where it is seen from
	faces = [("right", 1, 1, 90.0, None, spec["box"]), ("left", -1, -1, -90.0, None, spec["box"])]
	if "inner" in spec:
		parts = spec["inner"]["parts"]
		faces += [("right fin's inner face", 1, -1, 0.0, parts, spec["inner"]["box"]),
			("left fin's inner face", -1, 1, 0.0, [n.replace("_right", "_left") for n in parts], spec["inner"]["box"])]
	for name, sign, looks, stand, parts, ((s0, s1), (w0, w1)) in faces:
		tris, uvs = jet.textured(names=parts)
		drawn_, asked, moved = [], [], []
		for f in np.arange(s0, s1, tile):
			for h in np.arange(w0, w1, tile):
				fs, wl = np.meshgrid(np.arange(f, f + tile, step), np.arange(h, h + tile, step))
				flat = np.c_[fs.ravel(), wl.ravel(), np.full(fs.size, stand)]
				near = (tris[..., 0].max(1) > f) & (tris[..., 0].min(1) < f + tile) & (tris[..., 1].max(1) > h) & (tris[..., 1].min(1) < h + tile) & (tris[..., 2].max(1) * sign > 0 if sign > 0 else tris[..., 2].min(1) < 0)
				if not near.any():
					continue
				# faces crossed by few of the tile's rays are cast at a slab at a time
				k, bary = np.full(len(flat), -1), np.zeros((len(flat), 2))
				own = np.flatnonzero(near)
				for rows in np.array_split(np.arange(len(flat)), 12):
					low, high = flat[rows, 1].min() - step, flat[rows, 1].max() + step
					some = own[(tris[own, :, 1].max(1) > low) & (tris[own, :, 1].min(1) < high)]
					if len(some):
						met, at = hits(tris[some], flat[rows], np.array([0.0, 0.0, -float(looks)]))
						k[rows], bary[rows] = np.where(met >= 0, some[met], -1), at
				on = k >= 0
				if on.sum() < 100:
					continue
				t, u = tris[k[on]], uvs[k[on]]
				at = t[:, 0] + (t[:, 1] - t[:, 0]) * bary[on, :1] + (t[:, 2] - t[:, 0]) * bary[on, 1:]
				normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
				normal *= np.where(normal[:, 2] * looks < 0, -1, 1)[:, None] / np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
				factor, sure = photographed(at, normal)
				shifted, still = photographed(at + [0, 2.0, 0], normal)
				value = sample(image, u[:, 0] * (1 - bary[on].sum(1))[:, None] + u[:, 1] * bary[on, :1] + u[:, 2] * bary[on, 1:])
				ok = (sure > 0.99) & (still > 0.99) & (value > 0)
				grid = [np.full(fs.size, np.nan) for _ in range(3)]
				where = np.flatnonzero(on)[ok]
				for g, v in zip(grid, (np.log(np.maximum(value[ok], 1e-3)), np.log(factor[ok]), np.log(shifted[ok]))):
					g[where] = v
				kept = [held_off(g.reshape(fs.shape), int(1.5 / step)) for g in grid]
				some = np.isfinite(kept[0]) & np.isfinite(kept[1]) & np.isfinite(kept[2])
				for out, v in zip((drawn_, asked, moved), kept):
					out.append(v[some])
		drawn_, asked, moved = (np.concatenate(v) if v else np.zeros(0) for v in (drawn_, asked, moved))
		marks = np.abs(asked) > MARKED
		if marks.sum() < 1000:
			raise ValueError(f"the photos' detail on the {name}: {marks.sum()} marks read, too few to judge")
		plain = np.flatnonzero(~marks)[::max(1, int((~marks).sum() / marks.sum()))]
		pick = np.r_[np.flatnonzero(marks), plain]
		yield result("layout.paint", f"the photos' detail in the paint, {name} ({marks.sum()} marks): its correlation with the sheet's", 1.0, float(np.corrcoef(drawn_[pick], asked[pick])[0, 1]), 0.3, "share")
		slope = float(np.polyfit(asked[pick], drawn_[pick], 1)[0])
		yield result("layout.paint", f"the photos' detail in the paint, {name}: its strength against the sheet's, the slope", 1.0, slope, 0.35, "share")
		yield result("layout.paint", f"the photos' detail in the paint, {name}: its correlation with the sheet's laid 2 in up", 0.0, float(np.corrcoef(drawn_[pick], moved[pick])[0, 1]), 0.3, "share")


MARKED = 0.1   # how far off the paint round it, log brightness, a mark of the photos' detail stands (detailed_paint())


def held_off(values, reach):
	# A grid's values less their mean within `reach` cells each way, NaN where not known
	known = np.isfinite(values)
	total = lambda v: np.pad(np.cumsum(np.cumsum(np.pad(v, reach), 0), 1), ((1, 0), (1, 0)))
	n, w = total(known.astype(float)), 2 * reach + 1
	window = lambda s: (s[w:, w:] - s[:-w, w:] - s[w:, :-w] + s[:-w, :-w])
	a = total(np.where(known, values, 0.0))
	# the pad's cells hold nothing, so an edge's mean is of the cells it has
	mean = window(np.pad(a, 0))[:values.shape[0], :values.shape[1]] / np.maximum(window(n)[:values.shape[0], :values.shape[1]], 1)
	return np.where(known, values - mean, np.nan)


def fasteners_drawn(jet, image):
	# Each row of fasteners (layout.fasteners) painted where it runs: its
	# heads laid at its pitch along it as the build lays them, each read at
	# its centre from outside, against the paint half way between it and the
	# next head along the row; the median of the heads over the median of
	# the midpoints the row's shade. A panel line under the row, the panels'
	# tones and the skin's shading read alike at both and cancel; a row off
	# its line reads the skin at both, 1. Its target is the shade the build
	# draws at those reads (phased()): a head 0.28 in across on a 0.35 in
	# texel darkens it by its share of the texel, not to the photos' 0.71,
	# and by how the row's heads fall across the texels. drawn(), the same at
	# random phases, says which rows a texel can show at all.
	# A row on the wingtip rails reads the stores' own atlas, which the
	# build draws their heads into
	p = FACTS["layout"].get("fasteners")
	if not p:
		return
	surfaces = []
	for materials, picture in ((("paint", "team"), image), (("stores",), atlas(jet.path, "stores"))):
		if picture is None:
			continue
		try:
			t, u = jet.textured(materials)
		except KeyError:
			continue
		surfaces.append((t, u, picture, outward(t), t.mean(1), t.min(1), t.max(1)))
	# Each head or midpoint is read only where nothing else is drawn at it
	# (CLEAR in round it), or the row reads that instead of its heads: a
	# line, seam or ring crossing the row more than 30 deg off it (a line
	# under the row reads alike at heads and midpoints and cancels; the
	# radome's ring across one on the nose did not), a line's free end, another row's head, a marking's
	# or stencil's box, or a read more than a fifth off the row's median (a
	# bay's white edge beside one)
	rows = p.get("rows", [])
	laid(jet, np.zeros((1, 3)), np.array([[0.0, 1.0, 0.0]]))
	lines, chains = TONES[jet.path]
	# each line's free ends: a row along a line that stops or jogs beside it
	# reads its heads on the line and its midpoints off it (one along the
	# fin root's line, laid in two pieces 0.7 in apart)
	ends = []
	for chain in np.unique(chains):
		corners = lines[chains == chain].reshape(-1, 3)
		keys, counts = np.unique(np.round(corners, 3), axis=0, return_counts=True)
		ends += list(keys[counts == 1])
	ends = np.array(ends).reshape(-1, 3)
	rings = FACTS["layout"]["panels"].get("rings", [])
	boxes = []
	for group in ("markings", "stencils"):
		for spec in FACTS["layout"].get(group, {}).values():
			if not isinstance(spec, dict):
				continue
			if spec.get("kind") == "traced":
				for place in spec["places"]:
					corners = traced_corners(place)
					boxes.append((place["face"], (corners.min(0) + corners.max(0)) / 2, corners.max(0) - corners.min(0)))
			elif group == "markings" and "places" in spec:
				ink = marking_ink(spec)
				size = (ink.shape[1] / MARKING, ink.shape[0] / MARKING)
				boxes += [(place["face"], place["at"], size) for place in spec["places"]]
			elif "at" in spec and "size" in spec:
				boxes += [(face, spec["at"], spec["size"]) for face in ("right", "left")]
	laid_heads = []

	def head_points(row):
		# a row's heads as build.py fastener_centres() lays them (each
		# segment split into steps no longer than the row's pitch evened over
		# its length, and its last corner), the midpoint between each head and
		# the next, and that pitch
		corners = np.array(row["points"], float)
		length = float(np.linalg.norm(np.diff(corners, axis=0), axis=1).sum())
		step = length / max(1, int(round(length / row["pitch"])))
		heads, middles = [], []
		for a, b in zip(corners, corners[1:]):
			m = max(1, math.ceil(np.linalg.norm(b - a) / step - 1e-6))   # as build.py on_parts()
			heads += [a + (b - a) * i / m for i in range(m)]
			middles += [a + (b - a) * (i + 0.5) / m for i in range(m)]
		heads.append(corners[-1])
		return np.array(heads), np.array(middles), step

	for row in rows:
		laid_heads.append(head_points(row)[0])
	owner = np.concatenate([np.full(len(h), k) for k, h in enumerate(laid_heads)])
	every_head = np.concatenate(laid_heads)

	def clear(q, direction, k):
		if (np.linalg.norm(every_head[owner != k] - q, axis=1) < CLEAR).any():
			return False
		if len(ends) and (np.linalg.norm(ends - q, axis=1) < CLEAR).any():
			return False
		if abs(direction[0]) > 0.5 and any(abs(q[0] - r) < CLEAR for r in rings):
			return False
		for face_, (a, b), (length, height) in boxes:
			across = q[1] if face_ in ("right", "left") else q[2]
			if face_ == "right" and q[2] <= 0 or face_ == "left" and q[2] >= 0 or face_ == "top" and q[1] < 105 or face_ == "bottom" and q[1] >= 105:
				continue
			if abs(q[0] - a) < length / 2 + CLEAR and abs(across - b) < height / 2 + CLEAR:
				return False
		pick = lines[((lines.min(1) <= q + CLEAR) & (lines.max(1) >= q - CLEAR)).all(1)]
		if len(pick):
			start, run = pick[:, 0], pick[:, 1] - pick[:, 0]
			span = np.linalg.norm(run, axis=1)
			unit = run / np.maximum(span, 1e-12)[:, None]
			t = np.clip(((q - start) * unit).sum(1), 0, span)
			near = np.linalg.norm(start + unit * t[:, None] - q, axis=1) < CLEAR
			if (near & (np.abs(unit @ direction) < math.cos(math.radians(30)))).any():
				return False
		return True

	darkening, crowded, coarse, dark, unread, faint, replaced = [], 0, 0, 0, 0, 0, 0
	for k, row in enumerate(rows):
		corners = np.array(row["points"], float)
		tris, uvs, picture, facing, centres, low, high = min(surfaces, key=lambda f: float(np.linalg.norm(f[4] - corners[0], axis=1).min()))
		heads, middles, step = head_points(row)
		direction = corners[-1] - corners[0]
		direction /= max(np.linalg.norm(direction), 1e-9)
		reads, texels, landed, covered = {}, [], {}, {}
		for kind, points in (("heads", heads), ("middles", middles)):
			values, normals, met = [], [], []
			for q in points:
				near = ((low <= q + 3) & (high >= q - 3)).all(1)
				value, normal, hit = np.nan, np.array([0.0, 1.0, 0.0]), None
				if near.any():
					j = face(q, tris, near)
					normal = facing[j]
					texels.append(texel_of(tris[j], uvs[j], picture.shape[0]))
					read, index, at = paint_at(tris, uvs, picture, (q + 2.0 * normal)[None], -normal, near)
					if index[0] >= 0:
						hit = (index[0], at[0])
					if clear(q, direction, k) and not stepped(q, normal, direction, tris, near):
						value = read[0]
				values.append(value if np.isfinite(value) and value > 0 else np.nan)
				normals.append(normal)
				met.append(hit)
			# over the panels' tones laid there (laid()): a row crossing panel
			# lines reads heads and midpoints in panels toned up to 2% apart
			# (row 101, 22 in across the LEX's top), a third of a head's dot
			reads[kind] = np.array(values) / laid(jet, np.array(points), np.array(normals))
			# a photo's own fasteners are laid in place of the row's where one
			# saw the skin (build.py grained())
			own = photographed(np.array(points), np.array(normals))[1] > 0.05
			reads[kind][own] = np.nan
			covered[kind] = own.mean()
			landed[kind] = met
		if not texels:
			raise ValueError(f"layout.fasteners row {k}: no head or midpoint on the painted skin")
		if min(covered.values()) > 0.5:
			replaced += 1
			continue
		texel = float(np.median(texels))
		typical = drawn(texel, step, p["diameter"] / 2, p["shade"])
		if 1 - typical < 0.03:
			coarse += 1   # a head on a texel this coarse darkens it less than the paint's own grain
			continue
		every = np.r_[reads["heads"], reads["middles"]]
		if not np.isfinite(every).any():
			unread += 1   # clear() refused every read: the row runs within CLEAR of another drawn row all along (28 beside 73; 57, 77 and 100 beside 55)
			continue
		middle = np.nanmedian(every)
		if middle * (1 - typical) * 255 < 3:
			dark += 1   # a dot under three of the atlas's levels: row 101 in the LEX slot's paint, 36 levels, its heads 2
			continue
		# what the build draws at each read: its texels round it, darkened by
		# the row's heads where the reads met the skin (phased())
		placed = np.array([hit[1] for hit in landed["heads"] if hit is not None]).reshape(-1, 3)
		shades = {kind: np.array([phased(tris[hit[0]], uvs[hit[0]], picture.shape[0], hit[1][None], placed, p["diameter"] / 2, p["shade"])[0] if hit is not None else np.nan for hit in met]) for kind, met in landed.items()}
		# each kind against its own median: at a 0.12 in texel a head reads
		# its whole 0.71, and against the two kinds' one median either the
		# heads or the midpoints were left out, 101 of 144 rows as crowded
		clean = {kind: np.isfinite(v) & np.isfinite(shades[kind]) & (np.abs(v / max(np.nanmedian(v), 1e-9) - 1) < 0.2) if np.isfinite(v).any() else np.zeros(len(v), bool) for kind, v in reads.items()}
		kept = {kind: reads[kind][mask] for kind, mask in clean.items()}
		if len(kept["heads"]) < 3 or len(kept["middles"]) < 3:
			crowded += 1
			continue
		measured = float(np.median(kept["heads"]) / np.median(kept["middles"]))
		expected = float(np.median(shades["heads"][clean["heads"]]) / np.median(shades["middles"][clean["middles"]]))
		# the reads' own scatter: each group's robust spread over its median,
		# the medians' ratio's standard error from both (a median's is 1.25
		# times the mean's); row 8 runs down the lower side where it turns
		# under, the paint falling 30% in 2 in, and its few clear heads can
		# show no 6% dot through that
		spread = lambda v: 1.4826 * np.median(np.abs(v / np.median(v) - 1))
		error = 1.25 * math.sqrt(spread(kept["heads"]) ** 2 / len(kept["heads"]) + spread(kept["middles"]) ** 2 / len(kept["middles"]))
		if 2 * error >= 1 - expected:
			faint += 1   # its reads scatter past its heads' whole darkening: an undrawn row, reading 1, would pass (rows 42, 75 and 111 read 0.98-0.99 against 0.93-0.94)
			continue
		darkening.append((1 - measured) / max(1 - expected, 1e-6))
		# lighter than phased() by half the darkening its texels allow,
		# or twice what its reads can tell if more, fails (a row undrawn reads
		# 1); darker passes down to the shade of a head covering its whole
		# texel (the build's own texel, read off its atlas, can be finer than
		# the one read off the UVs here)
		tolerance = max((1 - expected) / 2, 2 * error) if measured >= expected else max(expected - p["shade"], 2 * error, 0.01)
		yield result("layout.fasteners", f"row {k} ({len(heads)} heads from FS {corners[0][0]:.0f}, WL {corners[0][1]:.0f}, BL {corners[0][2]:.0f}, its texel {texel:.2f} in; {len(kept['heads'])} heads and {len(kept['middles'])} midpoints clear, read to {error:.3f}): its heads against the paint between them, the medians", expected, measured, tolerance, "share")
	# the rows judged, at least two thirds of them (78 of 112 on 2026-12-01): a
	# coarser atlas, or every row skipped, leaves the rows above too few to
	# hold the paint, and the median below nothing to read (infinite, failing)
	skipped = f"{crowded} too crowded to read, {coarse} on texels too coarse, {dark} on paint too dark, {unread} with every read too near another drawn line, {faint} scattering past their heads' darkening"
	left = len(rows) - replaced
	yield result("layout.fasteners", f"the rows judged, {len(darkening)} of the {left} no photo's own fasteners replace ({replaced} more), at least two thirds ({skipped})", 2 / 3, min(len(darkening) / max(left, 1), 2 / 3), 0.0, "share")
	yield result("layout.fasteners", f"the rows' heads' darkening against what their texels allow, the median over {len(darkening)} rows", 1.0, float(np.median(darkening)) if darkening else math.inf, 0.3, "share")


CLEAR = 0.6   # inches round a fastener's head or midpoint nothing else drawn may come (fasteners_drawn())
STEP = 0.25   # inches the painted skin seen from outside may jump between reads 0.15 in apart within CLEAR of a fastener's read (stepped())


def stepped(q, normal, along, tris, near, reach=CLEAR, step=STEP, spacing=0.15):
	# Whether the painted skin seen from outside steps within `reach` of a
	# point q on it: an edge of a part standing proud of the skin, along
	# which the bake draws the part's contact shadow, black where the part
	# covers the skin and falling off over a texel or two beside it. Row 12
	# runs along the canopy frame's lower edge, 0.6 in proud of the sill,
	# its two aft heads and midpoints on that falling shade and its two
	# forward ones on the frame's own edge, and read their heads 0.975 of
	# the paint where 0.945 is drawn. Cast in along the normal from 2 in out
	# every `spacing` across `reach` either side of q, along the row, across
	# it and on both diagonals: an edge jumps its height between two
	# neighbours, where a curve or a fillet spreads its change over the
	# whole span (rows 45 and 50, on a fillet whose nearest face leans 5 deg
	# off it, change 0.1-0.27 in end to end, 0.03-0.05 between
	# neighbours); a miss (glass, a hole, the skin's own edge) counts as an
	# edge
	along = np.asarray(along, float) - normal * float(np.dot(along, normal))
	along = along / max(np.linalg.norm(along), 1e-12)
	side = np.cross(normal, along)
	ways = [along, side, (along + side) / math.sqrt(2), (along - side) / math.sqrt(2)]
	offsets = np.linspace(-reach, reach, int(round(2 * reach / spacing)) + 1)
	origins = np.array([q + 2.0 * normal + s * way for way in ways for s in offsets])
	pick = np.flatnonzero(near)
	index, bary = hits(tris[pick], origins, -normal)
	t = tris[pick][np.maximum(index, 0)]
	at = t[:, 0] + (t[:, 1] - t[:, 0]) * bary[:, :1] + (t[:, 2] - t[:, 0]) * bary[:, 1:]
	depth = np.where(index >= 0, ((origins - at) * normal).sum(1), np.inf).reshape(len(ways), -1)
	if not np.isfinite(depth).all():
		return True
	return bool((np.abs(np.diff(depth, axis=1)) > step).any())


def texel_of(triangle, uv, size):
	# A texel's size on the jet as build.py texel_size() takes it, the
	# larger of its steps along the atlas's two axes: the face's corners
	# against their UVs (a texel 0.44 by 0.35 in under row 8 took 0.44, and
	# the heads the build drew there were a third fainter than the mean of
	# the two would have them)
	edges = np.stack([triangle[1] - triangle[0], triangle[2] - triangle[0]], 1)
	texels = np.stack([uv[1] - uv[0], uv[2] - uv[0]], 1) * size
	if abs(np.linalg.det(texels)) < 1e-12:
		return float(np.mean(np.linalg.norm(edges, axis=0) / np.maximum(np.linalg.norm(texels, axis=0), 1e-9)))
	return float(np.linalg.norm(edges @ np.linalg.inv(texels), axis=0).max())


def drawn(texel, pitch, radius, shade, count=256):
	# The shade a row of heads `pitch` apart reads at its heads against its
	# midpoints, drawn as build.py fasteners() draws them on texels of side
	# `texel` (each texel darkened by the share of it the nearest head's disc
	# covers) and read between texels: the median over heads laid at random
	# across the texels and at a random angle to them
	rng = np.random.default_rng(0)
	origin = rng.random((count, 2)) * texel
	angle = rng.random(count) * math.pi
	along = np.stack([np.cos(angle), np.sin(angle)], 1)
	row = origin[:, None] + np.arange(-3, 4)[None, :, None] * pitch * along[:, None]   # (count, 7 heads, 2)

	def read(points):
		# bilinear reads at points (count, 2) of the texels round them
		base = np.floor(points / texel - 0.5)
		fraction = points / texel - 0.5 - base
		value = np.zeros(len(points))
		for dx in (0, 1):
			for dy in (0, 1):
				centre = (base + [dx, dy] + 0.5) * texel
				gap = np.linalg.norm(centre[:, None] - row, axis=2).min(1)
				share = np.clip((radius - gap) / texel + 0.5, 0, 1) * min(1.0, (2 * radius / texel) ** 2)
				weight = (fraction[:, 0] if dx else 1 - fraction[:, 0]) * (fraction[:, 1] if dy else 1 - fraction[:, 1])
				value += weight * (1 - (1 - shade) * share)
		return value
	return float(np.median(read(row[:, 3])) / np.median(read(row[:, 3] + 0.5 * pitch * along)))


def phased(triangle, uv, size, points, heads, radius, shade):
	# The atlas's reads at points (N, 3) on one face (its corners (3, 3) and
	# their UVs (3, 2)) of a size-texel atlas, with heads (M, 3) drawn as
	# build.py fasteners() draws them: each texel darkened by the share of
	# it the nearest head's disc covers, by its centre's distance from the
	# head (the centre laid on the face's plane through its UVs), and read
	# between texels as sample() reads; the paint 1. A row's heads fall at
	# one phase across the texels when its pitch is near a whole number of
	# them: row 37's five, each within 0.2 px of a texel's corner, read 3.4%
	# darker where drawn()'s heads at random phases read 6.6%
	triangle, uv, points = np.asarray(triangle, float), np.asarray(uv, float) * size, np.asarray(points, float)
	edges = np.stack([triangle[1] - triangle[0], triangle[2] - triangle[0]], 1)
	steps = np.stack([uv[1] - uv[0], uv[2] - uv[0]], 1)
	inches = edges @ np.linalg.inv(steps)   # a step of one pixel along each atlas axis, on the jet
	texel = texel_of(triangle, uv / size, size)
	local = np.linalg.lstsq(edges, (points - triangle[0]).T, rcond=None)[0]
	pixel = uv[0] + (steps @ local).T - 0.5
	base = np.floor(pixel)
	fraction = pixel - base
	heads = np.asarray(heads, float).reshape(-1, 3)
	value = np.zeros(len(points))
	for dx in (0, 1):
		for dy in (0, 1):
			centre = triangle[0] + (inches @ (base + [dx + 0.5, dy + 0.5] - uv[0]).T).T
			gap = np.linalg.norm(centre[:, None] - heads[None], axis=2).min(1) if len(heads) else np.full(len(points), np.inf)
			share = np.clip((radius - gap) / texel + 0.5, 0, 1) * min(1.0, (2 * radius / texel) ** 2)
			weight = (fraction[:, 0] if dx else 1 - fraction[:, 0]) * (fraction[:, 1] if dy else 1 - fraction[:, 1])
			value += weight * (1 - (1 - shade) * share)
	return value


def grey(normals):
	# The brightness 0..1 of the grey each face takes by the way it looks
	# (layout.paint upper, lower and turn; build.py greys())
	paint = FACTS["layout"]["paint"]
	luma = lambda c: float(np.dot(c, [0.299, 0.587, 0.114])) / 255
	start, end = paint["turn"]
	f = np.clip((normals[:, 1] - start) / (end - start), 0, 1)
	f = f * f * (3 - 2 * f)
	return luma(paint["upper"]) * (1 - f) + luma(paint["lower"]) * f


def weathered(jet, image):
	# The light weathering every skin is laid over (layout.weathering,
	# build.py weathering(), finish.weathering()), read off the atlas. Its
	# tones first: over the forward fuselage's sides (FS 120-340, the skin
	# facing within 30 deg of across), a place every 3 in, each the mean over
	# 2 in, the log of the paint over the grey its face takes (layout.paint
	# turn) and the photos' marks (shown()), against the mirrored place's. The
	# shade and the build's geometry are alike either side and cancel, the
	# panels' tones do not: each side's panels draw their own. The differences
	# are fitted to those the tones lay there. (The paint's step at the panel
	# lines, read before, fell on five lines, where the photos' marks now step
	# three to six times what the tones do: it read 0.55 +- 0.27 on a build
	# this reads 0.95 +- 0.03)
	finish = finishing()
	wear = FACTS["layout"].get("weathering")
	if not wear:
		return
	tris, uvs = jet.textured()
	facing = outward(tris)
	# a place is left out where its reads touch something else the paint
	# draws on one side and not, or not quite, on the other: a side marking's
	# box and an inch round it (the insignia over the lines at FS 234-286 left
	# steps of 0.13-0.41 its mirror image did not cancel), and within 0.75 in
	# a fastener's head or any other line or seam (right-only access panels
	# and rows stepped one side by 2%)
	boxes = []
	for spec in FACTS["layout"].get("markings", {}).values():
		if isinstance(spec, dict) and spec.get("kind") == "traced":
			for place in spec["places"]:
				corners = traced_corners(place)
				boxes.append(((corners.min(0) + corners.max(0)) / 2, *((corners.max(0) - corners.min(0)) / 2 + 1)))
		elif isinstance(spec, dict) and "places" in spec:
			ink = marking_ink(spec)
			boxes += [(place["at"], ink.shape[1] / MARKING / 2 + 1, ink.shape[0] / MARKING / 2 + 1) for place in spec["places"] if place["face"] in ("right", "left")]
	heads = []
	for row in FACTS["layout"].get("fasteners", {}).get("rows", []):
		corners = np.array(row["points"], float)
		length = float(np.linalg.norm(np.diff(corners, axis=0), axis=1).sum())
		pitch = length / max(1, int(round(length / row["pitch"])))   # as build.py fastener_centres()
		for a, b in zip(corners, corners[1:]):
			m = max(1, math.ceil(np.linalg.norm(b - a) / pitch - 1e-6))
			heads += [a + (b - a) * i / m for i in range(m)]
		heads.append(corners[-1])
	heads = np.array(heads).reshape(-1, 3)
	laid(jet, np.zeros((1, 3)), np.array([[0.0, 1.0, 0.0]]))
	others = TONES[jet.path][0]

	def busy(grid):
		# boxes: each marking's place and half its length and height, an inch more
		if any(((np.abs(grid[:, 0] - a) < length) & (np.abs(grid[:, 1] - b) < height)).any() for (a, b), length, height in boxes):
			return True
		lowest, highest = grid.min(0) - 1, grid.max(0) + 1
		near = heads[((heads >= lowest) & (heads <= highest)).all(1)]
		if len(near) and (np.linalg.norm(grid[:, None] - near[None], axis=-1) < 0.75).any():
			return True
		pick = others[((others.min(1) <= highest) & (others.max(1) >= lowest)).all(1)]
		if not len(pick):
			return False
		a, d = pick[:, 0], pick[:, 1] - pick[:, 0]
		t = np.clip(((grid[:, None] - a[None]) * d[None]).sum(-1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
		return bool((np.linalg.norm(a[None] + t[..., None] * d[None] - grid[:, None], axis=-1) < 0.75).any())

	stations, waterlines = (v.ravel() for v in np.meshgrid(np.arange(121.0, 340.0, 3.0), np.arange(88.0, 122.0, 3.0)))
	patch = np.stack(np.meshgrid(np.linspace(-1, 1, 5), np.linspace(-1, 1, 5)), -1).reshape(-1, 2)
	reads = (np.c_[stations, waterlines][:, None] + patch).reshape(-1, 2)
	near = (tris.max(1)[:, 0] > 119) & (tris.min(1)[:, 0] < 341)
	sides = []
	for side in (1, -1):
		values, index, at = paint_at(tris, uvs, image, np.c_[reads, np.full(len(reads), side * 200.0)], np.array([0.0, 0.0, -side]), near)
		faces = facing[index]
		ok = (index >= 0) & (np.abs(faces[:, 2]) > math.cos(math.radians(30))) & (values > 0)
		read, tone = np.full((2, len(reads)), np.nan)
		if ok.any():
			marks = shown(at[ok], faces[ok])
			read[ok], tone[ok] = np.log(values[ok] / grey(faces[ok]) / marks), np.log(laid(jet, at[ok], faces[ok]) / marks)
		whole = ok.reshape(len(stations), -1).all(1)
		whole[whole] = [not busy(g) for g in at.reshape(len(stations), -1, 3)[whole]]
		sides.append((read.reshape(len(stations), -1).mean(1), tone.reshape(len(stations), -1).mean(1), whole))
	(right, right_tone, one), (left, left_tone, other) = sides
	both = one & other
	if both.sum() < 100:
		raise ValueError(f"only {both.sum()} mirrored places on the forward fuselage's sides to read the tones at")
	slope = float(np.polyfit((right_tone - left_tone)[both], (right - left)[both], 1)[0])
	yield result("layout.weathering", f"the panels' tones: the paint at {both.sum()} places on the forward fuselage's sides against the mirrored ones, fitted to the tones finish.tones() lays there, the slope", 1.0, slope, 0.15, "share")
	# then the grime and the exhaust's staining: the log of the paint's
	# ratio between mirrored points (the same skin, shade, grey and lines
	# either side, the noise not), from one half-inch step to the next along
	# cuts across the buttlines under and over the aft fuselage (FS 600-690),
	# against the same of the weathering the facts give there (the tones
	# aside: a panel's step between half-inch neighbours is rare, and the
	# steps more than four spreads off the median, a one-sided line's or
	# fastener's, are left out), the slope of the one on the other
	def mirrored(tris_, uvs_, stations, buttlines, what, stains=False):
		# the paint's step between mirrored points from one half-inch step to
		# the next along cuts across the buttlines, from below and above, and
		# the same of the grime and staining laid by station alone
		# (finish.weathering(), stained everywhere) under the photos' wear (shown()), or with
		# `stains` the paint's without that wear and the staining alone; the
		# slope of the one on the other
		facing_, low_, high_ = outward(tris_), tris_.min(1), tris_.max(1)
		measured, expected = [], []
		for station in stations:
			band = (high_[:, 0] >= station - 1) & (low_[:, 0] <= station + 1)
			for height in (-200.0, 400.0):
				direction = np.array([0.0, 1.0 if height < 0 else -1.0, 0.0])
				sides = []
				for sign in (1.0, -1.0):
					origins = np.c_[np.full(len(buttlines), station), np.full(len(buttlines), height), sign * buttlines]
					values, index, at = paint_at(tris_, uvs_, image, origins, direction, band)
					up = np.where(index >= 0, facing_[np.maximum(index, 0), 1], np.nan)
					inches = np.c_[FRAME.origin[0] - at[:, 0], -at[:, 2], at[:, 1] - FRAME.origin[1]]   # the build's inches: x forward, y port, z up
					ok = np.isfinite(values) & (values > 0)
					factor = np.full(len(values), np.nan)
					if ok.any():
						factor[ok] = finish.weathering(inches[ok], at[ok, 0], up[ok], np.ones(int(ok.sum())), dict(wear, mottle=0.0) if stains else wear)   # the tones aside
						(values if stains else factor)[ok] *= 1 / shown(at[ok], facing_[index[ok]]) if stains else shown(at[ok], facing_[index[ok]])
					sides.append((values, at, factor))
				(right, a, wr), (left, b, wl) = sides
				# the two hits each other's mirror
				twin = np.isfinite(right) & np.isfinite(left) & (np.linalg.norm(a - b * [1, 1, -1], axis=1) < 0.05)
				d, e = np.log(right) - np.log(left), np.log(wr) - np.log(wl)
				pair = twin[1:] & twin[:-1]
				measured += list(np.diff(d)[pair])
				expected += list(np.diff(e)[pair])
		measured, expected = np.array(measured), np.array(expected)
		if len(measured) < 200:
			raise ValueError(f"only {len(measured)} mirrored steps on {what}")
		keep = np.abs(measured - np.median(measured)) < 4 * 1.4826 * np.median(np.abs(measured - np.median(measured)))
		return float((measured[keep] * expected[keep]).sum() / max((expected[keep] ** 2).sum(), 1e-12)), int(keep.sum())

	slope, count = mirrored(tris, uvs, np.arange(600.0, 690.1, 3.0), np.arange(3.0, 40.01, 0.5), "the aft fuselage")
	yield result("layout.weathering", f"the aft fuselage's grime and exhaust staining: the paint's step between mirrored points against the facts' weathering's, over {count} half-inch steps, the slope", 1.0, slope, 0.3, "share")
	# the flying surfaces clean of both (layout.weathering clean): the
	# stabilators' paint, below and above, against the grime and staining
	# that laid by station alone would put there (it streaked their
	# undersides, where dvids7487365 shows them even), the slope 0
	stabilators = [n for n in ("stabilator_left", "stabilator_right") if jet.has(n)]
	if len(stabilators) < 2:
		raise KeyError("not built: both stabilators")
	tris_, uvs_ = jet.textured(names=stabilators)
	slope, count = mirrored(tris_, uvs_, np.arange(652.0, 726.1, 3.0), np.arange(48.0, 120.01, 0.5), "the stabilators", stains=True)
	yield result("layout.weathering", f"the stabilators' paint clean of the grime and staining laid by station alone: its step between mirrored points against theirs, over {count} half-inch steps, the slope", 0.0, slope, 0.3, "share")


def marking_ink(spec, aft=False):
	# A marking's ink (H, W) 0..1 at MARKING pixels per inch, drawn from
	# MIL-STD-2161C's figures (finish.py), the box its kind fills; `aft`: its
	# left as read is aft, which way its letters lean
	finish = finishing()
	kind = spec["kind"]
	if kind == "insignia":
		return finish.insignia(spec["size"], MARKING)
	if kind == "letters":
		return finish.block_text(spec["text"], spec["size"], MARKING)
	if kind == "hook":
		return finish.hook_tee(MARKING, spec["bar"], spec["stem"], spec.get("arrow", False))
	if kind == "placard":
		return finish.placard(spec["lines"], spec["box"], MARKING)
	if kind == "word":
		return finish.word(spec["text"], spec["size"], MARKING, spec.get("lean", 0.0) * (1 if aft else -1))
	if kind == "number":
		return finish.number(spec["text"], spec["size"], MARKING)
	if kind == "star":
		return finish.star(spec["size"], MARKING, spec.get("line"))
	if kind == "walkway":
		return finish.walkway(spec["box"], spec["line"], spec["spacing"], MARKING, spec.get("falling", True))
	raise KeyError(f"layout.markings: no marking of kind {kind}")


def traced_corners(place):
	# Every corner of a marking traced on the skin, [FS, WL] (or BL) as its
	# place gives them: its outlines', and its words' feet and the tops of
	# their letters
	corners = [np.array(ring, float) for shape in place["outlines"] for ring in shape]
	for word in place.get("words", []):
		ends = np.array([word["from"], word["to"]], float)
		run = ends[1] - ends[0]
		rise = np.array([-run[1], run[0]]) / np.linalg.norm(run) * word["height"]
		# read from outside: forward is to the right on the right side alone
		corners += [ends, ends + (-rise if place["face"] == "right" else rise)]
	return np.concatenate(corners)


def traced_ink(place, centre, across, up):
	# The ink of a marking traced on the skin (layout.markings kind traced), its
	# words in it, on the plane at its middle, as marking_ink() gives the drawn
	# ones: every corner [FS, WL] the point of the plane there, the box as wide
	# either side of the middle; [FS, BL] on the top and bottom
	plan = [0, 2] if place["face"] in ("top", "bottom") else [0, 1]
	A = np.stack([np.asarray(across)[plan], np.asarray(up)[plan]], -1)
	return finishing().traced(place["outlines"], place.get("words", []), lambda p: np.linalg.solve(A, (p - np.asarray(centre)[plan]).T).T, MARKING)


def materials_textured(path):
	# Each material the GLB's meshes wear, and whether its base colour comes
	# from a texture: [(name, bool)]
	data = Path(path).read_bytes()
	length = int.from_bytes(data[12:16], "little")
	gltf = json.loads(data[20:20 + length])
	used = sorted({p["material"] for m in gltf.get("meshes", []) for p in m["primitives"] if "material" in p})
	return [(gltf["materials"][i].get("name"), "baseColorTexture" in gltf["materials"][i].get("pbrMetallicRoughness", {})) for i in used]


def tall(points, cant):
	# How high a pod stands on a fin leaning out by `cant`, inches: between its
	# lowest and highest corners each taken back square to the fin's plane onto
	# it, since what stands proud of a leaning fin's faces reaches higher and
	# lower than the pod's own top and bottom
	middle = (points.min(0) + points.max(0)) / 2
	up, out = points[:, 1] - middle[1], np.sign(middle[2]) * (points[:, 2] - middle[2])
	along = up + (out - up * math.tan(cant)) * math.cos(cant) * math.sin(cant)
	return float(along.max() - along.min())


def outermost(section, height):
	# How far outboard a section at one station (point pairs, [FS, WL, BL])
	# reaches at a height; -inf where it does not come there
	a, b = section[0::2], section[1::2]
	on = (a[:, 1] - height) * (b[:, 1] - height) < 0
	return float((a[on, 2] + (b[on, 2] - a[on, 2]) * ((height - a[on, 1]) / (b[on, 1] - a[on, 1]))).max()) if on.any() else -math.inf


def footed(plate, fin, buttline, step):
	# Where the foot of the plate behind the fin's root fairing belongs at one
	# station and where it is, from its section and the fin's and its root's
	# (point pairs): on the photos' line at buttline or, where the fin's face
	# stands further out at the skin, half an inch over the plate's end, step
	# off that; and the outermost of what shows at its end
	both = np.concatenate([plate, fin])
	end = both[:, 1].min()
	return max(buttline, outermost(fin, end + 0.5) + step), float(both[both[:, 1] < end + 0.25][:, 2].max())


def footings(points, places, high, floor):
	# How far the lowest of a part's points at each place [station, buttline]
	# stands over the floor's triangles straight under a waterline over both
	# (source coordinates), NaN where either has nothing there
	places = np.array(places, float)
	over = np.insert(places, 1, high, axis=1)
	index, (u, v) = (lambda met: (met[0], met[1].T))(hits(floor, over, np.array([0.0, -1.0, 0.0])))
	level = np.where(index < 0, np.nan, ((1 - u - v)[:, None] * floor[index, 0] + u[:, None] * floor[index, 1] + v[:, None] * floor[index, 2])[:, 1])
	low = np.array([min((p[1] for p in points if math.hypot(p[0] - s, p[2] - b) < 0.01), default=math.nan) for s, b in places])
	return low - level


def stood(fin, cant, side):
	# How a fin leaning out by `cant` on `side` (1 right, -1 left) carries what
	# stands on it at one station: from its section there ((N, 2, 3) segments),
	# a function giving points ((..., 3), the frame's) as [the waterline of the
	# fin's middle plane abreast of them, inches off its outboard face, inches
	# off its inboard one], its faces taken level with `level`
	up, out = np.array([math.cos(cant), side * math.sin(cant)]), np.array([-math.sin(cant), side * math.cos(cant)])
	flat = lambda p: np.stack([p[..., 1:] @ up, p[..., 1:] @ out], -1)

	def read(points, level):
		a, b = flat(fin)[:, 0], flat(fin)[:, 1]
		middle = (fin[..., 1:] @ out).mean()
		height = (level + middle * math.sin(cant)) / math.cos(cant)
		met = (a[:, 0] - height) * (b[:, 0] - height) < 0
		if met.sum() < 2:
			return np.full((*points.shape[:-1], 3), np.nan)
		faces = a[met, 1] + (b[met, 1] - a[met, 1]) * (height - a[met, 0]) / (b[met, 0] - a[met, 0])
		q = flat(points)
		middle = (faces.max() + faces.min()) / 2
		return np.stack([q[..., 0] * math.cos(cant) - middle * math.sin(cant), q[..., 1] - faces.max(), faces.min() - q[..., 1]], -1)
	return read


def bodies(points):
	# A part's triangles (their corners in threes) parted where they share no
	# corner: each body's corners
	corners = np.unique(np.round(points, 3), axis=0, return_inverse=True)[1].reshape(-1, 3)
	parent = list(range(corners.max() + 1 if len(corners) else 0))

	def root(i):
		while parent[i] != i:
			parent[i] = parent[parent[i]]
			i = parent[i]
		return i

	for a, b, c in corners:
		parent[root(a)] = root(b)
		parent[root(b)] = root(c)
	owner = np.array([root(t[0]) for t in corners])
	return [points.reshape(-1, 3, 3)[owner == k].reshape(-1, 3) for k in np.unique(owner)]


def astray(built, places, reach=0.0):
	# How far the worst of some places (N, 3) is from the nearest corner built,
	# or, for the middles of rounds whose rims alone are built, `reach` off
	# them, from the middle and the reach of the corners about each (its
	# nearest corner alone passed a round standing its own width to one side)
	built = np.asarray(built, float)
	if not len(built):
		raise KeyError("nothing built there")

	def off(p):
		away = np.linalg.norm(built - p, axis=1)
		rim = built[away < 1.3 * reach]
		if not len(rim):
			return float(away.min())
		return max(float(np.linalg.norm(rim.mean(0) - p)), abs(float(away.min()) - reach))
	return max(off(p) for p in np.asarray(places, float))


def covered(place, tris):
	# Whether metal stands in every direction from a place (source inches;
	# triangles (N, 3, 3) alike), so that no view reaches it: there the build
	# takes a part's faces away (hidden.py)
	k = np.arange(120) + 0.5
	up, turn = 1 - 2 * k / len(k), k * math.pi * (3 - math.sqrt(5))
	ways = np.stack([np.sqrt(1 - up * up) * np.cos(turn), up, np.sqrt(1 - up * up) * np.sin(turn)], 1)
	a, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	s = np.asarray(place, float) - a
	q = np.cross(s, e1)
	for way in ways:
		p = np.cross(way, e2)
		det = (e1 * p).sum(1)
		ok = np.abs(det) > 1e-12
		inv = 1 / np.where(ok, det, 1)
		u, v, t = (s * p).sum(1) * inv, (q @ way) * inv, (e2 * q).sum(1) * inv
		if not (ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-3)).any():
			return False
	return True


def carried(model, carriers):
	# The parts fixed to one of these: the nodes straight under them
	held = {model.index[n] for n in carriers if n in model.index}
	return {n["name"] for n in model.nodes if n["parent"] in held}


def judged(built, places, around, slack=0.1):
	# The places a check may judge on the shipped jet, whose hidden faces are
	# gone: all but those more than `slack` off their metal that the metal of
	# the parts moving with it (`around`) covers
	return [p for p in np.asarray(places, float) if astray(built, [p]) <= slack or not covered(p, around)]


def mislaid(built, places, around, slack=0.1):
	# astray() of the places a check may judge (judged()), half of them at least
	kept = judged(built, places, around, slack)
	if len(kept) < 0.5 * len(places):
		raise KeyError(f"{len(places) - len(kept)} of {len(places)} places lie covered")
	return astray(built, kept)


def dialled(built, places, count):
	# astray() of a wheel's places, (across, across, along its axis) with the
	# first spoke along the first, at the turn that lays them best: a wheel's
	# first spoke may point anywhere, `count` of them alike
	best = math.inf
	for turn in np.radians(np.arange(0, 360 / count, 0.5)):
		c, n = math.cos(turn), math.sin(turn)
		best = min(best, max(astray(built, np.asarray(p, float) @ np.array([[c, n, 0], [-n, c, 0], [0, 0, 1]]), r) for p, r in places))
	return best


def dished(face, radius):
	# How far a wheel's web stands above its foot at the hub's boss at a radius
	# (layout.gear tyres face dish): nothing on a flat one
	rises = [(face["cap"][0][0] / 2, 0.0)] + face.get("dish", [])
	return float(np.interp(radius, *zip(*rises)))


def wheel_face(face, half, bead):
	# The places a wheel's face puts on it (layout.gear tyres face), [(places,
	# reach)] for dialled(): the rim's flange and its wall's rings, the web's
	# edge at the wall, the holes' four ends, the nuts' outer corners and their
	# studs' ends, the valves' and the plate's lobes, and the caps' rims apart,
	# (radius, along the axis); half: half the tyre's width
	plane, web = half * 0.7, half * 0.7 - face["recess"]
	lift = lambda radius: dished(face, radius)

	def on(radius, degrees, along):
		return (radius * math.cos(math.radians(degrees)), radius * math.sin(math.radians(degrees)), along)
	count = face["holes"]["count"]
	places = [([on(radius, 360 * k / count, along) for radius, along in [(bead - face["flange"], plane + 0.3), (face["wall"], web + lift(face["wall"]))] + [(r, plane + z) for r, z in face.get("rim", [])] for k in range(count)], 0.0)]
	wide, tall = (v / 2 for v in face["holes"]["size"])
	ends = []
	for k in range(count):
		middle = 360 * (k + 0.5) / count
		out, along = np.array(on(1.0, middle, 0.0)), np.array(on(1.0, middle + 90, 0.0))
		ends += [out * (face["holes"]["radius"] + a) + along * b + [0, 0, web + lift(math.hypot(face["holes"]["radius"] + a, b))] for a, b in ((tall, 0), (-tall, 0), (0, wide), (0, -wide))]
	places.append((ends, 0.0))
	bolts = face["bolts"]
	if bolts["count"]:
		places.append(([on(bolts["radius"] + a, 360 * (k + 0.5) / bolts["count"], web + z) for k in range(bolts["count"]) for a, z in ((bolts["diameter"] / 2, 0.35), (bolts["stud"][0] / 2, bolts["stud"][1]))], 0.0))
	valves = face.get("valves", {"count": 0})
	if valves["count"]:
		places.append(([on(valves["radius"] + valves["diameter"] / 2, 360 * k / valves["count"], web + lift(valves["radius"]) + valves["height"]) for k in range(valves["count"])], 0.0))
	if "plate" in face:
		plate = face["plate"]
		places.append(([on(plate["radius"] - plate["lobe"] * k, 120 * i + 60 * k, web + plate["thickness"]) for i in range(3) for k in (0, 1)], 0.0))
	return places, [(cap[0] / 2, web + cap[1]) for cap in face["cap"]]


def islands(px):
	# Each triangle's UV island (px (N, 3, 2), the atlas's pixels): triangles
	# joined across corners they share at one UV; an id per triangle
	key = np.round(px.reshape(-1, 2) * 64).astype(np.int64)
	ids = {}
	corner = np.array([ids.setdefault((a, b), len(ids)) for a, b in key]).reshape(-1, 3)
	parent = list(range(len(ids)))

	def find(i):
		while parent[i] != i:
			parent[i] = parent[parent[i]]
			i = parent[i]
		return i
	for a, b, c in corner:
		root = find(a)
		parent[find(b)] = root
		parent[find(c)] = root
	return np.array([find(a) for a in corner[:, 0]])


def holds(t):
	# Whether a UV triangle (3, 2), in the atlas's pixels, holds a texel centre
	(x0, y0), (x1, y1) = np.floor(t.min(0)).astype(int), np.ceil(t.max(0)).astype(int)
	gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
	a, b, c = t
	d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
	if abs(d) < 1e-12:
		return False
	l1 = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / d
	l2 = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / d
	return bool(((l1 >= 0) & (l2 >= 0) & (1 - l1 - l2 >= 0)).any())


def sample(image, uv):
	# The atlas's brightness at UVs (N, 2), read between texels (glTF's v runs down the image)
	h, w = image.shape
	x, y = np.clip(uv[:, 0] * w - 0.5, 0, w - 1), np.clip(uv[:, 1] * h - 0.5, 0, h - 1)
	x0, y0 = np.minimum(x.astype(int), w - 2), np.minimum(y.astype(int), h - 2)
	fx, fy = x - x0, y - y0
	return (image[y0, x0] * (1 - fx) * (1 - fy) + image[y0, x0 + 1] * fx * (1 - fy) + image[y0 + 1, x0] * (1 - fx) * fy + image[y0 + 1, x0 + 1] * fx * fy)


def coverage(uvs, size):
	# How many triangles (N, 3, 2 in UV) hold each texel's centre strictly
	# inside, over a size x size atlas: islands laid over each other count 2
	count = np.zeros((size, size), np.int32)
	p = uvs * size
	lo = np.floor(p.min(1) - 0.5).astype(int)
	span = np.ceil(p.max(1) - 0.5).astype(int) - lo + 1
	cross = lambda a, b: a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
	whole = cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
	for s in np.unique(span.max(1)):
		pick = np.where((span.max(1) == s) & (np.abs(whole) > 1e-12))[0]
		for chunk in np.array_split(pick, max(1, len(pick) * s * s // 2000000 + 1)):
			grid = np.stack(np.meshgrid(np.arange(s), np.arange(s), indexing="ij"), -1).reshape(-1, 2)
			q = lo[chunk, None, :] + grid[None] + 0.5
			a, b, c = (p[chunk, k, None, :] for k in range(3))
			w0, w1 = cross(b - q, c - q) / whole[chunk, None], cross(c - q, a - q) / whole[chunk, None]
			inside = (w0 > 1e-6) & (w1 > 1e-6) & (1 - w0 - w1 > 1e-6)
			x, y = q[..., 0].astype(int), q[..., 1].astype(int)
			inside &= (x >= 0) & (x < size) & (y >= 0) & (y < size)
			np.add.at(count, (y[inside], x[inside]), 1)
	return count


def slope_at(buttlines, rises, bl):
	# The bent wing's slope at a buttline (rises by sorted buttlines, in), over
	# 4 in about it kept on the wing: past the tip the rise holds, and a span
	# reaching there would read half the slope
	low, high = max(bl - 2, buttlines[0]), min(bl + 2, buttlines[-1])
	return (np.interp(high, buttlines, rises) - np.interp(low, buttlines, rises)) / (high - low)


def mirrored(left, right):
	# How far a left part's bounds (points, source coordinates) miss its right
	# twin's, reflected across the centreline
	right = right * np.array([1.0, 1.0, -1.0])
	return float(max(np.abs(left.min(0) - right.min(0)).max(), np.abs(left.max(0) - right.max(0)).max()))


# Clearance (layout.motion): through each mechanism's stroke (SWEPT) no part
# it moves passes through another part it neither carries nor rides: not the
# skin round an opening, not a door, not another leg's member, by more than
# the seam a real part keeps (SEAM: each moving part is pulled in by it
# first; a door cut to its opening's own outline grazes the opening's walls
# as it starts to turn). Where two parts meet by design (JOINED) their
# crossings at the sweep's first pose (gear down, the speedbrake open, the
# hook stowed) are the joint, and only a crossing further than 2 in from it,
# in the first part's own frame (or SEATED's), is a clash; a door's crossings of the skin, its well or another
# door within HINGE of its hinge line are its turn in the skin, and closed
# (where it stands as it rests: gear 0, or the probe still waiting) its
# seat, which the wells check judges
# The mechanisms swept, each by its drive from 0 to 1 over its steps: the
# gear by the one value through the retraction's timeline, every part on one
# of its mechanisms' drives moving with it
SWEPT = {"gear": 41, "probe": 21, "canopy": 21, "fold": 21, "speedbrake": 21, "hook": 21, "swing": 21}
# a drive's values through its sweep, first to last (the first pose is where
# JOINED seats are taken), where they are not 1 to 0: the hook from stowed,
# where its hold-down rod's seats in the keel and the skin are, and its
# sideways swing from stop to stop (the points file's travel each way), held
# down, the only way the wire swings it (engine.ts hook_swing())
STROKES = {"hook": lambda jet, steps: np.linspace(0, 1, steps),
	"swing": lambda jet, steps: math.radians(jet.document["motion"]["swing"]) * np.linspace(-1, 1, steps)}
# and the other drives each sweep holds, by variant, each its label: the
# swing with the hook down; the fold with the flaps at rest and at full droop
# (they work with the wings folded), the ailerons at neutral, faired before
# the wings unlock and locked there while they are folded (NATOPS 2.11: faired
# inboard, they strike the flaps)
HELD = {"swing": [("", {"hook": 1.0})],
	"fold": [("", {}), (" with the flaps at full droop", {f"trailing.{side}": math.radians(FACTS["surfaces"]["limits"]["tef"]["down"]) for side in ("left", "right")})]}


def clearance(jet, drive="gear", steps=41, held=None):
	# held: one of HELD's (label, drives) variants, the drive's first by default
	model, nodes, inch = jet.model, jet.model.nodes, FRAME.unit
	label, held = held if held is not None else HELD.get(drive, [("", {})])[0]
	# a drive held that no joint answers to would leave its parts at rest and
	# sweep the plain stroke again (pose() ignores a name it does not know)
	known = {j.get("drive") for j in jet.joints.values()}
	for name in held:
		if name not in known:
			raise KeyError(f"no joint drives {name}, which the {drive}'s sweep{label} holds")

	def lineage(i):
		out = []
		while i is not None:
			out.append(i)
			i = nodes[i]["parent"]
		return out

	def rides(name):
		own = jet.joints.get(name, {}).get("drive") or ""
		return own.startswith("gear.") if drive == "gear" else own == drive

	lines = [lineage(i) for i in range(len(nodes))]
	driven = [frozenset(k for k in lines[i] if rides(nodes[k]["name"])) for i in range(len(nodes))]
	moving = [i for i, n in enumerate(nodes) if n["mesh"] is not None and driven[i]]
	if not moving:
		raise KeyError(f"no part the {drive} moves")
	meshed = [i for i, n in enumerate(nodes) if n["mesh"] is not None]
	pairs = [(i, k) for i in moving for k in meshed if k != i and i not in lines[k] and k not in lines[i] and not (k in moving and k < i)]
	if drive != "gear":
		# the gear judges its parts riding one joint as well, their seats by
		# JOINED; another mechanism's parts riding its joints together (a rail
		# on the folding panel, the fairing hung half an inch into it) keep
		# their places against each other through its stroke, which the
		# static checks judge
		pairs = [(i, k) for i, k in pairs if driven[i] != driven[k]]
	joined = {frozenset(p) for p in JOINED}
	# the doors: the gear's on joints of their own; another mechanism's, each
	# part cut from the skin to close its opening (FLUSH), which may ride the
	# part it opens for with no hinge of its own (the probe's door)
	flush = {n for n, _ in FLUSH}
	doors = {i for i in moving if (("door" in nodes[i]["name"] and nodes[i]["name"] in jet.joints) if drive == "gear" else nodes[i]["name"] in flush)}
	hinges = {i: (model.rest[i][:3, 3], np.asarray(jet.joints[nodes[i]["name"]]["axis"], float) / np.linalg.norm(jet.joints[nodes[i]["name"]]["axis"])) for i in doors if nodes[i]["name"] in jet.joints}
	seats, found = {}, {}
	# each overlap's shock: its pin (the node's hinge) and its line toward
	# the eye in its own frame, from the can's far end at rest
	shock_axes, foot_axes, lower, tops = {}, {}, 0.0, {}
	if drive == "gear":
		rest_worlds = model.worlds(verify.pose(jet.joints, {}))
		rest_parts = model.parts(verify.pose(jet.joints, {}))
		for name in set(OVERLAPS.values()):
			i = model.index[name]
			can = rest_parts[name.replace("_shock", "_shock_can")].reshape(-1, 3)
			local = (can - rest_worlds[i][:3, 3]) @ rest_worlds[i][:3, :3]
			far = local[np.argmax(np.linalg.norm(local, axis=1))]
			shock_axes[name] = far / np.linalg.norm(far)
		# each foot's bolt, down from the spool's hinge, and where its lower lug begins
		foot_axes = {n: np.asarray(jet.joints[n]["axis"], float) / np.linalg.norm(jet.joints[n]["axis"]) for n in set(FOOTED.values())}
		lower = FACTS["layout"]["motion"]["braces"]["value"]["side"]["foot"]["lugs"][1][0]
		tops = {side: roofs(FRAME.source(jet.tris([f"well_main_{side}"]).reshape(-1, 3))) for side in ("left", "right") if f"well_main_{side}" in jet.parts()}
	values = STROKES[drive](jet, steps) if drive in STROKES else np.linspace(1, 0, steps)

	def seated_(pair, i, worlds, hits):
		# a joint's crossings in the frame they stay put in
		w = worlds[model.index[SEATED[pair]]] if pair in SEATED else worlds[i]
		return (hits - w[:3, 3]) @ w[:3, :3]
	for i, k in pairs:
		a, b = nodes[i]["name"], nodes[k]["name"]
		pair = frozenset((a, b))
		if pair in MADE:
			posed = verify.pose(jet.joints, {**held, drive: MADE[pair]})
			parts = model.parts(posed)
			hits = through(shrunk(parts[a], SEAM * inch), shrunk(parts[b], SEAM * inch) if k in moving else parts[b])
			if len(hits):
				seats[pair] = seated_(pair, i, model.worlds(posed), hits)
	for step, t in enumerate(values):
		posed = verify.pose(jet.joints, {**held, drive: float(t)})
		parts, worlds = model.parts(posed), model.worlds(posed)
		boxes = {name: (p.reshape(-1, 3).min(0), p.reshape(-1, 3).max(0)) for name, p in parts.items()}
		pulled = {}
		for i, k in pairs:
			a, b = nodes[i]["name"], nodes[k]["name"]
			if a not in parts or b not in parts or (boxes[a][0] > boxes[b][1]).any() or (boxes[b][0] > boxes[a][1]).any():
				continue
			for n in (a, b) if k in moving else (a,):
				if n not in pulled:
					pulled[n] = shrunk(parts[n], SEAM * inch)
			hits = through(pulled[a], pulled[b] if k in moving else parts[b])
			pair = frozenset((a, b))
			if len(hits) and pair in joined:
				local = seated_(pair, i, worlds, hits)
				if step == 0 and pair not in MADE:
					seats[pair] = local
					continue
				seat = seats.get(pair)
				if seat is not None:
					hits = hits[np.array([np.linalg.norm(seat - p, axis=1).min() for p in local]) > 2 * inch]
			if len(hits) and pair in OVERLAPS:
				w = worlds[model.index[OVERLAPS[pair]]]
				along = ((hits - w[:3, 3]) @ w[:3, :3]) @ shock_axes[OVERLAPS[pair]]
				hits = hits[along > 0]
			if len(hits) and pair in FOOTED:
				w = worlds[model.index[FOOTED[pair]]]
				bolt = w[:3, :3] @ foot_axes[FOOTED[pair]]
				hits = hits[~afoot(pair, (hits - w[:3, 3]) @ bolt / inch, lower)]
			if len(hits) and tops:
				hits = hits[~overhead((a, b), FRAME.source(hits).reshape(-1, 3), tops)]
			for door, other in ((i, k), (k, i)):
				if len(hits) and door in doors and (other not in moving or other in doors):
					if np.allclose(worlds[door], model.rest[door], atol=1e-9):
						hits = hits[:0]   # closed: the wells check judges a door's seat
						break
					if door in hinges:
						origin, axis = hinges[door]
						off = hits - origin
						hits = hits[np.linalg.norm(off - np.outer(off @ axis, axis), axis=1) > HINGE * inch]
			if len(hits):
				entry = found.setdefault((a, b), {"at": [], "points": []})
				entry["at"].append(round(float(t), 3))
				entry["points"].append(FRAME.source(hits))
	for (a, b), entry in sorted(found.items()):
		p = np.concatenate(entry["points"])
		lo, hi = p.min(0), p.max(0)
		yield result("layout.motion", f"{a} through {b}, {drive}{label} {min(entry['at'])}-{max(entry['at'])} at FS {lo[0]:.0f}-{hi[0]:.0f}, WL {lo[1]:.0f}-{hi[1]:.0f}, BL {lo[2]:.0f}-{hi[2]:.0f}",
			0, len(entry["at"]), 0, "steps")
	yield result("layout.motion", f"pairs of parts crossing as the {drive} moves{label}, of {len(pairs)} pairs over {steps} steps", 0, len(found), 0, "pairs")
	if drive != "gear":
		return
	# the sweep poses the gear along the retraction, the nose leg leading;
	# the extension lowers both legs together, the doors open either way, so
	# its poses differ only in where one leg stands against the other: no
	# pose of the nose leg's parts reaches a main leg's through their strokes
	def riding(part):
		return [nodes[i]["name"] for i in moving if any(jet.joints.get(nodes[k]["name"], {}).get("drive") == f"gear.{part}" for k in lines[i])]
	reach = {}
	for part in ("nose", "main"):
		swept = np.concatenate([jet.points(riding(part), {"gear.doors": 1.0, f"gear.{part}": float(t)}).reshape(-1, 3) for t in np.linspace(0, 1, 11)])
		reach[part] = (swept.min(0), swept.max(0))
	overlap = np.minimum(reach["nose"][1], reach["main"][1]) - np.maximum(reach["nose"][0], reach["main"][0])
	yield result("layout.motion", "nose leg's and main legs' reaches overlapping through their strokes", 0.0, max(0.0, float(overlap.min())), 0.0)


# How far a leg's wheel must rise past where the jet stands before its oleo is
# fully in, m: a carrier trap at 3.5 m/s compresses the server's struts 0.151 m
# at the nose and 0.271 m at the mains, 0.098 and 0.198 more than standing, and
# the drawn tyre goes into the deck by what its leg cannot take
TRAP = {"nose": 0.098, "left": 0.198, "right": 0.198}
# How far out of the box a joint fills as the jet stands its parts may meet
# with the leg pushed in, inches: the main arm's root, turning 14 deg about
# its pin in the post's fork, meets it up to 1.0 in higher
SEAT = 1.25
# What each main shock's piston slides in, its upper cylinder and its can
SHEATHS = {f"gear_{side}_shock_piston": (f"gear_{side}_shock", f"gear_{side}_shock_can") for side in ("left", "right")}
# and the planing linkage's upper rod, whose inner half slides in its outer and
# ends in the clamp on the lower rod
SHEATHS.update({f"gear_{side}_tie_rod": (f"gear_{side}_tie", f"gear_{side}_rod") for side in ("left", "right")})


def pressed(jet, leg, steps=6):
	# A leg pushed in from standing to fully in (the points file's static and
	# full), gear down: its wheel's rise, and no part its oleo moves passing
	# through another that it does not carry along, the post it rides
	# included, by more than the seam (SEAM). Where two parts meet as the jet
	# stands (a pin in its boss, the arm's root in the post's fork) is their
	# joint: only a crossing further than SEAT out of the box it fills, in the
	# frame of the part the oleo moves less, is a clash. What a main
	# shock's piston meets inside the cylinder or the can it slides in is not:
	# neither shows
	model, nodes, inch, drive = jet.model, jet.model.nodes, FRAME.unit, f"oleo.{leg}"
	told = jet.document["points"]["gear"]
	stance = {"gear": 1, **{f"oleo.{k}": told[k]["static"] for k in told}}
	poses = [{**stance, drive: float(d)} for d in np.linspace(told[leg]["static"], told[leg]["full"], steps)]

	def lineage(i):
		out = []
		while i is not None:
			out.append(i)
			i = nodes[i]["parent"]
		return out
	driven = {i: frozenset(k for k in lineage(i) if jet.joints.get(nodes[k]["name"], {}).get("drive") == drive) for i, n in enumerate(nodes) if n["mesh"] is not None}
	moving = [i for i in driven if driven[i]]
	if not moving:
		raise KeyError(f"no part the {leg} oleo moves")
	hub = [FRAME.source(model.worlds(verify.pose(jet.joints, p))[model.index[f"gear_{leg}_wheel"]][:3, 3][None])[0] for p in (poses[0], poses[-1])]
	rise = float(hub[1][1] - hub[0][1]) * inch
	yield result("layout.gear", f"{leg} wheel's rise from standing to fully in, short of what a 3.5 m/s trap asks", 0.0, max(0.0, TRAP[leg] - rise), 0.0005, "m")
	pairs = [(i, k) for i in moving for k in driven if k != i and driven[i] != driven[k] and not (driven[k] and k < i)]
	seats, found = {}, {}
	for drives in poses:
		posed_ = verify.pose(jet.joints, drives)
		parts, worlds = model.parts(posed_), model.worlds(posed_)
		boxes = {name: (p.reshape(-1, 3).min(0), p.reshape(-1, 3).max(0)) for name, p in parts.items()}
		for i, k in pairs:
			a, b = nodes[i]["name"], nodes[k]["name"]
			if a not in parts or b not in parts or (boxes[a][0] > boxes[b][1]).any() or (boxes[b][0] > boxes[a][1]).any():
				continue
			hits = through(shrunk(parts[a], SEAM * inch), parts[b])
			for n in (a, b):
				for sheath in SHEATHS.get(n, ()):
					if len(hits):
						hits = hits[~enclosed(hits, parts[sheath])]
			if not len(hits):
				continue
			w = worlds[k if len(driven[k]) <= len(driven[i]) else i]
			local = (hits - w[:3, 3]) @ w[:3, :3]
			if drives is poses[0]:
				seats[(a, b)] = (local.min(0) - SEAT * inch, local.max(0) + SEAT * inch)
				continue
			if (a, b) in seats:
				lo, hi = seats[(a, b)]
				hits = hits[((local < lo) | (local > hi)).any(1)]
			if len(hits):
				found.setdefault((a, b), []).append(FRAME.source(hits))
	for (a, b), points_ in sorted(found.items()):
		p = np.concatenate(points_)
		lo, hi = p.min(0), p.max(0)
		yield result("layout.gear", f"{a} through {b}, the {leg} oleo from standing to fully in at FS {lo[0]:.0f}-{hi[0]:.0f}, WL {lo[1]:.0f}-{hi[1]:.0f}, BL {lo[2]:.0f}-{hi[2]:.0f}", 0, len(points_), 0, "steps")
	yield result("layout.gear", f"pairs of parts crossing as the {leg} oleo goes from standing to fully in, of {len(pairs)} pairs over {steps} steps", 0, len(found), 0, "pairs")


def result(fact, what, expected, measured, tolerance, unit="in"):
	# One measurement. A measurement of nothing (NaN off the skin) fails: NaN
	# compares false against any tolerance, and would pass
	measured = float(measured)
	return {"fact": fact, "what": what, "expected": round(float(expected), 3), "measured": round(measured, 3) if math.isfinite(measured) else math.inf,
		"tolerance": tolerance, "unit": unit}


def failed(r):
	# within tolerance or failed: a NaN anywhere (an expected value or
	# tolerance taken off the model) compares false, and fails
	return "missing" in r or not abs(r["measured"] - r["expected"]) <= r["tolerance"]


def cheek_face(station, waterline):
	# The cheek station's outboard face's buttline at a station and waterline,
	# as the build lays it (layout.nacelle cheek face): its plane leaning in
	# going up, measured at the slot, and ahead of it through the LAU-116's
	# front_top mark at the same lean, straight between
	face, lau = FACTS["layout"]["nacelle"]["cheek"]["face"], FACTS["layout"]["stores"]["lau116"]
	front = (lau["front_top"][0] + lau["front_bottom"][0]) / 2
	ahead = lau["front_top"][2] + face["lean"] * (lau["front_top"][1] - face["waterline"])
	base = np.interp(station, [front, face["station"]], [ahead, face["buttline"]])
	return base + face["lean"] * (face["waterline"] - np.asarray(waterline, float))


def across_at(points, waterline, inboard=False):
	# Where a section's segments (a cut's points, in pairs) cross a waterline:
	# the outermost buttline, or the innermost; NaN where none does
	a, b = points.reshape(-1, 2, 3)[:, 0], points.reshape(-1, 2, 3)[:, 1]
	hit = (a[:, 1] - waterline) * (b[:, 1] - waterline) < 0
	t = (waterline - a[hit, 1]) / (b[hit, 1] - a[hit, 1])
	bl = a[hit, 2] + (b[hit, 2] - a[hit, 2]) * t
	return float(bl.min() if inboard else bl.max()) if len(bl) else math.nan


def cast_edge(section, cast):
	# A closed door's free edge against the photos' casts of it ({photo:
	# [[station, buttline], ...]}): (photo, station, the cast's buttline, the
	# least buttline of the door's section there), one a cast point. section(fs)
	# is the door cut across at that station (points, in stations, waterlines
	# and buttlines), not its corners near it: a door whose edge runs along the
	# skin's grid has none for feet. A station the door does not reach is a
	# KeyError, never a pass
	out = []
	for photo, rows in cast.items():
		for fs, bl in rows:
			cut = section(fs)
			if not len(cut):
				raise KeyError(f"the door does not reach FS {fs:g} ({photo})")
			out.append((photo, fs, bl, float(cut[:, 2].min())))
	return out


def chosen(fact, only):
	# whether a group runs under --only: every group without it, else a group
	# whose guard's fact is one named
	return not only or fact in only


def checks(jet, only=(), seen=None):
	# Yields {"fact", "what", "expected", "measured", "tolerance", "unit"} or {"fact", "what", "missing"},
	# from the groups chosen() keeps; `seen` collects every group's fact, run or not
	F = FACTS

	def guard(fact, what, fn):
		if seen is not None:
			seen.add(fact)
		if not chosen(fact, only):
			return []
		# a group that cannot measure reports it, as a failure, and the rest run
		# on: a fact or part not found (KeyError), or nothing left to measure (a
		# reduction over an empty selection: ValueError, IndexError)
		try:
			return list(fn())
		except KeyError as e:
			return [{"fact": fact, "what": what, "missing": str(e).strip("'\"")}]
		except (ValueError, IndexError) as e:
			return [{"fact": fact, "what": what, "missing": f"nothing to measure ({type(e).__name__}: {e})"}]

	apex = value(F["nose"]["apex"])
	# gear down as the photos stand the jet: the nose oleo in by its stroke
	# from its length in flight, where the model rests it, and the main legs'
	# arms pushed up by their droop, as the points file gives it (a jet
	# without its gear's points reports their checks failing, not a crash)
	down = {"gear": 1, "oleo.nose": F["layout"]["gear"]["legs"]["nose"]["extension"] * FRAME.unit}
	down.update({f"oleo.{leg}": jet.document.get("points", {}).get("gear", {}).get(leg, {}).get("static", 0.0) for leg in ("left", "right")})
	every = list(jet.parts())

	# Overall
	def overall():
		p = jet.points(every)
		# to the foot NATOPS gives it in (facts: overall.length)
		yield result("overall.length", "nose apex to the aftmost point", value(F["overall"]["length"]) * 12, p[:, 0].max() - p[:, 0].min(), 6.0)
		w = jet.points([n.format(s=s) for n in WING for s in ("left", "right")])
		yield result("overall.span.spread", "wingtip to wingtip", value(F["overall"]["span"]["spread"]) * 12, w[:, 2].max() - w[:, 2].min(), 1.0)
		# the folded panels' span, without the fairings under them (layout.wing_fairing),
		# which turn outboard with the panel 4.3 in a side: see facts overall.span.folded
		folded = jet.points([n for n in every if not n.startswith("gear") and not n.startswith("fairing_") and not n.startswith("lamp_position_fold")], {"fold": 1})
		yield result("overall.span.folded", "span with the wings folded, the panels without their underwing fairings", value(F["overall"]["span"]["folded"]) * 12, folded[:, 2].max() - folded[:, 2].min(), 3.0)
		# the outer panel turned as far as the photos fold it (layout.fold): the
		# rigid turn taking its points at rest onto its points folded
		for side in ("left", "right"):
			spread, turned = jet.points([f"wing_outer_{side}"]), jet.points([f"wing_outer_{side}"], {"fold": 1})
			u, _, vt = np.linalg.svd((turned - turned.mean(0)).T @ (spread - spread.mean(0)))
			rotation = u @ vt
			angle = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(rotation) - 1) / 2))))
			yield result("layout.fold", f"{side} outer wing's fold", F["layout"]["fold"]["angle"], angle, 1.0, "deg")
		# the ground: the plane through the three tyres' lowest points (the jet
		# need not sit level on its gear)
		contacts = []
		for wheel in ("gear_left_wheel", "gear_right_wheel", "gear_nose_wheel"):
			w = jet.points([wheel], down)
			contacts.append(w[np.argmin(w[:, 1])])
		a, b, c = contacts
		normal = np.cross(b - a, c - a)
		normal = normal / np.linalg.norm(normal) * (1 if normal[1] > 0 else -1)
		above = lambda pts: float(((pts - a) @ normal).max())
		yield result("overall.height.fins", "ground to the fin tops, gear down", value(F["overall"]["height"]["fins"]) * 12, above(jet.points(["fin_left", "fin_right"])), 1.5)
		yield result("overall.height.canopy", "ground to the closed canopy's top", value(F["overall"]["height"]["canopy"]) * 12, above(jet.points(["canopy"])), 1.5)
		g = F["layout"]["gear"]
		yield result("layout.gear", "main tyres' contact", g["axles"]["main"] - g["tyres"]["main"]["diameter"] / 2, (a[1] + b[1]) / 2, 0.5, "WL in")
		flaps = sorted(n for n in jet.parts() if "_petal_" in n)
		nozzles = jet.points(flaps)
		yield result("layout.nozzle", "nozzles' exit", F["layout"]["nozzle"]["exit"], nozzles[:, 0].max(), 0.5, "FS in")
		yield result("overall.exhaust", "nose apex to the nozzles' exit", value(F["overall"]["exhaust"]) * 12, nozzles[:, 0].max() - jet.points(["fuselage"])[:, 0].min(), 0.5)
		lip = nozzles[nozzles[:, 0] > nozzles[:, 0].max() - 0.5]
		yield result("layout.nozzle", "nozzle exit's lower lip", F["layout"]["nozzle"]["waterline"] - F["layout"]["nozzle"]["radius"][1], lip[:, 1].min(), 0.5, "WL in")
		# the burner's glowing faces sit inside the nozzles, short of the exit
		burner = jet.points(["burner_left", "burner_right"])
		yield result("layout.nozzle", "burner's faces short of the nozzles' exit", 0.0, max(0.0, burner[:, 0].max() - F["layout"]["nozzle"]["exit"] + 1.0), 0.01, "FS in")
		yield result("layout.nozzle", "burner inside the nozzle's exit", 0.0, max(0.0, F["layout"]["nozzle"]["waterline"] - F["layout"]["nozzle"]["radius"][1] - burner[:, 1].min()), 0.01, "WL in")
		# the tailpipes (layout.burner): the fuselage's faces in the burner's
		# finish, a tunnel along each engine's axis from the fuselage's closed
		# end, where the burner's ring meets it, forward as the liner and then
		# the casing to the wall behind the turbine's blades
		end = F["layout"]["nozzle"]["start"] + F["layout"]["nacelle"]["end"]["lip"]
		yield result("layout.burner", "burner's forward ring on the fuselage's closed end", end, burner[:, 0].min(), 0.05, "FS in")
		liner = jet.model.parts(None, materials=("burner",)).get("fuselage")
		if liner is None:
			raise KeyError("no tailpipe in the fuselage")
		liner = FRAME.source(liner.reshape(-1, 3))
		pipe, (front, casing) = F["layout"]["petals"]["tailpipe"], F["layout"]["burner"]["liner"]
		for side, name in ((-1, "left"), (1, "right")):
			station, off, _ = axial(liner[np.sign(liner[:, 2]) == side])
			yield result("layout.burner", f"{name} tailpipe's forward end, the wall behind the turbine", F["layout"]["burner"]["back"], float(station.min()), 0.05, "FS in")
			yield result("layout.burner", f"{name} tailpipe's aft end, the fuselage's closed end", end, float(station.max()), 0.05, "FS in")
			yield result("layout.burner", f"{name} liner's radius round the engine's axis, the tailpipe's", pipe, float(off[station > front + 0.1].max()), 0.05, "in")
			yield result("layout.burner", f"{name} casing's radius round the engine's axis, ahead of the liner", casing, float(off[station < front - 0.1].max()), 0.05, "in")
			yield from works(jet, name)
		# the outer flaps: twelve a side, closing on the drive to tm100159's exit, the burner as wide as the open throat
		petals = F["layout"]["petals"]
		for side in ("left", "right"):
			yield result("layout.petals", f"{side} nozzle's outer flaps", petals["count"], sum(n.startswith(f"nozzle_{side}_petal_") for n in flaps), 0, "flaps")
		bottom = f"nozzle_right_petal_{petals['count'] // 2 + 1}"
		# closed, the bottom flap's aft end on the vertical through the engine's
		# axis: its divergent flap's face (the gas path's exit) the closed
		# radius from the axis
		p = jet.points([bottom], {"nozzle": 1})
		e = F["engine"]
		axis = value(e["buttline"]) * 12 - (p[:, 0] - value(F["reference"]["station"])) * math.tan(math.radians(value(e["angle"])))
		below = p[(p[:, 0] > p[:, 0].max() - 0.5) & (np.abs(p[:, 2] - axis) <= 0.6)]
		yield result("layout.petals", "closed nozzle's exit radius", petals["closed"], F["layout"]["nozzle"]["waterline"] - below[:, 1].max(), 0.1)
		# open (at rest), on the same vertical: the gas path from the exit in to
		# the throat (the divergent flap) and on to the tailpipe (the convergent
		# flap), their faces' points and the lengths between them
		n = F["layout"]["nozzle"]
		p = jet.points([bottom])
		axis = value(e["buttline"]) * 12 - (p[:, 0] - value(F["reference"]["station"])) * math.tan(math.radians(value(e["angle"])))
		line = p[np.abs(p[:, 2] - axis) <= 0.6]
		radius = n["waterline"] - line[:, 1]
		inside = line[radius < n["radius"][1] - 1.0]
		gas = n["waterline"] - inside[:, 1]
		throat = inside[np.argmin(gas)]
		exit_ = inside[inside[:, 0] > inside[:, 0].max() - 0.1]
		exit_ = exit_[np.argmax(exit_[:, 1])]
		front = inside[inside[:, 0] < inside[:, 0].min() + 0.1]
		front = front[np.argmax(front[:, 1])]
		yield result("layout.petals", "open throat's radius, where the divergent flaps end", petals["throat"][1], n["waterline"] - throat[1], 0.1)
		yield result("layout.petals", "tailpipe's radius, where the convergent flaps start", petals["tailpipe"], n["waterline"] - front[1], 0.1)
		yield result("layout.petals", "divergent flaps' length", petals["divergent"], np.linalg.norm((exit_ - throat)[:2]), 0.1)
		yield result("layout.petals", "convergent flaps' length", petals["convergent"], np.linalg.norm((throat - front)[:2]), 0.1)
		# the gas path's wall unbroken: straight down from the axis every half
		# inch from the tailpipe to the exit, the first face met on the bottom
		# flap lies on the convergent and divergent flaps' cones
		inner = n["radius"][1] - 1.5
		waist = n["exit"] - petals["divergent"] * math.cos(math.asin((inner - petals["throat"][1]) / petals["divergent"]))
		tail = waist - petals["convergent"] * math.cos(math.asin((petals["tailpipe"] - petals["throat"][1]) / petals["convergent"]))
		tris = jet.tris([bottom])
		downward = FRAME.axes @ np.array([0.0, -1.0, 0.0])
		worst = 0.0
		for station in np.arange(tail + 0.25, n["exit"] - 0.25, 0.5):
			bl = value(e["buttline"]) * 12 - (station - value(F["reference"]["station"])) * math.tan(math.radians(value(e["angle"])))
			origin = FRAME.model(np.array([station, n["waterline"], bl]))
			met = first_hit(tris, origin, downward)
			wall = met / 0.0254 if met is not None else 99.0
			if station < waist:
				cone = petals["tailpipe"] + (petals["throat"][1] - petals["tailpipe"]) * (station - tail) / (waist - tail)
			else:
				cone = petals["throat"][1] + (inner - petals["throat"][1]) * (station - waist) / (n["exit"] - waist)
			worst = max(worst, abs(wall - cone))
		yield result("layout.petals", "gas path's wall off the flaps' cones, worst, from the tailpipe to the exit", 0.0, worst, 0.15)
		# the stepped tabs: the bottom flap's outer face round its engine's
		# axis, as angles from the bottom (positive outboard): what only its
		# forward part covers ends at the step, and its aft part reaches round
		# past the forward part's edge by the step
		for side in ("left", "right"):
			flap = jet.points([f"nozzle_{side}_petal_{petals['count'] // 2 + 1}"])
			sign = 1 if side == "right" else -1
			axis = value(e["buttline"]) * 12 - (flap[:, 0] - value(F["reference"]["station"])) * math.tan(math.radians(value(e["angle"])))
			radius = np.hypot(flap[:, 1] - n["waterline"], flap[:, 2] - sign * axis)
			outer = flap[radius > n["radius"][1] - 0.3]
			angle = np.degrees(np.arctan2(sign * (outer[:, 2] - sign * axis[radius > n["radius"][1] - 0.3]), n["waterline"] - outer[:, 1]))
			# the step runs anticlockwise seen from behind on both engines (the
			# photos', layout.petals note): past the bottom, outboard on the
			# right and inboard on the left
			turned = angle * sign
			step = 360 / petals["count"] * petals["step"][1]
			lone = turned < turned.min() + step / 2
			yield result("layout.petals", f"{side} nozzle's stepped tabs' station, from the exit as a share of the flaps' length", petals["step"][0], (n["exit"] - outer[lone, 0].max()) / (n["exit"] - n["start"]), 0.02, "of the length")
			aft, forward = outer[:, 0] > outer[lone, 0].max() + 0.5, outer[:, 0] < outer[lone, 0].max() - 0.5
			# (nothing aft of a step that is not there: no step round)
			reach = (turned[aft].max() - turned[forward].max()) / (360 / petals["count"]) if aft.any() and forward.any() else 0.0
			yield result("layout.petals", f"{side} nozzle's stepped tabs' step round, as a share of a flap's width", petals["step"][1], reach, 0.02, "of the width")
		glow = jet.points(["burner_right"])
		ring = glow[glow[:, 0] > glow[:, 0].max() - 1.0][:, 1:]   # the near end, square to the converging axis
		yield result("layout.petals", "burner's radius, the open throat's", petals["throat"][1], np.linalg.norm(ring - ring.mean(0), axis=1).max(), 0.1)
		ring = glow[glow[:, 0] < glow[:, 0].min() + 1.0][:, 1:]
		yield result("layout.petals", "burner's radius at its forward end, the tailpipe's", petals["tailpipe"], np.linalg.norm(ring - ring.mean(0), axis=1).max(), 0.1)

	yield from guard("overall", "overall", overall)

	# Nose and forebody sections
	def nose():
		p = jet.points(["fuselage"])
		tip = p[np.argmin(p[:, 0])]
		# (the four sources' apexes, the pointed cone's, stand between FS 59.8 and 60.6)
		yield result("nose.apex", "nose apex station", apex, tip[0], 0.6, "FS in")
		cone, knob = F["layout"]["nosecone"], jet.points(["nose_tip"])
		yield result("layout.nosecone", "radome's skin's forward end", cone["tip"], tip[0], 0.05, "FS in")
		for s, r in cone["radii"][1:]:
			q = jet.cut(["fuselage"], [s, 100, 0], [1, 0, 0])
			yield result("layout.nosecone", f"radome's radius at FS {s:g}", r, np.ptp(q[:, 1]) / 2, 0.08)
		yield result("layout.nosecone", "knob's front", cone["knob"]["station"] - cone["knob"]["radius"], knob[:, 0].min(), 0.03, "FS in")
		yield result("layout.nosecone", "knob across", 2 * cone["knob"]["radius"], np.ptp(knob[:, 2]), 0.06)
		yield result("layout.nosecone", "knob's middle against the radome's end's", (p[p[:, 0] < tip[0] + 0.01][:, 1].min() + p[p[:, 0] < tip[0] + 0.01][:, 1].max()) / 2, (knob[:, 1].min() + knob[:, 1].max()) / 2, 0.05, "WL in")
		end = p[p[:, 0] < tip[0] + 0.01][:, 1]
		yield result("nose.apex", "nose apex on the fuselage reference line, its end's middle", value(F["datum"]["apex"]), (end.min() + end.max()) / 2, 0.5, "WL in")
		droop = math.radians(value(F["nose"]["droop"]))
		centres = {}
		for row in F["sections"]:
			s = row["station"]
			canted = "canted" in row.get("note", "")
			flat = jet.cut(["fuselage"], [s, 100, 0], [1, 0, 0])
			middle = (flat[:, 1].max() + flat[:, 1].min()) / 2
			if canted:
				# square to the nosecone's drooped axis: the top leans forward
				normal = [math.cos(droop), math.sin(droop), 0]
				q = jet.cut(["fuselage"], [s, middle, 0], normal)
				up = np.array([-math.sin(droop), math.cos(droop), 0])
				height = (q @ up).max() - (q @ up).min()
			else:
				q = flat
				height = q[:, 1].max() - q[:, 1].min()
			centres[s] = middle
			fact = f"sections@{s}"
			yield result(fact, f"FS {s} section height", row["height"], height, 0.5)
			yield result(fact, f"FS {s} section width", row["width"], q[:, 2].max() - q[:, 2].min(), 0.5)
		slope = math.degrees(math.atan((centres[107] - centres[70]) / (107 - 70)))
		yield result("nose.droop", "nosecone axis droop, FS 70 to 107", value(F["nose"]["droop"]), slope, 1.0, "deg")
		# ahead of the first cited section, a circle, the nosecone round to its
		# tip: each section's width against its height
		first = min(r["station"] for r in F["sections"])
		for s in (61.5, 63.0, 65.0, 67.5):
			q = jet.cut(["fuselage"], [s, 100, 0], [1, 0, 0])
			yield result("sections", f"FS {s:g} section's width over its height, the nosecone round ahead of FS {first:g}", 1.0, (q[:, 2].max() - q[:, 2].min()) / (q[:, 1].max() - q[:, 1].min()), 0.05, "ratio")
		for row in F["forebody"]["value"]:
			s = row["station"]
			q = jet.cut(["fuselage"], [s, 100, 0], [1, 0, 0])
			yield result("forebody", f"FS {s} height (McDonnell Douglas drawing)", row["height"], q[:, 1].max() - q[:, 1].min(), 1.5)
			yield result("forebody", f"FS {s} width (McDonnell Douglas drawing)", row["width"], q[:, 2].max() - q[:, 2].min(), 1.5)

	yield from guard("sections", "forebody", nose)

	# LEX
	def lex():
		graph = F["lex"]["graph"]["value"]
		rows = [(r["station"], r["span"], f"lex.sections@{r['station']}", 1.0) for r in F["lex"]["sections"]]
		rows += [(s, span, "lex.graph", 2.5) for s, span in graph if s >= 220]
		for s, span, fact, tolerance in rows:
			q = jet.cut(["lex_right"], [s, 100, 0], [1, 0, 0])
			edge = q[np.argmax(q[:, 2])]
			body = jet.cut(["fuselage"], [s, 100, 0], [1, 0, 0])
			band = body[np.abs(body[:, 1] - q[np.argmin(q[:, 2]), 1]) < 3]
			yield result(fact, f"FS {s} LEX span from its root", span, edge[2] - band[:, 2].max(), tolerance)

	yield from guard("lex", "LEX", lex)

	# The LEX's underside at the traced sections (lex.underside): each
	# section registered on the LEX's top, where the build places the top from
	# the same trace, then the underside's height above that keel at each of
	# the trace's buttlines between its root's fillet and its edge
	def underside():
		traced = json.loads((HERE / "references" / "sections.json").read_text())["sections"]

		def crossing(segments, bl):
			# the waterlines (or heights) where segments ((N, 2, 2) BL, WL) cross a buttline
			a, b = segments[:, 0], segments[:, 1]
			across = (a[:, 0] - bl) * (b[:, 0] - bl) <= 0
			a, b = a[across], b[across]
			f = (bl - a[:, 0]) / np.where(b[:, 0] != a[:, 0], b[:, 0] - a[:, 0], 1)
			return a[:, 1] + f * (b[:, 1] - a[:, 1])

		for sec in F["lex"]["underside"]["value"]:
			station = sec["station"]
			if station not in (296, 357):
				continue
			outline = np.array(traced[str(station)]["outline"], float)
			halves = [np.stack([outline[:-1] * [k, 1], outline[1:] * [k, 1]], 1) for k in (1, -1)]
			q = jet.cut(["lex_right"], [station, 100, 0], [1, 0, 0])[:, [2, 1]].reshape(-1, 2, 2)
			flat = [bl for bl, _ in sec["heights"] if 26 <= bl <= 38]
			keel = float(np.median([crossing(q, bl).max() - np.mean([crossing(h, bl).max() for h in halves]) for bl in flat]))
			for bl, height in sec["heights"]:
				low = crossing(q, bl)
				yield result("lex.underside", f"FS {station} LEX underside at BL {bl:g}, above the keel its top sets", height, float(low.min()) - keel if len(low) else math.nan, 1.0)

	yield from guard("lex.underside", "LEX underside", underside)

	# The LEX's top across its span at the traced sections: how far it has
	# fallen from its root toward its edge, as a share of the whole fall, at
	# the outer half's points, against the section's own (build.py
	# section_fall; each from where its top leaves the body's wall, the first
	# buttline from which it drops under an inch in the next, to its own
	# edge): one fall curve for every section stood FS 357's top 1.0-1.5 in
	# over its section within 7 in of the edge
	def fall():
		traced = json.loads((HERE / "references" / "sections.json").read_text())["sections"]

		def crossing(segments, bl):
			a, b = segments[:, 0], segments[:, 1]
			across = (a[:, 0] - bl) * (b[:, 0] - bl) <= 0
			a, b = a[across], b[across]
			f = (bl - a[:, 0]) / np.where(b[:, 0] != a[:, 0], b[:, 0] - a[:, 0], 1)
			return a[:, 1] + f * (b[:, 1] - a[:, 1])

		for sec in F["lex"]["underside"]["value"]:
			station = sec["station"]
			outline = np.array(traced[str(station)]["outline"], float)
			trace = np.stack([outline[:-1], outline[1:]], 1)
			build = jet.cut(["lex_right"], [station, 100, 0], [1, 0, 0])[:, [2, 1]].reshape(-1, 2, 2)
			top = lambda segments, bl: float(crossing(segments, bl).max())
			root = sec["heights"][0][0]
			while top(trace, root) - top(trace, root + 1.0) > 1.0:
				root += 0.25
			ends = {"trace": (trace, sec["edge"] - 0.05), "build": (build, float(build[:, :, 0].max()) - 0.05)}
			for t in (0.67, 0.78, 0.89):
				share = {}
				for name, (segments, edge) in ends.items():
					high, low = top(segments, root), top(segments, edge)
					share[name] = (high - top(segments, root + (edge - root) * t)) / (high - low)
				yield result("lex.underside", f"FS {station} LEX top's fall from its root at {t:.2f} of its span, a share of the whole", share["trace"], share["build"], 0.06, "share")

	yield from guard("lex.underside", "LEX top's fall", fall)

	# The LEX's apex and fence (tp3111's base; the photos' apex and top corners)
	def lex_parts():
		start = F["layout"]["lex"]["apex"]
		edge = jet.points(["lex_right"])
		tip = edge[edge[:, 0] < edge[:, 0].min() + 0.3]
		yield result("layout.lex", "LEX apex", start["station"], edge[:, 0].min(), 0.5, "FS in")
		yield result("layout.lex", "LEX apex", start["waterline"], tip[:, 1].mean(), 1.0, "WL in")
		# from its apex the blade leaves the wall as an edge, not a slab, and
		# its top climbs aft with its root, without steps, where its span grows
		# (ahead of FS 253): the change in its climb between sections 1.5 in apart
		first = jet.cut(["lex_right"], [start["station"] + 0.1, 100, 0], [1, 0, 0])
		yield result("layout.lex", "LEX's section at its apex, its height", 0.0, float(np.ptp(first[:, 1])) if len(first) else math.nan, 0.1)
		tops = [jet.cut(["lex_right"], [s, 100, 0], [1, 0, 0])[:, 1].max() for s in np.arange(start["station"] + 1.5, 253, 1.5)]
		yield result("layout.lex", "LEX's top ahead of FS 253, its largest change of climb between sections 1.5 in apart", 0.0, float(np.abs(np.diff(tops, 2)).max()), 0.15)
		# its edge's waterline where the side photos see it: the top of the
		# lip at the section's outermost buttline
		for station, waterline in F["layout"]["lex"]["edge"]:
			cut = jet.cut(["lex_right"], [station, 100, 0], [1, 0, 0]).reshape(-1, 3)
			lip = cut[cut[:, 2] > cut[:, 2].max() - 0.05] if len(cut) else cut
			yield result("layout.lex", f"LEX edge at FS {station}", waterline, float(lip[:, 1].max()) if len(lip) else math.nan, 0.3, "WL in")
		base = F["lex"]["fence"]["value"]
		plate = jet.points(["lex_fence_right"])
		low = plate[plate[:, 1] < plate[:, 1].min() + 1.5]
		yield result("lex.fence", "fence base's leading end", base["leading"], low[:, 0].min(), 0.5, "FS in")
		yield result("lex.fence", "fence base's trailing end", base["trailing"], low[:, 0].max(), 0.5, "FS in")
		yield result("lex.fence", "fence base", base["buttline"], low[:, 2].mean(), 0.5, "BL in")
		lex_top = jet.cut(["lex_right"], [(base["leading"] + base["trailing"]) / 2, 100, 0], [1, 0, 0])
		floor = lex_top[np.abs(lex_top[:, 2] - base["buttline"]) < 1.0][:, 1].max()
		yield result("lex.fence", "fence height above the LEX", base["height"], plate[:, 1].max() - floor, 1.0)
		for key, corner in (("front", 0), ("aft", 1)):
			want = F["layout"]["lex"]["fence"][key]
			top = plate[plate[:, 1] > plate[:, 1].max() - 1.0]
			got = top[np.argmin(top[:, 0])] if key == "front" else top[np.argmax(top[:, 0])]
			yield result("layout.lex", f"fence's top {key} corner", want[0], got[0], 0.6, "FS in")
		# the LEX's top under the photos' points on it, outboard of the fence
		lex_skin = jet.points(["lex_right"]).reshape(-1, 3, 3)
		for st, wl, bl in F["layout"]["lex"]["crown"]["points"]:
			# (square to it: its side falls at 50-60 deg there, and the photos
			# hold a point within a quarter inch)
			yield result("layout.lex", f"LEX's top off the photos' point at FS {st:g} BL {bl:g}", 0.0, float(closest(np.array([[st, wl, bl]]), lex_skin)[0]), 0.25, "in")
		# the flange it stands on: its ends, its lip's reach at each boss and
		# half way between them, and a dark bolt on each boss
		foot = F["layout"]["lex"]["fence"]["foot"]
		for name, sign in (("lex_foot_left", -1), ("lex_foot_right", 1)):
			flange = jet.points([name])
			yield result("layout.lex", f"{name}'s forward end", foot["from"], flange[:, 0].min(), 0.1, "FS in")
			yield result("layout.lex", f"{name}'s aft end", foot["to"], flange[:, 0].max(), 0.1, "FS in")
			lip = lambda st: float((jet.cut([name], [st, 100, 0], [1, 0, 0])[:, 2] * sign).max())
			bosses = foot["bosses"]
			yield result("layout.lex", f"{name}'s lip between its bosses", base["buttline"] + foot["out"], lip((bosses[0]["station"] + bosses[1]["station"]) / 2), 0.1, "BL in")
			bolts = FRAME.source(jet.model.parts(verify.pose(jet.joints, {}), materials=("rubber",)).get(name, np.zeros((0, 3, 3))).reshape(-1, 3))
			for b in bosses:
				yield result("layout.lex", f"{name}'s lip at its boss at FS {b['station']:g}", base["buttline"] + foot["out"] + b["reach"], lip(b["station"]), 0.15, "BL in")
				own = bolts[np.abs(bolts[:, 0] - b["station"]) < 1.5] if len(bolts) else np.full((1, 3), np.nan)
				yield result("layout.lex", f"{name}'s bolt at FS {b['station']:g}", b["bolt"][0], float((own[:, 2] * sign).mean()) if len(own) else math.nan, 0.15, "BL in")

	yield from guard("lex.fence", "LEX fence", lex_parts)

	# The panel lines, cast onto the skin as the photos saw it, lie on the skin
	# as built: the paint lays each on the nearest surface and refuses one
	# standing more than an inch off, so a skin moved since a line was cast
	# shows here, in a draft, rather than only when the paint is baked
	def panels():
		skin = jet.points(every).reshape(-1, 3, 3)
		yield from panel_lines(skin, F["layout"]["panels"])
		# and the LEX's root slot, cut through the LEX (layout.lex slot): along
		# its line a ray from above falls past the LEX's top into the opening,
		# and 4 in outboard of it meets the LEX's top within an inch of the
		# line's waterline
		slot = F["layout"]["lex"]["slot"]
		for side, name in ((1, "right"), (-1, "left")):
			ends = np.array([slot["front"], slot["aft"]], float) * [1, 1, side]
			low, high = ends.min(0) - [3, 40, 9], ends.max(0) + [3, 9, 9]
			near = skin[((skin.min(1) <= high) & (skin.max(1) >= low)).all(1)]
			if not len(near):
				raise KeyError(f"no skin near the {name} LEX's slot")
			drop, beside = slot_open(near, ends, side)
			yield result("layout.lex", f"{name} LEX's slot open along its line: its least drop past the LEX's top (at least 2)", 2.0, min(drop, 2.0), 0.0)
			yield result("layout.lex", f"{name} LEX's top 4 in outboard of its slot, the furthest below the slot's line", 0.0, beside, 1.0)

	yield from guard("layout.panels", "panel lines", panels)

	# The LEX runs into the wing with no step: its aft end, behind the
	# junction, settles onto what lies beneath it, and nothing beneath pokes up
	# through its upper surface (a near-level crossing shows as a ragged line)
	def blend():
		junction = value(F["wing"]["junction"])
		lex_points = jet.points(["lex_right"])
		end = lex_points[:, 0].max()
		yield result("shape.lex", "LEX's aft end behind the LEX-wing junction (a square end sits on it)", 40.0, min(end - junction, 40.0), 20.0)
		beneath = ["fuselage", "inlet_right", "splitter_right", "wing_inner_right", "flap_leading_inner_right"]
		under = np.concatenate([jet.points([n]).reshape(-1, 3, 3) for n in beneath if n in jet.parts()])
		stations, buttlines = np.arange(200.0, end + 0.5, 1.0), np.arange(15.0, 60.5, 1.0)
		L = heights(jet.points(["lex_right"]).reshape(-1, 3, 3), stations, buttlines)
		U = heights(under, stations, buttlines)
		covered = ~np.isnan(L)
		# the body's own wall rises at the LEX's root: judge the blade, 2 in out from it
		root = np.array([np.nanmin(np.where(covered[:, i], buttlines, np.nan)) if covered[:, i].any() else np.inf for i in range(len(stations))])
		blade = covered & (buttlines[:, None] > root[None, :] + 2)
		# any at all: a skin a hundredth of an inch through shows as a speck
		poke = blade & (U > L)
		yield result("shape.lex", "LEX's upper surface something pokes through", 0.0, float(poke.sum()), 0.0, "sq in")
		# its aft edge lies flush on what it has landed on (layout.lex aft), all
		# along it: each buttline's last covered station, and each station's
		# outermost covered buttline from where the edge leaves the flap's inner
		# end, read a quarter inch inside it and against what lies beneath
		# there. Ended on the end's last 4 in alone, the row passed a patch run
		# on 16 in past the edge whose side stood 0.4-0.5 in up a dark strip
		edge = F["layout"]["lex"]["aft"]
		outer = max(p[2] for p in edge["points"])
		inner = min(b for _, b in edge["inboard"])
		fine, across = np.arange(438.0, end + 0.45, 0.25), np.arange(inner - 6.0, 54.1, 0.25)
		top = heights(jet.points(["lex_right"]).reshape(-1, 3, 3), fine, across)
		low = heights(under, fine, across)
		on = np.isfinite(top)
		# what lies beneath read at the edge, or where the skin it landed on is
		# culled there as hidden under it (more than an inch below its top: read
		# there the row found the inlet 18 in down), a quarter inch past it
		def beyond(values, k, height):
			after = values[k + 1] if k + 1 < len(values) else np.nan
			return after if height - values[k] > 1.0 and np.isfinite(after) else values[k]
		steps = []
		for j in range(len(across)):
			last = np.nonzero(on[j])[0]
			if len(last) and fine[last[-1]] > 443.0:
				steps.append((top[j, last[-1]] - beyond(low[j], last[-1], top[j, last[-1]]), fine[last[-1]], across[j]))
		for i in np.nonzero(fine > np.interp(54.0, *zip(*sorted((p[2], p[0]) for p in edge["points"]))))[0]:
			out = np.nonzero(on[:, i])[0]
			if len(out) and across[out[-1]] < outer:
				steps.append((top[out[-1], i] - beyond(low[:, i], out[-1], top[out[-1], i]), fine[i], across[out[-1]]))
		steps = [s for s in steps if np.isfinite(s[0])]
		if len(steps) < 40:
			raise KeyError(f"only {len(steps)} places along the LEX's aft edge")
		step = max(steps)
		yield result("shape.lex", f"LEX's aft edge standing above what lies beneath it, the most (FS {step[1]:g}, BL {step[2]:g})", 0.0, float(step[0]), 0.25)
		# and on the fuselage's shoulder, inboard of the walkway's corner,
		# flush, as the photos show its joint there: the step at its middle,
		# the skin's facets under it reaching 0.1 in here and there (the wing's
		# facets beside it, turning to its nose, keep the edge outboard a
		# little off the wing). Kept at its gap over the wing, it stood 0.15 in
		shoulder = [s[0] for s in steps if s[2] < min(p[2] for p in edge["points"]) - 0.5]
		if len(shoulder) < 20:
			raise KeyError(f"only {len(shoulder)} places along the LEX's aft edge on the fuselage")
		yield result("shape.lex", "LEX's aft edge on the fuselage's shoulder standing above it, the median", 0.0, float(np.median(shoulder)), 0.1)
		# and its outer edge beside the flap's inner end lies on the wing's skin:
		# 0.16 in over it, a strip of its side showed dark beside the flap's seam
		# (under it the wing pokes through, the first row above). Read 0.05 in
		# inside the edge, on the top's fall to it, up to 0.07 in over the wing
		for side_, sign in (("right", 1), ("left", -1)):
			edge_ = heights(jet.points([f"lex_{side_}"]).reshape(-1, 3, 3) * [1, 1, sign], along_ := np.arange(412.0, 443.6, 0.5), np.array([53.9, 54.2]))[1]
			wing_ = heights(jet.points([f"wing_inner_{side_}"]).reshape(-1, 3, 3) * [1, 1, sign], along_, np.array([53.9, 54.2]))[1]
			over_ = (edge_ - wing_)[np.isfinite(edge_) & np.isfinite(wing_)]
			if len(over_) < 50:
				raise KeyError(f"only {len(over_)} places along the {side_} LEX's outer edge over the wing")
			yield result("shape.lex", f"{side_} LEX's outer edge beside the flap standing over the wing, the most", 0.0, max(0.0, float(over_.max())), 0.1, "in")
		# where the photos end it: inboard of the walkway's corner its last
		# station at each buttline on the edge's run in to its square end
		for fs, b in edge["inboard"]:
			j = int(round((b - 0.5 - across[0]) / 0.25))
			last = np.nonzero(on[j])[0]
			yield result("layout.lex", f"LEX's aft edge at BL {b - 0.5:g} (the joint on the fuselage's shoulder)", float(np.interp(b - 0.5, *zip(*sorted([(q, f) for f, q in edge["inboard"]])))), float(fine[last[-1]]) if len(last) else math.nan, 0.75, "FS in")
		# across its top behind the junction, short of where the aft edge comes
		# in over the wing root's crest (FS 447), no groove or ridge 2 in
		# either side of a buttline beyond its own fall over the crest: settled
		# into the root's hidden fall inboard of the crest and lifted back out,
		# it dipped 1.2 in at BL 40-41 and stood 1.0 in up at BL 42.5-43
		over = np.arange(412.0, 447.0, 1.0)
		across_ = np.arange(32.0, 50.01, 0.5)
		h = heights(jet.points(["lex_right"]).reshape(-1, 3, 3), over, across_)
		bend = h[4:-4] - (h[:-8] + h[8:]) / 2
		if np.isfinite(bend).sum() < 200:
			raise KeyError(f"only {int(np.isfinite(bend).sum())} places across the LEX's top behind the junction")
		yield result("shape.lex", "LEX's top behind the junction, FS 412-446: its deepest groove 2 in either side of a buttline", 0.0, float(-np.nanmin(bend)), 0.7)
		yield result("shape.lex", "LEX's top behind the junction, FS 412-446: its highest ridge 2 in either side of a buttline", 0.0, float(np.nanmax(bend)), 0.5)
		# and behind it the fuselage's shoulder runs on level, not still rising
		# to the deck's height (a dip along the LEX's end), read on the top as
		# seen: the skin under the LEX's end is culled where the LEX covers it
		# (FS 450.25-451.25 at BL 30 once the loft's columns moved, #298), and
		# read alone it gave the belly there
		shoulder = jet.points(["fuselage", "lex_right"]).reshape(-1, 3, 3)
		run = heights(shoulder, np.array([450.75, 452.75, 454.75, 456.75]), np.array([30.0, 32.0, 34.0, 36.0]))
		yield result("shape.lex", "fuselage's shoulder rising behind the LEX's end, FS 450.75-456.75 over BL 30-36, the most", 0.0, float((run.max(1) - run[:, 0]).max()), 0.2)
		# the inner wing's root ends at BL 39.9: the LEX beside it, and behind
		# the LEX the fuselage's shoulder, covers it (the wing read half an
		# inch out, clear of its root's edge)
		cells = np.array([39.5, 40.5])
		over = np.fmax(heights(jet.points(["lex_right"]).reshape(-1, 3, 3), stations, cells)[0], heights(jet.points(["fuselage"]).reshape(-1, 3, 3), stations, cells)[0])
		wing = heights(jet.points(["wing_inner_right"]).reshape(-1, 3, 3), stations, cells)[1]
		span = (stations > junction) & np.isfinite(wing)
		bare = np.where(span & np.isfinite(over), wing - over, np.where(span, np.inf, -np.inf))
		yield result("shape.lex", "wing's root end standing above the LEX or the fuselage beside it, the most", 0.0, max(float(bare.max()), 0.0), 0.05)
		# no hollow under the LEX: the inner wing's leading edge inboard of the
		# junction, every inch over BL 40-54, lies inside the LEX, the fuselage,
		# the inlet and the splitter (a ray each way along each axis meets one),
		# and a ray aft from FS 300 between the body and the LEX's edge, WL
		# 112-124, meets the LEX (or the splitter under it) first, not the
		# fuselage or the wing through a cavity
		front = []
		for bl in np.arange(40.5, 54.5, 1.0):
			q = jet.cut(["wing_inner_right"], [400, 100, bl], [0, 0, 1])
			if len(q):
				front.append(q[np.argmin(q[:, 0])])
		if len(front) < 14:
			raise KeyError("the inner wing's leading edge over BL 40-54")
		shell = jet.points(["lex_right", "fuselage", "inlet_right", "splitter_right"]).reshape(-1, 3, 3)
		yield result("shape.lex", "inner wing's leading edge points over BL 40-54 not enclosed by the LEX, fuselage, inlet and splitter", 0, int((~enclosed(np.array(front), shell)).sum()), 0, "points")
		names = sorted(jet.parts())
		every = [jet.points([n]).reshape(-1, 3, 3) for n in names]
		owner = np.concatenate([np.full(len(t), k) for k, t in enumerate(every)])
		every = np.concatenate(every)
		# those under the LEX's top at the junction, half an inch down (a ray
		# over it runs on above the wing to the fins)
		section = jet.cut(["lex_right"], [junction, 100, 0], [1, 0, 0]).reshape(-1, 2, 3)

		def lid(b):
			a, c = section[:, 0], section[:, 1]
			across = (a[:, 2] - b) * (c[:, 2] - b) <= 0
			f = (b - a[across, 2]) / np.where(c[across, 2] != a[across, 2], c[across, 2] - a[across, 2], 1)
			return float((a[across, 1] + f * (c[across, 1] - a[across, 1])).max(initial=-np.inf))
		rays = np.array([[300.0, w, b] for w in np.arange(112.0, 124.5, 1.0) for b in np.arange(25.0, 52.5, 1.0) if w <= lid(b) - 0.5])
		if not len(rays):
			raise ValueError("no LEX over the rays")
		# the triangles their path can cross
		path = (every[:, :, 0].max(1) >= 300.0) & (every[:, :, 1].max(1) >= 112.0) & (every[:, :, 1].min(1) <= 124.0) & (every[:, :, 2].max(1) >= 25.0) & (every[:, :, 2].min(1) <= 52.0)
		index, _ = hits(every[path], rays, np.array([1.0, 0.0, 0.0]))
		owner = owner[path]
		# the position lamp's lens lies on the LEX's top near its edge, where a
		# ray kept half an inch under the top at the junction can skim the top
		wrong = [names[owner[k]] for k in index if k >= 0 and not (names[owner[k]].startswith(("lex_", "lamp_position_lex_")) or names[owner[k]] == "splitter_right")]
		yield result("shape.lex", f"rays aft under the LEX, WL 112-124, BL 25-52, meeting another part first, of {len(rays)}" + (f" ({', '.join(sorted(set(wrong)))})" if wrong else ""), 0, len(wrong), 0, "rays")

	yield from guard("shape.lex", "LEX blend", blend)

	# Wing planform, thickness, dihedral
	w = F["wing"]
	semispan = value(F["reference"]["span"]) * 12 / 2
	root, tip = value(w["root"]), value(w["tip"])
	taper = tip / root
	sweep = leading_sweep(value(w["sweep"]), value(w["aspect"]), taper)
	mean = (semispan / 3) * (1 + 2 * taper) / (1 + taper)
	leading = value(F["reference"]["leading"]) - mean * math.tan(math.radians(sweep))

	def wing():
		names = [n.format(s="right") for n in WING]
		samples = {}
		for b in (60, 80, 100, 130, 160, 180, 200, 220):
			q = jet.cut(names, [400, 100, b], [0, 0, 1])
			front, back = q[np.argmin(q[:, 0])], q[np.argmax(q[:, 0])]
			samples[b] = (front, back)
			yield result("wing.root", f"BL {b} leading edge", leading + b * math.tan(math.radians(sweep)), front[0], 0.5, "FS in")
			yield result("wing.tip", f"BL {b} chord", root + (tip - root) * b / semispan, back[0] - front[0], 0.5)
		# chord plane falls outboard with the anhedral
		a, b = samples[80][0], samples[220][0]
		yield result("layout.wing", "leading edge's slope, BL 80 to 220", F["layout"]["wing"]["dihedral"], math.degrees(math.atan((b[1] - a[1]) / 140)), 0.2, "deg")
		plane = F["layout"]["wing"]
		q = jet.cut(names, [400, 100, plane["buttline"]], [0, 0, 1])
		front, back = q[np.argmin(q[:, 0])], q[np.argmax(q[:, 0])]
		yield result("layout.wing", f"chord plane at BL {plane['buttline']}", plane["value"], (front[1] + back[1]) / 2, 0.5, "WL in")
		# thickness: cr3608's stations (wing station taken as buttline), the
		# airfoil's own, off its lower half (thickness())
		for fact, station, expected in (("wing.airfoil.root", 56.876, value(w["airfoil"]["root"])), ("wing.airfoil.middle", 145.39, value(w["airfoil"]["middle"])),
				("wing.airfoil.tip", semispan - 1, value(w["airfoil"]["tip"]))):
			share, where = thickness(jet.cut(names, [400, 100, station], [0, 0, 1]))
			yield result(fact, f"BL {station:.1f} thickness", expected, 100 * share, 0.15, "% chord")
			if fact == "wing.airfoil.middle":
				yield result("airfoils", "NACA 65A's thickest point", 0.40, where, 0.06, "of chord")
		fold = jet.hinge("wing_right")
		yield result("wing.fold", "fold line", value(w["fold"]), fold[2], 0.3, "BL in")
		# the fold's hinge along the upper skin's peak over the fold line, so the
		# outer panel's root face swings up clear of the inner panel's
		skin = jet.cut(["wing_inner_right"], [400, 100, value(w["fold"]) - 0.1], [0, 0, 1])
		yield result("wing.fold", "fold hinge's height, the inner panel's upper skin's peak at the fold line", skin[:, 1].max(), fold[1], 0.1, "WL in")
		yield result("wing.span", "wingtip at the launcher rail (a sketch, so loosely)", value(w["span"]), jet.points(names)[:, 2].max(), 3.0, "BL in")
		inner = jet.points(["flap_leading_inner_right"])
		end = inner[inner[:, 2] < inner[:, 2].min() + 0.2]
		yield result("wing.junction", "inboard leading-edge flap's inner end (the LEX-wing junction)", value(w["junction"]),
			end[:, 0].min(), 1.0, "FS in")
		# the reference planform: area, mean chord and its leading edge, from the cuts
		bs = np.linspace(60, semispan - 0.5, 40)
		chords, fronts = [], []
		for b in bs:
			q = jet.cut(names, [400, 100, b], [0, 0, 1])
			chords.append(q[:, 0].max() - q[:, 0].min())
			fronts.append(q[:, 0].min())
		c0, c1 = np.polyfit(bs, chords, 1)[::-1]
		f0, f1 = np.polyfit(bs, fronts, 1)[::-1]
		yield result("reference.area", "trapezoidal wing area, to the centreline", value(F["reference"]["area"]), 2 * (c0 + (c0 + c1 * semispan)) / 2 * semispan / 144, 4, "ft2")
		lam = (c0 + c1 * semispan) / c0
		mac = c0 * (2 / 3) * (1 + lam + lam * lam) / (1 + lam)
		ymac = (semispan / 3) * (1 + 2 * lam) / (1 + lam)
		yield result("reference.chord", "mean aerodynamic chord", value(F["reference"]["chord"]) * 12, mac, 1.0)
		yield result("reference.leading", "mean chord's leading edge", value(F["reference"]["leading"]), f0 + f1 * ymac, 0.5, "FS in")
		yield result("reference.span", "reference span (wingtip to wingtip)", value(F["reference"]["span"]) * 12, 2 * jet.points(names)[:, 2].max(), 1.0)
		yield result("wing.sweep", "quarter-chord sweep", value(w["sweep"]), math.degrees(math.atan(f1 + 0.25 * c1)), 0.2, "deg")
		# the flap's and aileron's fronts, as shares of the wing's chord half-way
		# along each, against the hinge line the photos from below show
		# (layout.hinge, both built on it), and the leading-edge flaps' backs
		# against the line the photos from above show (layout.hinge leading).
		# The surfaces' areas (wing.areas) are not built
		hinge = value(F["layout"]["hinge"])
		backs = value(F["layout"]["hinge"]["leading"])
		lefs = F["layout"]["surfaces"]["lef"]
		for part, reach_, want, edge in (("flap_trailing", F["layout"]["surfaces"]["tef"], hinge, np.min), ("aileron", F["layout"]["surfaces"]["aileron"], hinge, np.min),
				("flap_leading_inner", lefs["inner"], backs, np.max), ("flap_leading_outer", lefs["outer"], backs, np.max)):
			b = (reach_[0] + reach_[1]) / 2
			chord = jet.cut([n.format(s="right") for n in WING], [0, 0, b], [0, 0, 1])
			at_ = edge(jet.cut([f"{part}_right"], [0, 0, b], [0, 0, 1])[:, 0])
			label = f"{part.split('_')[0]}'s front" if edge is np.min else f"{part.replace('flap_leading_', '')} leading-edge flap's back"
			yield result("layout.hinge", f"{label} at BL {b:.0f}, share of the chord", want, (at_ - chord[:, 0].min()) / np.ptp(chord[:, 0]), 0.003, "of chord")
		# each inboard leading-edge flap's share of the flaps' total, as the
		# spans set it with both on the one line
		lef = lambda names: sum(verify.area(jet.tris([n]), FRAME.axes @ [0, 1, 0]) / 2 for n in names)
		total = lef([f"flap_leading_{p}_{s}" for p in ("inner", "outer") for s in ("left", "right")])
		yield result("wing.lef", "each inboard leading-edge flap's share of the total", value(w["lef"]), lef(["flap_leading_inner_right"]) / total, 0.01, "of total")

	yield from guard("wing", "wing", wing)

	# The inner wing's upper skin near the root and the LEX's aft edge where
	# the photos put them (layout.wing root, layout.lex aft): at each
	# triangulated point the skin's top over its station and buttline
	# (skin_top()), within the point's uncertainty, and along each buttline
	# the LEX reaches between the edge's inner end and the flap's inner end,
	# the station where the LEX ends
	def root():
		r = F["layout"]["wing"]["root"]
		skin = jet.points(["fuselage", "lex_right", "wing_inner_right", "flap_leading_inner_right", "flap_trailing_right"]).reshape(-1, 3, 3)
		fitted = []
		for label, key in (("the FS 433 joint on the LEX's top", "front"), ("the spar joint", "spar"), ("the flap's gap", "hinge")):
			for fs, wl, bl in r[key]:
				top = skin_top(skin, fs, bl)
				if top is None:
					raise KeyError(f"no skin over FS {fs}, BL {bl}")
				yield result("layout.wing", f"root's upper skin at {label}, BL {bl:g}", wl, top, r["uncertainty"][key], "WL in")
				if key != "front":
					fitted.append(abs(top - wl))
		# the lift is fitted through these points (build.py rooted()), and
		# the pieces draw the lines through (Surface.lines), so the skin
		# passes through them but for the facets between its rings, 2 in
		# apart near the root (0.07 in at BL 57); drawn across the spar line
		# between the chord's stations at 55 and 60%, it stood 0.15 in under
		# it (the FS 433 joint's line lies under the LEX's top)
		yield result("layout.wing", "root's upper skin at the spar joint's and flap gap's points it is fitted through, the most", 0.0, max(fitted), 0.1, "in")
		a = F["layout"]["lex"]["aft"]
		inner, reach = min(p[2] for p in a["points"]), F["layout"]["surfaces"]["lef"]["inner"][0]
		for fs, wl, bl in a["points"]:
			top = skin_top(skin, fs, bl)
			if top is None:
				raise KeyError(f"no skin over FS {fs}, BL {bl}")
			yield result("layout.lex", f"skin's top at the LEX's aft edge, BL {bl:g}", wl, top, a["uncertainty"]["waterline"], "WL in")
			if inner < bl < reach:
				q = jet.cut(["lex_right"], [0, 0, bl], [0, 0, 1])
				if not len(q):
					raise KeyError(f"no LEX at BL {bl}")
				yield result("layout.lex", f"LEX's aft edge at BL {bl:g}, its station", fs, q[:, 0].max(), a["uncertainty"]["station"], "FS in")

	yield from guard("layout.wing", "root's upper skin", root)

	# The bend under load (layout.flex): the tips rise as the facts say at 1 g,
	# along the span as the ground test bent, nothing inboard of the junction
	# moves, and the outer panel and the hinged surfaces stay on the bent wing:
	# closely at 1 g, and within the limit load's slip at 7.5 g (a shape key
	# moves in a straight line and cannot follow a bend joint's turn to second
	# order, so the long flaps' ends slide along their seams by about the
	# square of the turn: 0.2 in at 7.5 g with a 2.1 in rise, 1.1 in with 5 in)
	def flex():
		f = F["layout"]["flex"]
		for side in ("left", "right"):
			outer, inner = f"wing_outer_{side}", f"wing_inner_{side}"
			rest, one = jet.points([outer]), jet.points([outer], {"load": 1})
			tip = np.abs(rest[:, 2]) >= np.abs(rest[:, 2]).max() - 0.5
			yield result("layout.flex", f"{side} wingtip's rise at 1 g", f["rise"], (one - rest)[tip, 1].mean(), 0.1)
			# the bend's shape along the span, against the ground test's
			both = jet.points([inner, outer]); lifted = jet.points([inner, outer], {"load": 1})
			rise = (one - rest)[tip, 1].mean()
			# (each streamwise section moves whole, so the rise is a function of the buttline)
			buttlines, rises = np.abs(both[:, 2]), (lifted - both)[:, 1]
			order = np.argsort(buttlines)
			for station, share in f["shape"]:
				if not buttlines.min() <= station <= buttlines.max():
					raise KeyError(f"not built: the {side} wing at BL {station}")
				yield result("layout.flex", f"{side} wing's rise at BL {station}, as a share of the tip's", share, np.interp(station, buttlines[order], rises[order]) / rise, 0.07, "of the tip's")
			# each bend joint turns its part, with the bend joints above it, by the
			# wing's own slope at its buttline: the hinge lines follow the bend.
			# The mesh's slope is its ring segment's (rings about 20 in apart),
			# within 1 mrad of the bend's; a turn left out misses by all of it
			# (7.5 mrad and up, 2.6 for one riding the fold's)
			def slope(bl):
				return slope_at(buttlines[order], rises[order], bl)

			posed = verify.pose(jet.joints, {"load": 1})
			carriers = sorted(n for n in jet.joints if n.startswith("flex_") and n.endswith(f"_{side}"))
			if not carriers:
				raise KeyError(f"not built: the {side} wing's bend joints")
			for name in carriers:
				turn, i = 0.0, jet.model.index[name]
				while i is not None:
					node = jet.model.nodes[i]["name"]
					if jet.joints.get(node, {}).get("motion") == "bend":
						turn += posed[node][2][0]
					i = jet.model.nodes[i]["parent"]
				yield result("layout.flex", f"{name}'s turn at 1 g, the wing's slope at its buttline", slope(abs(jet.hinge(name)[2])) * 1000, turn * 1000, 1.5, "mrad")
				# and its hinge point rises with the wing there
				origin = FRAME.source(jet.model.worlds(posed)[jet.model.index[name]][:3, 3][None])[0]
				bl = abs(jet.hinge(name)[2])
				yield result("layout.flex", f"{name}'s point's rise at 1 g, the wing's at its buttline", np.interp(bl, buttlines[order], rises[order]), origin[1] - jet.hinge(name)[1], 0.05)
			still = np.abs(jet.points([inner])[:, 2]) <= f["root"]
			if not still.any():
				raise KeyError(f"not built: {inner} inboard of the junction")
			yield result("layout.flex", f"{side} wing inboard of the junction moving at 7.5 g", 0.0, np.abs(jet.points([inner], {"load": 7.5}) - jet.points([inner]))[still].max(), 0.01)
			for a, b in ((inner, outer), (inner, f"flap_trailing_{side}"), (inner, f"flap_leading_inner_{side}"), (outer, f"aileron_{side}"), (outer, f"flap_leading_outer_{side}")):
				A, B = jet.points([a]), jet.points([b])
				near = np.linalg.norm(A[:, None] - B[None], axis=2) < 0.01
				i, j = np.nonzero(near)
				if not len(i):
					raise KeyError(f"not built: a seam between {a} and {b}")
				for load, tolerance in ((1, 0.01), (7.5, 0.3)):
					gap = np.linalg.norm(jet.points([a], {"load": load})[i] - jet.points([b], {"load": load})[j], axis=1).max()
					yield result("layout.flex", f"{b} on {a}'s seam at {load} g", 0.0, gap, tolerance)

	yield from guard("layout.flex", "wing flex", flex)

	# Stabilator
	s_ = F["stabilator"]

	def stabilator():
		p = jet.points(["stabilator_left", "stabilator_right"])
		yield result("stabilator.span", "tip to tip", value(s_["span"]) * 12, p[:, 2].max() - p[:, 2].min(), 0.5)
		r = jet.points(["stabilator_right"])
		yield result("stabilator.exposed", "exposed panels' span", value(s_["exposed"]) * 12, 2 * (r[:, 2].max() - r[:, 2].min()), 1.0)
		inner, outer = r[:, 2].min(), r[:, 2].max()
		rc, tc = value(s_["root"]), value(s_["tip"])
		exposed = outer - inner
		aspect = (value(s_["exposed"]) * 12) ** 2 / (value(s_["area"]) * 144)
		lsweep = leading_sweep(value(s_["sweep"]), aspect, tc / rc)
		# the trailing corner's round (layout.stabilator_corner): the angle the
		# cited planform's tip and trailing edge include, and the station out
		# where the round leaves the trailing edge
		radius = value(F["layout"]["stabilator_corner"])
		run = exposed * math.tan(math.radians(lsweep)) + tc - rc
		included = math.pi / 2 - math.atan2(run, exposed)
		begins = outer - radius / math.tan(included / 2) * math.sin(included)
		samples = {}
		for f in (0.03, 0.5, 0.75, 0.97):
			b = inner + exposed * f
			q = jet.cut(["stabilator_right"], [600, 100, b], [0, 0, 1])
			samples[f] = q
			chord = q[:, 0].max() - q[:, 0].min()
			if b < begins:
				# a chord on the round is the round's, checked below
				yield result("stabilator.root" if f < 0.5 else "stabilator.tip", f"chord {f:.0%} out", rc + (tc - rc) * f, chord, 0.6)
		a, b = samples[0.03], samples[0.97]
		slope = (b[:, 0].min() - a[:, 0].min()) / (exposed * 0.94)
		yield result("stabilator.sweep", "leading-edge sweep (from the quarter-chord's)", lsweep, math.degrees(math.atan(slope)), 0.3, "deg")
		fa, fb = a[np.argmin(a[:, 0])], b[np.argmin(b[:, 0])]
		yield result("stabilator.dihedral", "leading edge's slope", value(s_["dihedral"]), math.degrees(math.atan((fb[1] - fa[1]) / (fb[2] - fa[2]))), 0.2, "deg")
		# cr201687's area is the theoretical planform's, with sharp corners: less
		# the two trailing corners' rounds, each the corner's sliver between the
		# round and the tip and trailing edge
		sliver = radius * radius * (1 / math.tan(included / 2) - (math.pi - included) / 2)
		area = sum(verify.area(jet.tris([f"stabilator_{s}"]), FRAME.axes @ [0, 1, 0]) / 2 for s in ("left", "right")) / 0.0254 ** 2 / 144
		yield result("stabilator.area", "exposed area, both sides, less the corners' rounds", value(s_["area"]) - 2 * sliver / 144, area, 0.3, "ft2")
		for f, key in ((0.03, "root"), (0.97, "tip")):
			q = samples[f]
			chord = q[:, 0].max() - q[:, 0].min()
			yield result("stabilator.airfoil", f"{key} thickness", value(s_["airfoil"])[key], 100 * (q[:, 1].max() - q[:, 1].min()) / chord, 0.4, "% chord")
		place = F["layout"]["stabilator"]
		front = a[:, 0].min() - (b[:, 0].min() - a[:, 0].min()) * 0.03 / 0.94
		yield result("layout.stabilator", "exposed root's leading edge", place["value"], front, 1.5, "FS in")
		yield result("layout.stabilator", "exposed root", place["buttline"], inner, 0.5, "BL in")
		yield result("layout.stabilator", "exposed root's leading edge height", place["waterline"], fa[1] - 0.03 * (fb[1] - fa[1]) / 0.94, 0.3, "WL in")
		# The tip's trailing corner rounded to layout.stabilator_corner, tangent to
		# the tip and the trailing edge: the trailing edge's line measured clear of
		# the round (3% and 70% out), and the outline at the tip and half-way
		# round the corner where a circle of that radius puts it
		clear = {}
		for f in (0.03, 0.7):
			b = inner + exposed * f
			clear[b] = jet.cut(["stabilator_right"], [600, 100, b], [0, 0, 1])[:, 0].max()
		(b0, t0), (b1, t1) = clear.items()
		slope = (t1 - t0) / (b1 - b0)
		cos = 1 / math.sqrt(1 + slope * slope)
		middle = outer - radius
		behind = t0 + slope * (middle - b0) - radius / cos
		for b, where in ((outer - 0.3, "at the tip"), (outer - radius * 0.5, "half-way round")):
			edge = jet.cut(["stabilator_right"], [600, 100, b], [0, 0, 1])[:, 0].max()
			yield result("layout.stabilator_corner", f"trailing corner's round, {where}", behind + math.sqrt(radius * radius - (b - middle) ** 2), edge, 0.4, "FS in")

	yield from guard("stabilator", "stabilator", stabilator)

	# Fins
	f_ = F["fin"]

	def fin():
		cant = math.radians(value(f_["cant"]))
		span = np.array([0, math.cos(cant), math.sin(cant)])   # (station, waterline, buttline), right fin
		p = jet.points(["fin_right", "rudder_right"])
		h = p @ span
		yield result("fin.top", "fin tip", value(f_["top"]), p[:, 1].max(), 0.5, "WL in")
		rc, tc, trim = value(f_["root"]), value(f_["tip"]), F["layout"]["fin"]["trim"]["value"]
		low, high = h.min(), h.max()
		sections = {}
		for frac in (0.03, 0.97):
			d = low + (high - low) * frac
			q = jet.cut(["fin_right", "rudder_right"], [0, 0, 0] + span * d, span)
			sections[frac] = q
			yield result("fin.root" if frac < 0.5 else "fin.tip", f"chord {frac:.0%} up, ahead of the cited one's end by its trim", rc + (tc - rc) * frac - trim, q[:, 0].max() - q[:, 0].min(), 0.6)
		a, b = sections[0.03], sections[0.97]
		# the leading edge's ends: the foremost point of the root's and the tip's lowest and highest inch
		root_end = p[p[:, 1] < p[:, 1].min() + 1.0]
		tip_end = p[p[:, 1] > p[:, 1].max() - 1.0]
		ends = root_end[np.argmin(root_end[:, 0])], tip_end[np.argmin(tip_end[:, 0])]
		yield result("fin.height", "height along its span (leading edge, root to tip)", value(f_["height"]), (ends[1] - ends[0]) @ span, 0.5)
		lsweep = math.degrees(math.atan(math.tan(math.radians(value(f_["sweep"]))) + 0.25 * (rc - tc) / value(f_["height"])))
		measured = math.degrees(math.atan((b[:, 0].min() - a[:, 0].min()) / ((high - low) * 0.94)))
		yield result("fin.sweep", "leading-edge sweep (from the quarter-chord's)", lsweep, measured, 0.3, "deg")
		top, bottom = b[np.argmin(b[:, 0])], a[np.argmin(a[:, 0])]
		lean = math.degrees(math.atan2(top[2] - bottom[2], top[1] - bottom[1]))
		yield result("fin.cant", "outboard lean", value(f_["cant"]), lean, 0.3, "deg")
		# toe: the root chord's heading in plan, + with the leading edge outboard
		front, back = a[np.argmin(a[:, 0])], a[np.argmax(a[:, 0])]
		yield result("fin.toe", "toe out (leading edge outboard)", value(f_["toe"]), math.degrees(math.atan2(front[2] - back[2], back[0] - front[0])), 0.2, "deg")
		normal = FRAME.axes @ np.cross([1.0, 0, 0], span)
		area = sum(verify.area(jet.tris([f"fin_{s}", f"rudder_{s}"]), normal * ([1, 1, -1] if s == "left" else 1)) / 2 for s in ("left", "right")) / 0.0254 ** 2 / 144
		yield result("fin.area", "area, both fins, less the trim along their trailing edges", value(f_["area"]) - 2 * trim * value(f_["height"]) / 144, area, 2.0, "ft2")
		for frac, key in ((0.03, "root"), (0.97, "tip")):
			q = sections[frac]
			chord = q[:, 0].max() - q[:, 0].min()
			across = np.cross(span, [1, 0, 0])
			yield result("fin.airfoil", f"{key} thickness", value(f_["airfoil"])[key], 100 * ((q @ across).max() - (q @ across).min()) / chord, 0.4, "% chord")
		place = F["layout"]["fin"]
		run = (top[0] - bottom[0]) / 0.94
		yield result("layout.fin", "tip leading edge", place["tip"]["station"], top[0] + run * 0.03, 1.0, "FS in")
		yield result("layout.fin", "root leading edge", place["root"]["station"], bottom[0] - run * 0.03, 1.5, "FS in")
		# the fairing along the right fin's root, outboard: where its upper edge
		# meets the leading edge, its upper edge's height and its foot's
		# buttline at the photos' stations, its front, its upper edge's step
		# off the fin's face, and how far its foot stands outboard of the
		# face carried down (the views from behind)
		fair = place["fairing"]
		q = jet.points(["fin_fairing_right"])
		peak = q[np.argmax(q[:, 1])]
		front_top = fair["top"][0]
		yield result("layout.fin", "fairing's upper edge meeting the leading edge", front_top[0], peak[0], 1.5, "FS in")
		yield result("layout.fin", "fairing's upper edge meeting the leading edge", front_top[1], peak[1], 1.0, "WL in")
		yield result("layout.fin", "fairing's front", fair["foot"][0][0], q[:, 0].min(), 1.5, "FS in")
		for station, waterline in fair["top"][1:]:
			c = jet.cut(["fin_fairing_right"], [station, 0, 0], [1, 0, 0])
			if not len(c):
				raise KeyError(f"no fin_fairing_right at FS {station}")
			yield result("layout.fin", f"fairing's upper edge at FS {station:.0f}", waterline, c[:, 1].max(), 1.0, "WL in")
		for station, buttline in fair["foot"][1:]:
			c = jet.cut(["fin_fairing_right"], [min(station, fair["top"][-1][0] - 0.5), 0, 0], [1, 0, 0])
			if not len(c):
				raise KeyError(f"no fin_fairing_right at FS {station}")
			low = c[c[:, 1] < c[:, 1].min() + 1.0]
			yield result("layout.fin", f"fairing's foot at FS {station:.0f}", buttline, low[:, 2].max(), 1.0, "BL in")
		station, waterline = fair["top"][2]
		c = jet.cut(["fin_fairing_right"], [station, 0, 0], [1, 0, 0])
		f = jet.cut(["fin_right"], [station, 0, 0], [1, 0, 0])

		def face(wl):
			# the outermost buttline where the fin's cut (segments, point pairs) crosses WL wl
			a, b = f[0::2], f[1::2]
			hit = (a[:, 1] - wl) * (b[:, 1] - wl) < 0
			if not hit.any():
				raise KeyError(f"no fin_right face at FS {station}, WL {wl}")
			t = (wl - a[hit, 1]) / (b[hit, 1] - a[hit, 1])
			return float((a[hit, 2] + (b[hit, 2] - a[hit, 2]) * t).max())

		edge = c[c[:, 1] > c[:, 1].max() - 0.3]
		yield result("layout.fin", f"fairing's upper edge's step off the fin's face at FS {station:.0f}", fair["step"], edge[:, 2].max() - face(c[:, 1].max() - 0.15), 0.3, "in")
		w0, w1 = waterline + 5.0, waterline + 15.0
		low = c[c[:, 1] < c[:, 1].min() + 1.0]
		foot = low[np.argmax(low[:, 2])]
		carried = face(w0) + (face(w1) - face(w0)) * (foot[1] - w0) / (w1 - w0)
		yield result("layout.fin", f"fairing's foot outboard of the fin's face carried down, FS {station:.0f}", fair["standoff"], foot[2] - carried, 0.75, "in")
	yield from guard("fin", "fins", fin)

	# The plate behind the fin's root fairing (layout.fin fairing aft): its
	# upper edge's height where the photos cast it, short of its end on the
	# hinge line, and the seam step in from the band where the band ends
	def plate():
		fair = F["layout"]["fin"]["fairing"]
		q = jet.points(["fin_fairing_right"])
		end = q[:, 0].max()
		for station, waterline in fair["aft"]["top"]:
			c = jet.cut(["fin_fairing_right"], [min(station, end - 0.3), 0, 0], [1, 0, 0])
			if not len(c):
				raise KeyError(f"no fin_fairing_right at FS {station}")
			yield result("layout.fin", f"fairing's plate's upper edge at FS {station:.0f}", waterline, c[:, 1].max(), 1.0, "WL in")
		band = fair["top"][-1][0]

		def edge(station):
			# the upper edge's outermost buttline, its top 0.3 in
			c = jet.cut(["fin_fairing_right"], [station, 0, 0], [1, 0, 0])
			if not len(c):
				raise KeyError(f"no fin_fairing_right at FS {station}")
			return float(c[c[:, 1] > c[:, 1].max() - 0.3][:, 2].max())

		yield result("layout.fin", "fairing's seam step in from the band to the plate", fair["aft"]["seam"], edge(band - 0.1) - edge(band + 0.1), 0.1, "in")
		# its foot on the fin root's line the photos cast, where it turns in
		# behind the band and along the fin; or, where the fin's own face
		# stands further out at the skin than that line, the plate's
		# thickness off the face
		section = lambda part, station: jet.cut([part], [station, 0, 0], [1, 0, 0])
		for station, buttline in fair["aft"]["foot"]:
			if not band + 0.2 < station < end - 0.2:
				continue
			plate_, *fin_ = (section(part, station) for part in ("fin_fairing_right", "fin_right", "fin_root_right"))
			if not len(plate_):
				raise KeyError(f"no fin_fairing_right at FS {station}")
			yield result("layout.fin", f"fairing's plate's foot at FS {station:g}", *footed(plate_, np.concatenate(fin_), buttline, fair["aft"]["step"]), 0.3, "BL in")

		# it lies on the fin and the fin's root from its upper edge down to the
		# skin, nowhere sunk into them: the least it stands off them, a height
		# where it is not there counting as none
		stands = []
		for station in np.arange(band + 1.25, end - 0.3, 1.5):
			top = jet.cut(["fin_fairing_right"], [station, 0, 0], [1, 0, 0])[:, 1].max()
			skin = jet.cut(["fin_root_right"], [station, 0, 0], [1, 0, 0])[:, 1].min()
			for height in np.arange(skin + 0.6, top - 0.2, 0.5):
				behind = max(outermost(section(part, station), height) for part in ("fin_right", "fin_root_right"))
				if math.isfinite(behind):
					stands.append(max(outermost(section("fin_fairing_right", station), height), behind) - behind)
		yield result("layout.fin", "fairing's plate's least stand off the fin and its root, down to the skin", fair["aft"]["step"], min(stands) if stands else math.nan, 0.06, "in")

	yield from guard("layout.fin", "fin's fairing's plate", plate)

	# The rudder's outline (layout.rudder), the right one's, in the fin's own
	# frame: each point's span from the root chord and its share of the chord
	# there, the toed chord and the swept leading edge solved out
	def rudder():
		r = F["layout"]["rudder"]
		cant, toe = math.radians(value(f_["cant"])), math.radians(value(f_["toe"]))
		rc, tc, height, trim = value(f_["root"]), value(f_["tip"]), value(f_["height"]), F["layout"]["fin"]["trim"]["value"]
		span = np.array([0.0, math.cos(cant), math.sin(cant)])
		chordwise = np.array([math.cos(toe), 0.0, -math.sin(toe)])
		sweep = math.tan(math.radians(value(f_["sweep"]))) + 0.25 * (rc - tc) / height
		basis = np.stack([span + np.array([1.0, 0.0, 0.0]) * sweep, chordwise, np.cross(span, chordwise)], 1)
		root = F["layout"]["fin"]["root"]
		points = jet.points(["rudder_right"])
		u, w, _ = np.linalg.solve(basis, (points - np.array([root["station"], root["waterline"], root["buttline"]])).T)
		x = w / (rc + (tc - rc) * u / height - trim)
		yield result("layout.rudder", "rudder's top, of the fin's span", r["span"][1], u.max() / height, 0.005, "of the span")
		yield result("layout.rudder", "rudder's lower edge, of the fin's span", r["span"][0], u.min() / height, 0.005, "of the span")
		# its front at each of its rings, bottom to top
		rings = np.round(u, 1)
		fronts = [float(x[rings == level].min()) for level in np.unique(rings)]
		yield result("layout.rudder", f"rudder's hinge line at each of its {len(fronts)} rings, the furthest off, of the fin's chord", r["hinge"], max(fronts, key=lambda v: abs(v - r["hinge"])), 0.01, "of the chord")
		yield result("layout.rudder", "rudder's trailing edge, of the fin's chord", 1.0, float(x.max()), 0.005, "of the chord")
		low = points[points[:, 1] < points[:, 1].min() + 0.6]
		corner = low[low[:, 0] < low[:, 0].min() + 0.6].mean(0)
		yield result("layout.rudder", "rudder's lower leading corner", r["corner"][0], corner[0], 1.5, "FS in")
		yield result("layout.rudder", "rudder's lower leading corner", r["corner"][1], corner[1], 1.0, "WL in")

	yield from guard("layout.rudder", "rudders", rudder)

	# Engine, nozzles, inlets
	e_ = F["engine"]

	def engine():
		n = jet.points(sorted(n for n in jet.parts() if n.startswith("nozzle_right_petal_")))
		exit_ = n[n[:, 0] > n[:, 0].max() - 0.5]
		centre = (exit_[:, 2].max() + exit_[:, 2].min()) / 2
		at = n[:, 0].max()
		expected = value(e_["buttline"]) * 12 - (at - value(F["reference"]["station"])) * math.tan(math.radians(value(e_["angle"])))
		yield result("engine.buttline", "nozzle exit's centre on the engine axis", expected, centre, 0.5, "BL in")
		start = n[n[:, 0] < n[:, 0].min() + 0.5]
		slope = math.degrees(math.atan(((start[:, 2].max() + start[:, 2].min()) / 2 - centre) / (at - n[:, 0].min())))
		yield result("engine.angle", "nozzle axis converging aft", value(e_["angle"]), slope, 0.5, "deg")
		# 4 in behind the raked lip's aftmost point, where the cut crosses the duct whole
		lip = max(p[0] for p in F["layout"]["inlet"]["lip"].values())
		q = jet.cut(["inlet_right"], [lip + 4, 100, 0], [1, 0, 0])
		inner = min((l for l in loops(q[:, 1:].reshape(-1, 2, 2)) if len(l) > 8), key=shoelace)
		a = shoelace(inner)
		perimeter = np.linalg.norm(np.diff(inner, axis=0), axis=1).sum()
		yield result("engine.inlet", "inlet duct's hydraulic diameter, 4 in in", value(e_["inlet"]), 4 * a / perimeter, 1.0)
		# its end: the engine face's disc, its rim the duct's last ring, on the
		# engine's axis, and the duct's section a tenth of an inch ahead of it
		# (round the hub's foot, the larger loop)
		duct = jet.points(["inlet_right"])
		face = float(duct[:, 0].max())
		rim = duct[duct[:, 0] > face - 0.05]
		yield result("engine.face", "engine face's diameter, its disc's rim", value(e_["face"]), (np.ptp(rim[:, 1]) + np.ptp(rim[:, 2])) / 2, 0.3)
		axis = value(e_["buttline"]) * 12 - (face - value(F["reference"]["station"])) * math.tan(math.radians(value(e_["angle"])))
		yield result("engine.buttline", "engine face's centre on the engine axis", axis, (rim[:, 2].max() + rim[:, 2].min()) / 2, 0.3, "BL in")
		yield result("layout.nozzle", "engine face's centre on the nozzles' axis's waterline", F["layout"]["nozzle"]["waterline"], (rim[:, 1].max() + rim[:, 1].min()) / 2, 0.3, "WL in")
		q = jet.cut(["inlet_right"], [face - 0.1, 100, 0], [1, 0, 0])
		outer = max((l for l in loops(q[:, 1:].reshape(-1, 2, 2)) if len(l) > 8), key=shoelace)
		perimeter = np.linalg.norm(np.diff(outer, axis=0), axis=1).sum()
		yield result("engine.face", "inlet duct's hydraulic diameter at the engine face", value(e_["face"]), 4 * shoelace(outer) / perimeter, 0.5)

	yield from guard("engine", "engine", engine)

	# The inlet's mouth and splitter plate where the photos put them
	def inlet():
		place = F["layout"]["inlet"]
		lip = place["lip"]
		measured = np.array([lip[k] for k in ("top", "bottom", "outer", "corner_top", "corner_bottom")], float)
		plane = np.linalg.lstsq(np.c_[np.ones(len(measured)), measured[:, 1], measured[:, 2]], measured[:, 0], rcond=None)[0]
		duct = jet.points(["inlet_right"])
		# the lip as built: the front edge and the ring 1.6 in behind it, found
		# from the mesh (the most forward points along the lip's slant), so an
		# inlet built in the wrong place reads as misses, not as nothing
		ahead = plane[0] + plane[1] * duct[:, 1] + plane[2] * duct[:, 2] - duct[:, 0]
		front = duct[ahead > ahead.max() - 1.9]

		def pick(values, how):
			return float(how(values)) if len(values) else float("nan")

		yield result("layout.inlet", "lip's top", lip["top"][1], pick(front[:, 1], np.max), 1.0, "WL in")
		yield result("layout.inlet", "lip's bottom", lip["bottom"][1], pick(front[:, 1], np.min), 1.0, "WL in")
		yield result("layout.inlet", "lip's outboard side", lip["outer"][2], pick(front[:, 2], np.max), 1.0, "BL in")
		for key in ("top", "bottom"):
			p = lip[f"corner_{key}"]
			near = front[np.abs(front[:, 1] - p[1]) < 1.0]
			yield result("layout.inlet", f"lip's end at its {key} corner", p[2], pick(near[:, 2], np.min), 1.0, "BL in")
			p = lip[key]
			near = front[np.abs(front[:, 1] - p[1]) < 1.0]
			yield result("layout.inlet", f"lip's station at its {key}", p[0], pick(near[:, 0], np.min), 1.0, "FS in")
		# the front edge (the most forward of the skin cut along the duct every
		# two degrees round the mouth's middle, wherever a corner is swept aft of
		# the rest) against the traced outline
		centre = (front[:, 1:].min(0) + front[:, 1:].max(0)) / 2
		edge = []
		for turn in np.radians(np.arange(0, 360, 2)):
			out = np.array([math.cos(turn), math.sin(turn)])
			q = jet.cut(["inlet_right"], [0, *centre], [0, -out[1], out[0]])
			q = q[(q[:, 1:] - centre) @ out > 0]
			edge.append(q[np.argmax(q[:, 1] * plane[1] + q[:, 2] * plane[2] - q[:, 0]), 1:])
		a, b = np.array(edge), np.roll(edge, -1, axis=0)
		worst = 0.0
		for q in np.array(place["outline"], float):
			s = np.clip(((q - a) * (b - a)).sum(1) / np.maximum(((b - a) ** 2).sum(1), 1e-12), 0, 1)
			worst = max(worst, float(np.linalg.norm(a + s[:, None] * (b - a) - q, axis=1).min()))
		yield result("layout.inlet", "lip's front edge off the traced outline, worst", 0.0, worst, 1.0)
		# and its lower end, which sweeps aft into the plate's lower edge: where
		# a line aft along the middle of the rim first meets it, at three of
		# the traced sweep's knots
		skin = FRAME.source(jet.tris(["inlet_right"]).reshape(-1, 3)).reshape(-1, 3, 3)
		path = np.array(place["outline"], float)[::-1]
		run = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
		for u, back in place["corner"]["back"][4:7]:
			wl, bl = (float(np.interp(u, run, path[:, k])) for k in (0, 1))
			start = np.array([plane[0] - 20.0, wl, bl]) + [plane[1] * wl + plane[2] * bl, 0, 0]
			hit, weight = hits(skin, start[None], np.array([1.0, 0, 0]))
			met = float("nan") if hit[0] < 0 else float(skin[hit[0]][0, 0] + weight[0] @ (skin[hit[0]][1:, 0] - skin[hit[0]][0, 0]))
			yield result("layout.inlet", f"lip's front {u:g} in from its lower end, aft of the rest's", back, met - start[0] - 20.0 + 0.4, 0.3, "in")
		traced, ramp = place["splitter"]["edge"], place["splitter"]
		for what, p, inside in (("top", traced[0], -0.05), ("middle", traced[len(traced) // 2], 0.0), ("bottom", traced[-1], 0.05)):
			q = jet.cut(["splitter_right"], [380, p[1] + inside, 0], [0, 1, 0])
			yield result("layout.inlet", f"splitter's leading edge at its {what}", p[0], pick(q[:, 0], np.min), 1.0, "FS in")
			yield result("layout.inlet", f"splitter's buttline at its {what}", p[2], pick(q[q[:, 0] < q[:, 0].min() + 0.3][:, 2], np.max) if len(q) else math.nan, 0.5, "BL in")

		def face_at(station, waterline):
			# the plate's outboard face's buttline, on the cut along a waterline
			q = jet.cut(["splitter_right"], [380, waterline, 0], [0, 1, 0]).reshape(-1, 2, 3)
			q = q[(q[..., 0].min(1) <= station) & (q[..., 0].max(1) >= station) & (np.ptp(q[..., 0], axis=1) > 1e-6)]
			t = (station - q[:, 0, 0]) / (q[:, 1, 0] - q[:, 0, 0])
			return pick(q[:, 0, 2] + t * (q[:, 1, 2] - q[:, 0, 2]), np.max)

		# its face a ramp turning outboard, which ends at the lip and runs on
		# into the duct with no gap between them
		for wl, turn in ramp["turn"]:
			yield result("layout.inlet", f"splitter's face's turn outboard at WL {wl:g}", turn, math.degrees(math.atan2(face_at(408, wl) - face_at(385, wl), 23)), 0.7, "deg")
		for fs, wl, bl in ramp["aft"][2::4]:
			yield result("layout.inlet", f"splitter's face at the lip, WL {wl:g}", bl, face_at(fs - 0.5, wl if wl > lip["corner_bottom"][1] else wl + 0.3), 0.5, "BL in")
		corners = np.unique(jet.points(["splitter_right"]).round(4), axis=0)
		slant = plane[0] + plane[1] * corners[:, 1] + plane[2] * corners[:, 2] - corners[:, 0]
		# (its lower end lies inside the lip's own wall, which runs out into it)
		last = corners[(np.abs(slant + 1.2) < 0.05) & (corners[:, 1] < lip["corner_top"][1] - 0.2) & (corners[:, 1] > lip["corner_bottom"][1] + 0.2)]
		if len(last) < 10:
			raise KeyError(f"splitter: only {len(last)} corners at its aft end")
		face_ = np.array([p for p in last if p[2] > last[np.abs(last[:, 1] - p[1]) < 0.05][:, 2].max() - 0.05])
		yield result("layout.inlet", f"splitter's face's aft end off the duct's wall, its furthest ({len(face_)} corners)", 0.0, float(closest(face_, duct.reshape(-1, 3, 3)).max()), 0.02)
		# the duct runs to the engine face, X/D 6.5 behind the lip's top
		# (layout.inlet duct face, engine.inlet), its hub ahead of it
		face = lip["top"][0] + place["duct"]["face"] * value(F["engine"]["inlet"])
		hub = place["duct"]["hub"][1]
		fan = place["fan"]
		yield result("layout.inlet", "inlet duct's end, the fan's casing behind the engine face", face + fan["depth"], float(jet.points(["inlet_left"])[:, 0].max()), 0.3, "FS in")
		# the fan at its end (layout.inlet fan): the bullet ahead of the face, the
		# guide vanes and the first stage's blades behind it
		for side in ("left", "right"):
			station, off, turn = axial(jet.points([f"fan_{side}"]))
			at = lambda behind: np.abs(station - face - behind) < 0.02
			outer = off > value(F["engine"]["face"]) / 2 - 0.05
			yield result("layout.inlet", f"{side} fan's bullet's tip ahead of the engine face", hub, float(face - station.min()), 0.3)
			yield result("layout.inlet", f"{side} fan's bullet's radius at the engine face", place["duct"]["hub"][0], float(off[at(0.0)].max()), 0.05)
			yield result("layout.inlet", f"{side} fan's inlet guide vanes", fan["vanes"]["count"], spokes(turn[at(fan["vanes"]["stations"][1]) & outer]), 0, "vanes")
			yield result("layout.inlet", f"{side} fan's first stage's blades", fan["blades"]["count"], spokes(turn[at(fan["blades"]["stations"][0]) & outer]), 0, "blades")
		# the duct as deep as dvids8025511 sees into it: each sight line through
		# the far edge of its lit floor and walls ends on the left inlet's duct
		# or, right through it, on the engine's fan,
		# nothing else the game draws ahead of it (undrawn()), at least 30 in past
		# the lip, on its walls
		# (a face across the duct short of the engine face, a cap, meets the
		# line head on: its normal within 37 deg of the jet's axis)
		sight = place["duct"]["sight"]
		eye = np.array(sight["eye"], float)
		every, own = jet.tris(sorted(set(jet.parts()) - set(undrawn(jet.parts())))), jet.tris(["inlet_left", "fan_left"])
		for k, far in enumerate(sight["far"]):
			direction = FRAME.axes @ (np.array(far, float) - eye)
			direction /= np.linalg.norm(direction)
			start = FRAME.model(eye[None])[0]
			d, mine = first_hit(every, start, direction), first_hit(own, start, direction)
			if d is None:
				raise ValueError(f"sight line {k + 1} meets nothing")
			hit = FRAME.source((start + direction * d)[None])[0]
			past = hit[0] - (plane[0] + plane[1] * hit[1] + plane[2] * abs(hit[2]))
			yield result("layout.inlet", f"dvids8025511's sight line {k + 1} into the left duct ending on another part", 0, int(mine is None or mine > d + 1e-6), 0, "lines")
			yield result("layout.inlet", f"dvids8025511's sight line {k + 1} into the left duct ending short of 30 in past the lip", 0.0, max(30.0 - past, 0.0), 0.0)
			met = head_on(own, start, direction)
			across = met is not None and met[1] and met[0] < face - hub - 0.5
			yield result("layout.inlet", f"dvids8025511's sight line {k + 1} into the left duct ending on a face across it short of the engine face", 0, int(across), 0, "lines")
		# the engine's face as dvids5135414 sees it from ahead of the right
		# mouth, over the duct's floor (layout.inlet duct view)
		view = place["duct"]["view"]
		(_, _, across_), low_ = view["ring"], np.array(view["floor"], float)
		drop = lambda u: float(np.interp(u, low_[:, 0], low_[:, 1]))
		cut_ = [(u, v) for u in np.linspace(-1, 1, 81) for v in np.linspace(-1, 1, 81) if u * u + v * v < 1]
		shown = float(np.mean([view["ring"][1] + v * across_ < drop(view["ring"][0] + u * across_) if low_[0, 0] <= view["ring"][0] + u * across_ <= low_[-1, 0] else True for u, v in cut_]))
		turned = math.radians(value(F["engine"]["angle"]))
		middle = (F["layout"]["nozzle"]["waterline"], value(F["engine"]["buttline"]) * 12 - (face - value(F["reference"]["station"])) * math.tan(turned))
		share, off = glimpsed(jet, view, face, middle, value(F["engine"]["face"]) / 2)
		yield result("layout.inlet", "engine's face in view up the right duct from dvids5135414's eye", shown, share, 0.07, "share")
		yield result("layout.inlet", f"right duct's floor's edge across the engine's face against dvids5135414's, the furthest off of {len(off)}, at the face", 0.0, max(off, key=abs), 0.6)
		# the stowed main gear stands up through that floor (layout.inlet duct
		# over), no higher than its note says
		legs = [n for n in undrawn(jet.parts()) if n.startswith("gear_right")]
		yield result("layout.inlet", "stowed right main gear over its duct's floor", place["duct"]["over"], overlap(jet, "inlet_right", legs, np.arange(468.0, 536.0, 4.0)), 0.5)
		# nothing else of the jet inside the ducts: rays from each duct's axis
		# (the middle of its section, the inner loop ahead of where the outer
		# skin ends), every 6 in from 20 in behind the lip to the hub, aft and
		# sideways, meet its own walls or engine face first and from the front:
		# another part met first stands in the duct, none at all leaves through
		# a hole, and a face met from behind is turned away from the duct. The
		# stowed legs, which the game does not draw, are left out: how far they
		# reach into the duct is measured above
		stations = np.arange(lip["top"][0] + 20, face - hub - 1, 6.0)
		for side in ("left", "right"):
			count = strays(jet, f"inlet_{side}", stations, beyond=(f"fan_{side}",), without=undrawn(jet.parts()))
			yield result("layout.inlet", f"rays from the {side} duct's axis, aft and sideways, 24 from each of {len(stations)} points, meeting another part or none before its walls and engine face, or those from behind", 0, count, 0, "rays")

	yield from guard("layout.inlet", "inlet", inlet)

	# The nacelles' lowest line: on the HATP side view's keel line (its traced
	# centre, unsmoothed), through the in-flight photo's outline behind the
	# lip, and on to the nozzles
	def nacelle():
		n = F["layout"]["nacelle"]
		drawn = json.loads((HERE / "references" / "profiles.json").read_text())["side"]
		keel = dict(zip(drawn["stations"], drawn["keel"]))
		low, high = n["keel"]

		def bottom(station, side):
			q = jet.cut(["fuselage", f"inlet_{side}"], [station, 100, 0], [1, 0, 0])
			out = q[:, 2] * (1 if side == "right" else -1)
			near = q[(out > 12) & (out < 50)]
			if not len(near):
				raise KeyError(f"nothing of the {side} nacelle at FS {station}")
			return float(near[:, 1].min())

		def edge(station, buttline, side):
			# the skin's lowest waterline where the station's cut crosses the buttline
			q = jet.cut(["fuselage"], [station, 100, 0], [1, 0, 0]).reshape(-1, 2, 3)
			sign = 1 if side == "right" else -1
			a, b = q[:, 0], q[:, 1]
			hit = (a[:, 2] * sign - buttline) * (b[:, 2] * sign - buttline) < 0
			if not hit.any():
				raise KeyError(f"nothing of the {side} nacelle at FS {station}, BL {buttline}")
			t = (buttline - a[hit, 2] * sign) / (b[hit, 2] * sign - a[hit, 2] * sign)
			return float((a[hit, 1] + (b[hit, 1] - a[hit, 1]) * t).min())

		aft = n["aft"]
		# the outline follows the keel line until the doors' blister leaves it,
		# at the line's low point ahead of the blister's first knot (the end of
		# the trace's floor, which steps a pixel at a time)
		ahead = range(int(low), int(min(high, n["door"][0][0])))
		floor = min(keel[s] for s in ahead)
		high = max(s for s in ahead if keel[s] == floor)
		for side in ("left", "right"):
			misses = [bottom(s, side) - keel[s] for s in range(int(low), int(high) + 1, 8)]
			yield result("layout.nacelle", f"{side} nacelle's bottom off the HATP keel line, FS {low}-{high}, worst", 0.0, max(misses, key=abs), 1.0)
			# from the keel line's floor the blister runs level into its traced
			# front (layout.nacelle where: the traces there disagree by a 1.2 in
			# rise, so the build holds level, the user's choice of 2026-11-29),
			# to within the 0.5 in that a hump of 0.65 in, which once stood here,
			# passes
			front = n["door"][0]
			for s in range(int(high) + 8, int(front[0]), 8):
				want = floor + (front[1] - floor) * (s - high) / (front[0] - high)
				yield result("layout.nacelle", f"{side} nacelle's bottom at FS {s} (level from the keel line's floor into the doors' blister)", want, bottom(s, side), 0.5, "WL in")
			for s in (650, 666, 685):
				yield result("layout.nacelle", f"{side} nacelle's bottom at FS {s}", float(np.interp(s, [k[0] for k in aft], [k[1] for k in aft])), bottom(s, side), 1.0, "WL in")
			for s, w in n["door"]:
				yield result("layout.nacelle", f"{side} nacelle's bottom at FS {s:g} (the main gear doors' blister)", w, bottom(s, side), 0.5, "WL in")
			for s, w in n["line"]:
				yield result("layout.nacelle", f"{side} nacelle's bottom at FS {s:g} (the photos' lower outline)", w, bottom(s, side), 0.5, "WL in")
		# the bottoms fair aft of the main gear doors' blister (layout.nacelle
		# slack): passed exactly through every photo knot they bent up and
		# down 2-4.5 deg every 8-20 in, soft blobs in grazing light. To where
		# the nacelles begin rounding into the nozzles' circle (layout.nacelle
		# end round), a turn of their own
		end = F["layout"]["nacelle"]["end"]["round"]
		rms, worst = swing(jet, np.arange(582.0, end + 1.0, 1.0), (16.0, 24.0, 32.0))
		yield result("layout.nacelle", f"nacelles' bottoms under BL 16-32, FS 588-{end - 6:g}: the lengthwise bending's swing about its 4 ft mean, rms", 0.0, rms, 0.65, "deg over 8 in")
		yield result("layout.nacelle", f"nacelles' bottoms under BL 16-32, FS 588-{end - 6:g}: the lengthwise bending's swing about its 4 ft mean, the worst", 0.0, worst, BENT, "deg over 8 in")
		# and along the blister's rise out of the doors onto the nacelles' own
		# line, clear of the scoop boxes (layout.nacelle scoop), whose aft step
		# the side views read as the skin's: no bend of it turns over 8 in
		# harder than the photos' knots ask (built through the boxes' step it
		# turned 10 deg up and 10 deg down; that row began at FS 588, behind it)
		box = n["scoop"]
		for across_, most in (((30.0,), 0.85), ((33.0,), 0.75), ((15.0, 36.0), 1.9)):
			rms, worst = swing(jet, np.arange(546.0, 607.0, 1.0), across_)
			yield result("layout.nacelle", f"nacelles' bottoms under BL {' and '.join(f'{b:g}' for b in across_)}, FS 552-600, round the doors' aft end: the lengthwise bending's swing about its 4 ft mean, rms", 0.0, rms, most, "deg over 8 in")
			yield result("layout.nacelle", f"nacelles' bottoms under BL {' and '.join(f'{b:g}' for b in across_)}, FS 552-600, round the doors' aft end: the lengthwise bending's swing about its 4 ft mean, the worst", 0.0, worst, BENT, "deg over 8 in")
		# the scoop box under each nacelle: its outline, and its face off the
		# skin just ahead of it and just behind it
		p = jet.points(["scoops_nacelle"])
		middle = (box["inner"] + box["outer"]) / 2
		for side in ("left", "right"):
			q = p[(p[:, 2] < 0) == (side == "left")]
			for label, want, got in (("front face", box["front"], q[:, 0].min()), ("aft face", box["aft"], q[:, 0].max())):
				yield result("layout.nacelle", f"{side} nacelle's scoop box, its {label}", want, float(got), 0.1, "FS in")
			for label, want, got in (("inboard side", box["inner"], np.abs(q[:, 2]).min()), ("outboard side", box["outer"], np.abs(q[:, 2]).max())):
				yield result("layout.nacelle", f"{side} nacelle's scoop box, its {label}", want, float(got), 0.1, "BL in")
			for label, s, beside, want in (("front", box["front"], -0.5, box["proud"][0]), ("aft end", box["aft"], 0.5, box["proud"][1])):
				face = float(q[np.abs(q[:, 0] - s) < 0.05, 1].min())
				yield result("layout.nacelle", f"{side} nacelle's scoop box's face off the skin at its {label}", want, edge(s + beside, middle, side) - face, 0.3)
			# the ramp: open to the skin at its throat, the box's face either side
			lip = q[(np.abs(q[:, 0] - box["throat"]) < 0.05) & (np.abs(np.abs(q[:, 2]) - middle) < box["half"] + 0.05)]
			yield result("layout.nacelle", f"{side} nacelle's scoop box, its ramp's depth at the throat", box["proud"][0] + (box["proud"][1] - box["proud"][0]) * (box["throat"] - box["front"]) / (box["aft"] - box["front"]), float(np.ptp(lip[:, 1])) if len(lip) else math.nan, 0.15)
		# the outer face between the flap and the stabilator through the photos'
		# strips at its widest line and its lower corner seen from below
		def outer(station, waterline, side):
			# the outline's buttline at the waterline on the outer face: the
			# outermost of its segments' crossings there (its vertices near
			# the waterline need not lie within any reach of it: one ring
			# point fewer at FS 520 left the nearest 6 in off)
			q = jet.cut(["fuselage"], [station, 100, 0], [1, 0, 0]).reshape(-1, 2, 3)
			sign = 1 if side == "right" else -1
			found = [a[2] + (b[2] - a[2]) * (waterline - a[1]) / (b[1] - a[1]) for a, b in q
				if (a[1] - waterline) * (b[1] - waterline) <= 0 and a[1] != b[1] and min(a[2] * sign, b[2] * sign) > 30]
			if not found:
				raise KeyError(f"nothing of the {side} nacelle's side at FS {station}, WL {waterline}")
			return float(max(abs(x) for x in found))

		# behind the main gear bay the lower corner no squarer than the photos'
		# outlines have it (layout.nacelle side lower): how far the section
		# reaches each way they face, the corner's own skin alone
		lower = F["layout"]["nacelle"]["side"]["lower"]
		for s, deg, want in lower["outline"]:
			for side in ("left", "right"):
				q = jet.cut(["fuselage"], [s, 100, 0], [1, 0, 0])
				b = q[:, 2] * (1 if side == "right" else -1)
				near = (b > 12) & (q[:, 1] < 100)
				if not near.any():
					raise KeyError(f"nothing of the {side} nacelle at FS {s}")
				reach = float((b[near] * math.sin(math.radians(deg)) - q[near, 1] * math.cos(math.radians(deg))).max())
				yield result("layout.nacelle", f"{side} nacelle's lower corner at FS {s:g}, its reach {deg:g} deg off straight down", want, reach, lower["tolerance"])
		# and drawing in evenly from the doors' aft end to there: with a loft
		# column pinned to the bays' corner, since gone, run straight from it
		# to its own place, it stood out of the rounded section, 0.7 in at FS
		# 588, and turned in 13-15 deg over 8 in
		facing = np.radians([17.5, 31.3, 42.0, 53.0])
		reaches = []
		for s in np.arange(566.0, 621.0, 2.0):
			q = jet.cut(["fuselage"], [s, 100, 0], [1, 0, 0])
			near = np.abs(q[:, 2]) > 12
			reaches.append([max(b * math.sin(a) - w * math.cos(a) for w, b in q[near & (q[:, 1] < 100) & (q[:, 2] * sign > 0)][:, 1:] * [1, sign]) for sign in (1, -1) for a in facing])
		slope = np.diff(np.array(reaches), axis=0) / 2
		bend = np.degrees(np.arctan(slope[4:]) - np.arctan(slope[:-4]))
		yield result("layout.nacelle", "nacelles' lower corners, FS 568-618, their reach 17-53 deg off straight down: its lengthwise bending, rms", 0.0, float(np.sqrt((bend ** 2).mean())), 6.4, "deg over 8 in")
		# and the worst of it: the rms alone passed a 0.35 in bump on one
		# facing at FS 596-608 that kinked it 15.9 deg (a corner drawing in
		# this fast reads 13.2 at its worst as built, 2026-12-01)
		yield result("layout.nacelle", "nacelles' lower corners, FS 568-618, their reach 17-53 deg off straight down: its lengthwise bending, the worst", 0.0, float(np.abs(bend).max()), 14.5, "deg over 8 in")
		# and between them the face is not hollow: no point of it inside the
		# chord from the line to the corner, wherever the side reshapes it (the
		# union swelling the face at the line pinched it 0.6 in at FS 548)
		top = float(np.mean([p[1] for p in n["side"]["line"]]))
		low = float(np.mean([p[1] for p in n["side"]["corner"]]))
		start, end = n["side"]["fade"]
		for side in ("left", "right"):
			# (its lower corner's point fixes the exponent above the centre;
			# below it the lower outline's rows hold the face)
			for s, w, b in n["side"]["line"]:
				yield result("layout.nacelle", f"{side} nacelle's outer face at FS {s:g}, WL {w:g}", b, outer(s, w, side), 0.5, "BL in")
			worst, where = 0.0, None
			# where the LAU-116's fairing stands over the cheek box, the skin
			# under it is gone (the hidden faces' cull), and with it the faces
			# of the 4 in rings that straddle its ends: its own rows judge it
			covered = (F["layout"]["nacelle"]["cheek"]["front"] - 4.0, F["layout"]["stores"]["lau116"]["fairing"]["top"][-1][0] + 4.0)
			for station in range(int(start) + 40, int(end) - 39, 4):
				if covered[0] <= station <= covered[1]:
					continue
				upper, lower = outer(station, top, side), outer(station, low, side)
				for share in (0.25, 0.5, 0.75):
					w = low + (top - low) * share
					hollow = lower + (upper - lower) * share - outer(station, w, side)
					if hollow > worst:
						worst, where = hollow, (station, w)
			label = f" (at FS {where[0]}, WL {where[1]:.1f})" if where else ""
			yield result("layout.nacelle", f"{side} nacelle's outer face hollow between its line and its lower corner, the deepest{label}", 0.0, worst, 0.25)
		for s, w, sigma in n["photo"]:
			yield result("layout.nacelle", f"left nacelle's bottom at FS {s} (dvids6696790's outline)", w, bottom(s, "left"), sigma, "WL in")
		# the photo's outline falls from just behind the lip's rim, stepping 0.8
		# in below it and on at 0.13 in/in to FS 447: no level stretch first
		rim = F["layout"]["inlet"]["lip"]["bottom"][0] + 1.5
		yield result("layout.nacelle", "underside's fall over the 4 in behind the lip's rim", -0.15, (bottom(rim + 4, "left") - bottom(rim, "left")) / 4, 0.07, "in/in")

	yield from guard("layout.nacelle", "nacelle", nacelle)

	# The box on the right nacelle's side over the cheek station, airframe, at
	# rest with no stores: its aft edge at its station, on the face's plane,
	# its front, its top and bottom along their lines, its face on its leaning
	# plane, its aft face sweeping back from the skin, and its outboard face
	# where a ray in from outboard meets the jet first
	def outboard():
		every = jet.tris(sorted(jet.parts()))
		for station in (545.0, 560.0):
			d = first_hit(every, FRAME.model(np.array([[station, 82.0, 80.0]]))[0], FRAME.axes @ np.array([0.0, 0.0, -1.0]))
			yield result("layout.nacelle", f"first skin a ray in from outboard meets at FS {station:g}, WL 82, no stores", cheek_face(station, 82.0), 80.0 - d / FRAME.unit if d is not None else math.nan, 0.1, "BL in")

	yield from guard("layout.nacelle", "cheek box's face", outboard)

	def cheek():
		box = F["layout"]["nacelle"]["cheek"]
		edge, front, face, inset = box["edge"], box["front"], box["face"], F["layout"]["stores"]["lau116"]["fairing"]["inset"]
		line = lambda knots, s: float(np.interp(s, *zip(*knots)))
		q = jet.points(["fairing_cheek_right"])
		section = lambda station: jet.cut(["fairing_cheek_right"], [station, 100, 0], [1, 0, 0])
		aft = q[q[:, 0] > edge - 0.05]
		middle = (line(box["top"], edge) + line(box["bottom"], edge)) / 2
		yield result("layout.nacelle", "cheek box's aft edge, its station", edge, q[:, 0].max(), 0.05, "FS in")
		run, round_ = box["sweep"]["run"], box["sweep"]["round"]
		quarter = lambda u: 1 - math.sqrt(1 - min(1.0, max(0.0, u)) ** 2)
		yield result("layout.nacelle", "cheek box's aft edge halfway up 0.05 in ahead of its tip, its buttline (the face's plane, rounding in)",
			cheek_face(edge, middle) - round_ * quarter(1 - 0.05 / round_), across_at(section(edge - 0.05), middle), 0.05, "BL in")
		yield result("layout.nacelle", "cheek box's aft edge, its top", line(box["top"], edge), aft[:, 1].max(), 0.05, "WL in")
		yield result("layout.nacelle", "cheek box's aft edge, its bottom", line(box["bottom"], edge), aft[:, 1].min(), 0.05, "WL in")
		# its outboard face on its plane, leaning in going up: an inch above its
		# bottom and below its top, beside the slot where the lean was measured
		# and over the box behind the louvres
		for station in (face["station"] - 1.0, 545.0):
			for w in (line(box["bottom"], station) + 1.0, line(box["top"], station) - 1.0):
				yield result("layout.nacelle", f"cheek box's face at FS {station:g}, WL {w:.1f}, its buttline", cheek_face(station, w), across_at(section(station), w), 0.1, "BL in")
		# its front, where the fairing over it steps in from its top corner (the
		# block's face ahead of it running on up its plane, cheek_ring()), and
		# its top corner just behind it at its height; its top along its line,
		# read at its outboard corner
		over = np.interp(q[:, 0], *zip(*box["top"]))
		band = q[(q[:, 1] > over + 0.2) & (q[:, 1] < over + 0.5)]
		flush = band[np.abs(band[:, 2] - cheek_face(band[:, 0], band[:, 1])) < inset / 3]
		yield result("layout.nacelle", "cheek box's front, its station (where the fairing over it steps in from the LAU-116's face)", front, flush[:, 0].max() if len(flush) else math.nan, 0.05, "FS in")
		def corner(station, want):
			# the section's highest point within a tenth of an inch of the face's
			# plane, short of half an inch over the top's line (above it the
			# fairing over the box, set in, crosses the plane run on)
			c = section(station)
			return c[(np.abs(c[:, 2] - cheek_face(station, c[:, 1])) < 0.1) & (c[:, 1] < want + 0.5)]

		c = corner(front + 0.3, line(box["top"], front + 0.3))
		yield result("layout.nacelle", "cheek box's top front corner, its height", line(box["top"], front + 0.3), c[:, 1].max() if len(c) else math.nan, 0.05, "WL in")
		for station, want in box["top"][1:4]:
			c = corner(station, want)
			yield result("layout.nacelle", f"cheek box's top at FS {station:g}", want, c[:, 1].max() if len(c) else math.nan, 0.1, "WL in")
		# the slot in its face behind its front (cheek slot): a ray in from
		# outboard at its middle falls to its floor, its depth inside the face;
		# its front and aft ends and its bottom and top edges where rays 0.1 in
		# apart along its middle start and stop falling in past half that
		slot = box["slot"]
		(s0, s1), (w0, w1) = slot["stations"], slot["waterlines"]
		faces = jet.tris(["fairing_cheek_right"])
		inward = FRAME.axes @ np.array([0.0, 0.0, -1.0])

		def sunk(station, waterline):
			d = first_hit(faces, FRAME.model(np.array([[station, waterline, 80.0]]))[0], inward)
			return cheek_face(station, waterline) - (80.0 - d / FRAME.unit) if d is not None else math.nan

		ms, mw = (s0 + s1) / 2, (w0 + w1) / 2
		yield result("layout.nacelle", "cheek box's slot's depth at its middle", slot["depth"], sunk(ms, mw), 0.05)
		fell = [st for st in np.arange(s0 - 1.0, s1 + 1.0, 0.1) if sunk(st, mw) > slot["depth"] / 2]
		yield result("layout.nacelle", "cheek box's slot's front", s0, min(fell) if fell else math.nan, 0.15, "FS in")
		yield result("layout.nacelle", "cheek box's slot's aft end", s1, max(fell) if fell else math.nan, 0.15, "FS in")
		fell = [w for w in np.arange(w0 - 1.0, w1 + 1.0, 0.1) if sunk(ms, w) > slot["depth"] / 2]
		yield result("layout.nacelle", "cheek box's slot's bottom edge", w0, min(fell) if fell else math.nan, 0.15, "WL in")
		yield result("layout.nacelle", "cheek box's slot's top edge", w1, max(fell) if fell else math.nan, 0.15, "WL in")
		# the louvre behind it (cheek louvre): its floor between its vanes, how
		# many times rays along its middle reach it, and its ends and edges
		vent = box["louvre"]
		s0, s1 = vent["stations"]
		mw = (line(box["bottom"], s0) + vent["border"][0] + line(box["top"], s0) - vent["border"][1]) / 2
		along = np.arange(s0 - 1.0, s1 + 1.0, 0.05)
		deep = np.array([sunk(st, mw) for st in along])
		floor_ = deep > vent["depth"] - 0.05
		yield result("layout.nacelle", "cheek louvre's floor's depth", vent["depth"], float(np.median(deep[floor_])) if floor_.any() else math.nan, 0.05)
		yield result("layout.nacelle", "cheek louvre's gaps between its vanes", vent["count"], int((np.diff(floor_.astype(int)) == 1).sum()), 0, "gaps")
		yield result("layout.nacelle", "cheek louvre's front end", s0, float(along[deep > 0.03].min()) if (deep > 0.03).any() else math.nan, 0.15, "FS in")
		yield result("layout.nacelle", "cheek louvre's aft end", s1, float(along[deep > 0.03].max()) if (deep > 0.03).any() else math.nan, 0.15, "FS in")
		st = s0 + (s1 - s0) / vent["count"] * 5.8   # in a gap
		up = np.arange(mw - 4.0, mw + 4.0, 0.05)
		# the run round the middle alone: the cheek's own lower corner rounds
		# away as deep beneath it
		sunken = np.array([sunk(st, w) > vent["depth"] / 2 for w in up])
		shallow = up[~sunken]
		under, over = shallow[shallow < mw], shallow[shallow > mw]
		fell = up[sunken & (up > (under.max() if len(under) else -np.inf)) & (up < (over.min() if len(over) else np.inf))]
		yield result("layout.nacelle", "cheek louvre's bottom edge", line(box["bottom"], st) + vent["border"][0], float(fell.min()) if len(fell) else math.nan, 0.15, "WL in")
		yield result("layout.nacelle", "cheek louvre's top edge", line(box["top"], st) - vent["border"][1], float(fell.max()) if len(fell) else math.nan, 0.15, "WL in")
		for station, want in box["bottom"][1:-1]:
			c = section(station)
			yield result("layout.nacelle", f"cheek box's bottom at FS {station:g}", want, c[:, 1].min() if len(c) else math.nan, 0.1, "WL in")
		# the station's top meeting the nacelle's skin (cheek_ring()): its highest
		# point at each of the ramp's and the fairing's knots, and behind the
		# fairing where the box's top meets it (the innermost of its level top),
		# on the skin the station stands on
		lau = F["layout"]["stores"]["lau116"]
		knots = [k[0] for k in lau["fairing"]["ramp"]["top"][1:] + lau["fairing"]["top"][:-1]] + [550.0, 555.0]
		for station in knots:
			c = section(station).reshape(-1, 3)
			skin = jet.cut(["fuselage"], [station, 100, 0], [1, 0, 0]).reshape(-1, 2, 3)
			skin = skin[(skin[:, :, 2] > 30).all(1)][:, :, 1:]
			gap = math.nan
			if len(c) and len(skin):
				level = c[c[:, 1] > c[:, 1].max() - 0.05]
				top = level[np.argmin(level[:, 2]), 1:]
				a_, d_ = skin[:, 0], skin[:, 1] - skin[:, 0]
				t = np.clip(((top - a_) * d_).sum(1) / np.maximum((d_ * d_).sum(1), 1e-12), 0, 1)
				gap = float(np.linalg.norm(a_ + d_ * t[:, None] - top, axis=1).min())
			yield result("layout.nacelle", f"cheek station's top at FS {station:g}, how far off the nacelle's skin", 0.0, gap, 0.1)
		# its aft face, sweeping back from the skin out to the aft edge (sweep):
		# where it leaves the skin, the foremost station whose section halfway
		# up shows a face inboard of the outboard face's (ahead of it the skin
		# under the box is culled, and the box's side on it); and halfway along
		# its run its standoff from the skin, as a share of the tip's:
		# a quarter ellipse's (layout.nacelle cheek sweep), concave, leaving the
		# skin along it
		half = lambda station: (line(box["top"], station) + line(box["bottom"], station)) / 2
		leaves = next((st for st in np.arange(edge - run - 3.0, edge, 0.1) if across_at(section(st), half(st), inboard=True) < cheek_face(st, half(st)) - 0.5), math.nan)
		yield result("layout.nacelle", "cheek box's aft face, where it leaves the skin", edge - run, leaves, 1.0, "FS in")
		st = edge - run / 2
		skin = jet.cut(["fuselage"], [st, 100, 0], [1, 0, 0]).reshape(-1, 2, 3)
		skin = across_at(skin[(skin[:, :, 2] > 30).all(1)].reshape(-1, 3), half(st))
		yield result("layout.nacelle", f"cheek box's aft face halfway along its run (FS {st:g}), its standoff from the skin as a share of the aft edge's tip's",
			quarter(0.5), (across_at(section(st), half(st), inboard=True) - skin) / (cheek_face(st, half(st)) - round_ - skin), 0.05)

	yield from guard("layout.nacelle", "cheek box", cheek)

	# Every store part shown, nothing standing outside the cheek box's outboard
	# face over its length: a ray in from outboard every inch along the box and
	# every half inch up its face meets the box before any store part, or a
	# store part no further out than the box's face beside it
	def clear():
		box = F["layout"]["nacelle"]["cheek"]
		edge, front = box["edge"], box["front"]
		line = lambda knots, s: float(np.interp(s, *zip(*knots)))
		drives = {"stores": 1}
		stored = jet.tris(sorted(n for n in jet.parts(drives) if STATION.match(n)), drives)
		face = jet.tris(["fairing_cheek_right"], drives)
		inward = FRAME.axes @ np.array([0.0, 0.0, -1.0])
		worst, where = 0.0, None
		for station in np.arange(front + 0.5, edge - 0.25, 1.0):
			for w in np.arange(line(box["bottom"], station) + 0.25, line(box["top"], station) - 0.2, 0.5):
				origin = FRAME.model(np.array([[station, w, 80.0]]))[0]
				hit = first_hit(stored, origin, inward)
				if hit is None:
					continue
				wall = first_hit(face, origin, inward)
				out = (wall - hit) / FRAME.unit if wall is not None else (80.0 - hit / FRAME.unit) - cheek_face(station, w)
				if out > worst:
					worst, where = out, (station, w)
		label = f" (at FS {where[0]:g}, WL {where[1]:.1f})" if where else ""
		yield result("layout.nacelle", f"store parts standing outside the cheek box's outboard face, stores shown, the furthest{label}", 0.0, worst, 0.05)

	yield from guard("layout.nacelle", "cheek box's face with the stores", clear)

	# The groove between the nacelles: the skin's lowest point at each measured
	# drain, grille corner, hole, pin and seam (both sides where off the
	# centreline) and at the inner doors' triangulated inboard corners, within
	# the photos' spread
	def groove():
		m = F["layout"]["groove"]["measured"]

		def lowest(station, buttline):
			# the section's segments across the buttline, the lowest crossing
			q = jet.cut(["fuselage"], [station, 100, 0], [1, 0, 0]).reshape(-1, 2, 3)
			a, b = q[:, 0], q[:, 1]
			across = (a[:, 2] - buttline) * (b[:, 2] - buttline) <= 0
			f = (buttline - a[across, 2]) / np.where(b[across, 2] != a[across, 2], b[across, 2] - a[across, 2], 1)
			wl = a[across, 1] + f * (b[across, 1] - a[across, 1])
			wl = wl[wl < 95]
			if not len(wl):
				raise KeyError(f"no skin under BL {buttline} at FS {station}")
			return float(wl.min())

		for s, w, bl, what in m["centre"]:
			for side in ((1, -1) if abs(bl) > 1 else (1,)):
				yield result("layout.groove", f"belly at the {what}, FS {s:g}, BL {side * abs(bl):g}", w, lowest(s, side * abs(bl)), m["tolerance"], "WL in")
		for s, bl, w in m["floor"]:
			for side in (1, -1):
				yield result("layout.groove", f"belly at the inner door's inboard edge, FS {s:g}, BL {side * bl:g}", w, lowest(s, side * bl), m["tolerance"], "WL in")
		# the centreline fair aft of the seam at FS 599 (layout.groove slack), beside the
		# keel: its knots there carry on from the nacelles' zig-zagging photo
		# knots, and bent as they did. From where the seam's own bend, which
		# the photos put there, has spread (to FS 605: the reading holds at
		# 0.65-0.66 deg from any start past it) to where the nacelles begin
		# rounding into the nozzles
		end = F["layout"]["nacelle"]["end"]["round"]
		rms, worst = swing(jet, np.arange(546.0, 607.0, 1.0), (5.0, 10.0, 14.0))
		yield result("layout.groove", f"belly under BL 5-14, FS 552-600, ahead of and under the keel's front: the lengthwise bending's swing about its 4 ft mean, rms", 0.0, rms, 0.8, "deg over 8 in")
		yield result("layout.groove", f"belly under BL 5-14, FS 552-600, ahead of and under the keel's front: the lengthwise bending's swing about its 4 ft mean, the worst", 0.0, worst, BENT, "deg over 8 in")
		rms, worst = swing(jet, np.arange(606.0, end + 1.0, 1.0), (6.0, 10.0, 14.0))
		yield result("layout.groove", f"belly under BL 6-14, FS 612-{end - 6:g}: the lengthwise bending's swing about its 4 ft mean, rms", 0.0, rms, 0.8, "deg over 8 in")
		yield result("layout.groove", f"belly under BL 6-14, FS 612-{end - 6:g}: the lengthwise bending's swing about its 4 ft mean, the worst", 0.0, worst, BENT, "deg over 8 in")
		# and across: one soft groove from nacelle to nacelle, eased in by FS
		# 452, no fold or step in it to the tail's V. Built as the photos' flat
		# band with the bays' wedges and the doors' blister it bent 22 deg
		# over 2 in at the band's edge (FS 452, BL 18), rms 3.1 (#298)
		rms, worst, where = crosswise(jet, np.arange(452.0, 651.0, 2.0), 20.0)
		yield result("layout.groove", "belly across BL -20 to 20, FS 452-650: its bending over 2 in, rms", 0.0, rms, 2.5, "deg over 2 in")
		yield result("layout.groove", f"belly across BL -20 to 20, FS 452-650: its bending over 2 in, the worst (FS {where[0]:g}, BL {where[1]:g})", 0.0, worst, 12.0, "deg over 2 in")

	yield from guard("layout.groove", "groove", groove)

	# The spine and the deck behind the LEX where the photos place them: the
	# crown in the profile, the spine's flank at its panel joints' lower ends,
	# and the deck where it meets the spine's wall
	def spine():
		sp = F["layout"]["spine"]
		skin = jet.points(["fuselage", "canopy", "lex_left", "lex_right"]).reshape(-1, 3, 3)

		def at(view, station, across):
			# the skin's height seen from a view, at one station and line, on a small even grid round it
			return float(lines(skin, view, np.array([station - 0.5, station, station + 0.5]), np.array([across - 0.5, across, across + 0.5]))[1, 1])

		for station, waterline in sp["crown"]:
			yield result("layout.spine", f"crown at FS {station:g} (dvids9820808's profile)", waterline, at("above", station, 0.0), 0.5, "WL in")
		for station, waterline, buttline in sp["flank"]:
			yield result("layout.spine", f"spine's flank at FS {station:g}, WL {waterline:g} (its panel joints' lower ends)", buttline, at("outboard", station, waterline), 1.0, "BL in")
		# the side seam behind the canopy, triangulated by two photo pairs that part
		# by 0.4-1.3 in along it: held to 0.75 in, as each point's distance from
		# the skin, signed by the side of it the point lies on (read across at
		# its waterline, the miss grows by the skin's slope: 1.6 times at FS
		# 384, where the side turns toward the shoulder, 1.2-1.4 in of
		# buttline an inch of waterline)
		for station, waterline, buttline in sp["side"]:
			off = float(closest(np.array([[station, waterline, buttline]], float), skin)[0])
			sign = 1.0 if at("outboard", station, waterline) >= buttline else -1.0
			yield result("layout.spine", f"spine's side seam behind the canopy at FS {station:g}, WL {waterline:g}: the skin's distance from it, outboard +", 0.0, sign * off, 0.75, "in")
		for station, waterline, buttline in sp["rear"]:
			yield result("layout.spine", f"spine's top between the fins at FS {station:g}, BL {buttline:g}", waterline, at("above", station, buttline), 1.0, "WL in")
		for station, waterline in sp["deck"]:
			yield result("layout.spine", f"deck beside the spine at FS {station:g} (dvids9820788)", waterline, at("above", station, 24.0), 1.0, "WL in")
		# the top outline seen from the side behind the crown's last point, where
		# the sky check puts it: the highest the skin stands across the
		# buttlines (the centreline at the speedbrake's aft edge, the nacelles'
		# tops at the nozzles)
		top = jet.points(["fuselage", "speedbrake"]).reshape(-1, 3, 3)
		for station, waterline in sp["crest"]:
			crest = float(np.nanmax(lines(top, "above", np.array([station - 0.5, station, station + 0.5]), np.arange(-40.0, 40.5, 0.5))[:, 1]))
			yield result("layout.spine", f"crest at FS {station:g} (the sky check's top outline)", waterline, crest, 0.5, "WL in")

	yield from guard("layout.spine", "spine", spine)

	# The tail end (layout.spine tail): behind the speedbrake the top's
	# centreline falls into the V between the nacelles' tops, and the
	# fuselage ends inside its nozzles, but for the strip between them: every
	# face of it turned aft within an inch of its end lies inside a nozzle's
	# outer flaps' start circle (with the alternate flaps' stand) or on the
	# strip (ended on the crest it stood a flat cap between the nozzles up to
	# WL 122; on its own section, an annulus round the flaps)
	def tail():
		t = F["layout"]["spine"]["tail"]
		skin = jet.points(["fuselage"]).reshape(-1, 3, 3)
		knots = [tuple(k) for k in t["top"] if k[0] > F["layout"]["speedbrake"]["back"]]
		middle = ((knots[-2][0] + knots[-1][0]) / 2, (knots[-2][1] + knots[-1][1]) / 2)
		for station, waterline in sorted(knots + [middle]):
			at = min(station, float(skin[..., 0].max()) - 0.5)
			height = float(lines(skin, "above", np.array([at - 0.5, at, at + 0.5]), np.array([-0.5, 0.0, 0.5]))[1, 1])
			yield result("shape.tail", f"skin's top on the centreline at FS {station:g}", waterline, height, 2.0, "WL in")
		nozzle, petals = F["layout"]["nozzle"], F["layout"]["petals"]
		radius = nozzle["radius"][0] + 0.3   # the alternate flaps stand 0.3 in proud (build.py nozzles())
		end = float(skin[..., 0].max())
		n = np.cross(skin[:, 1] - skin[:, 0], skin[:, 2] - skin[:, 0])
		size = np.linalg.norm(n, axis=1)
		aft = (size > 1e-12) & (n[:, 0] < -0.5 * size) & (skin[..., 0].min(1) > end - 1.0)   # source coordinates mirror the frame's handedness
		corners = np.concatenate([skin[aft].reshape(-1, 3), skin[aft].mean(1)])
		if not len(corners):
			raise KeyError("no face of the fuselage turned aft at its end")
		e = F["engine"]
		axis = value(e["buttline"]) * 12 - (corners[:, 0] - value(F["reference"]["station"])) * math.tan(math.radians(value(e["angle"])))
		off = np.hypot(np.abs(corners[:, 2]) - axis, corners[:, 1] - nozzle["waterline"]) - radius
		# the strip between the rings, below the V's floor: the gap between
		# the two circles at each height
		rise = corners[:, 1] - nozzle["waterline"]
		gap = axis - np.sqrt(np.maximum(radius * radius - rise * rise, 0.0))
		strip = (np.abs(corners[:, 2]) <= np.maximum(gap, t["strip"] / 2 + 0.5)) & (np.abs(rise) < radius) & (corners[:, 1] <= t["top"][-1][1] + 1.5)
		yield result("shape.tail", "fuselage's end, faces turned aft outside a nozzle's flaps' start circle, off the strip between them, the furthest", 0.0, float(max(off[~strip].max(), 0.0)) if (~strip).any() else 0.0, 0.5)
		# the lip over the flaps' forward ends (layout.nacelle end), round its
		# upper half from the V's wall to the nacelle's widest line, half an
		# inch aft of their start: the least the skin stands outside the
		# flaps, along its facets (on the circle itself the alternate flaps
		# showed through it in teeth)
		station = nozzle["start"] + 0.5
		axis = value(e["buttline"]) * 12 - (station - value(F["reference"]["station"])) * math.tan(math.radians(value(e["angle"])))

		def round_axis(names):
			# the right side's cut, along its segments, as (up, out) from the axis
			cut = jet.cut(names, np.array([station, 0.0, 0.0]), np.array([1.0, 0.0, 0.0])).reshape(-1, 2, 3)
			p = (cut[:, :1, :] + (cut[:, 1:, :] - cut[:, :1, :]) * np.linspace(0.0, 1.0, 11)[None, :, None]).reshape(-1, 3)
			p = p[p[:, 2] > 0]
			return np.c_[p[:, 1] - nozzle["waterline"], p[:, 2] - axis]

		skin_ = round_axis(["fuselage"])
		# the skin, not the tailpipe (layout.burner)
		reach = np.hypot(skin_[:, 0], skin_[:, 1])
		skin_ = skin_[(reach < F["layout"]["nacelle"]["end"]["radius"] + 1.0) & (reach > F["layout"]["petals"]["tailpipe"] + 0.5)]
		least = lip(skin_, round_axis(sorted(n for n in jet.parts() if n.startswith("nozzle_right_petal_"))), range(-60, 96, 2))
		if np.isnan(least):
			raise KeyError("no lip over the right nozzle's flaps")
		yield result("shape.tail", "nacelle's lip over its flaps' forward ends: the least it stands outside them round its upper half", 0.1, least, 0.08)
		# the V's skin, from the speedbrake's aft edge to an inch short of the
		# end and inside the nacelles' tops, folds no sharper than its floor's
		# edges (the union of the body and the nacelles left a groove along
		# each of the strip's edges at FS 680-684, and twisted the facets
		# between 60-100 deg)
		v = skin[(skin[..., 0].min(1) > F["layout"]["speedbrake"]["back"]) & (skin[..., 0].max(1) <= end - 1.0 + 1e-3) & (np.abs(skin[..., 2]).max(1) < 16.0) & (skin[..., 1].min(1) > nozzle["waterline"] + 4.0)]
		yield result("shape.tail", "the V's skin behind the speedbrake: its sharpest fold between neighbouring faces (its floor's edges turn up to 45 deg)", 0.0, folds(v), 45.0, "deg")

	yield from guard("shape.tail", "tail", tail)

	# The forebody's keel where the photos' lower outline puts it (layout.belly)
	def belly():
		skin = jet.points(["fuselage"]).reshape(-1, 3, 3)
		for station, waterline in F["layout"]["belly"]["keel"][1:-1]:
			low = float(lines(skin, "below", np.array([station - 0.5, station, station + 0.5]), np.array([-0.5, 0.0, 0.5]))[1, 1])
			yield result("layout.belly", f"keel at FS {station:g} (the photos' lower outline)", waterline, low, 0.4, "WL in")

	yield from guard("layout.belly", "belly", belly)

	# Fittings
	def fittings():
		g = F["fittings"]["gun"]
		muzzle = FRAME.source(jet.document["points"]["gun"]["muzzle"])
		yield result("fittings.gun", "gun muzzle station", g["station"], muzzle[0], 1.0, "FS in")
		q = jet.cut(["fuselage", "gun_fairing"], [g["station"], 100, 0], [1, 0, 0])
		yield result("fittings.gun", "gun muzzle on the top centreline", q[:, 1].max(), muzzle[1], 0.5, "WL in")
		pr = F["layout"]["probe"]
		door = jet.points(["probe_door"])
		yield result("layout.probe", "probe door's aft end", pr["to"], door[:, 0].max(), 0.1, "FS in")
		# the door lies on the skin: no corner more than an inch outside the fuselage's section there
		worst = 0.0
		for s in np.linspace(pr["seam"][1][1] + 2, pr["to"] - 2, 8):
			body = jet.cut(["fuselage"], [s, 100, 0], [1, 0, 0])
			centre = np.array([(body[:, 1].max() + body[:, 1].min()) / 2, 0.0])
			d = jet.cut(["probe_door"], [s, 100, 0], [1, 0, 0])
			for wl, bl in d[:, 1:]:
				theta = math.atan2(bl, wl - centre[0])
				rays = body[:, 1:] - centre
				angle = np.arctan2(rays[:, 1], rays[:, 0])
				skin = np.linalg.norm(rays[np.argmin(np.abs(angle - theta))])
				worst = max(worst, math.hypot(wl - centre[0], bl) - skin)
		yield result("layout.probe", "probe door's height above the skin", 0.3, worst, 0.7)
		# the skin opened ahead of the door for the stowed nozzle, closed by a
		# door of its own from the opening's forward end to the seam; the stowed
		# probe within it
		forward = jet.points(["probe_door_forward"])
		yield result("layout.probe", "probe's forward door's forward end, the opening's", pr["opening"], forward[:, 0].min(), 0.1, "FS in")
		probe = jet.points(["probe"])
		# what stands in its trough under it: each finish's box, and its room
		lock, met = pr["lock"], {m: FRAME.source(jet.model.parts(verify.pose(jet.joints, {}), materials=(m,)).get("probe_lock", np.full((1, 3, 3), np.nan)).reshape(-1, 3)) for m in ("red", "white")}
		drum = lock["drum"]
		foot = footings(met["red"], [(s, b) for s in lock["bracket"]["stations"] for b in lock["bracket"]["buttlines"]], lock["bracket"]["waterlines"][0], FRAME.source(jet.tris(["well_probe"]).reshape(-1, 3)).reshape(-1, 3, 3))
		for end, of in (("least", np.min), ("most", np.max)):
			yield result("layout.probe", f"probe's lock: its bracket's foot over the trough's floor, the {end}", 0.05, float(of(foot)), 0.03, "in")
		yield result("layout.probe", "probe's lock: its red parts' waterlines, to", drum["at"][1] + drum["diameter"] / 2, float(met["red"][:, 1].max()), 0.05, "WL in")
		for what, finish, axis, low, high in [(f"white block's {w}", "white", k, *lock["block"][w]) for k, w in enumerate(("stations", "waterlines", "buttlines"))] + [
			("red parts' buttlines", "red", 2, min(lock["bracket"]["buttlines"][0], drum["at"][2] - drum["length"] / 2), max(lock["bracket"]["buttlines"][1], drum["at"][2] + drum["length"] / 2))]:
			for end, want, got in (("from", low, met[finish][:, axis].min()), ("to", high, met[finish][:, axis].max())):
				yield result("layout.probe", f"probe's lock: its {what}, {end}", want, float(got), 0.05, ("FS", "WL", "BL")[axis] + " in")
		held = np.concatenate(list(met.values()))
		room = min(float(closest(held, FRAME.source(jet.model.parts(verify.pose(jet.joints, {"probe": t}))["probe"].reshape(-1, 3)).reshape(-1, 3, 3)).min()) for t in (0.0, 0.05, 0.1, 0.2))
		yield result("layout.probe", "probe's lock: its room to the probe as it stows, short of an inch", 0.0, max(0.0, 1.0 - room), 0.0, "in")
		yield result("layout.probe", "stowed probe reaching ahead of the skin's opening", 0.0, max(0.0, pr["opening"] - probe[:, 0].min()), 0.01)
		# both doors' edges where the photos put them, cut across at each knot
		# (a third of an inch inside the door's own ends), and the seam between
		# them at each of its knots, from both its sides
		for part, node_, name in (("door", "probe_door", "probe door"), ("forward", "probe_door_forward", "probe's forward door")):
			for edge, side in (("upper", np.min), ("lower", np.max)):
				knots = pr[part][edge]
				for s in np.clip([k[0] for k in knots], knots[0][0] + 0.33, knots[-1][0] - 0.33):
					cut = jet.cut([node_], [s, 100, 0], [1, 0, 0])
					yield result("layout.probe", f"{name}'s {edge} edge at FS {s:.1f}", float(np.interp(s, *zip(*knots))), float(side(cut[:, 2])) if len(cut) else math.nan, 0.2, "BL in")
			points = forward if part == "forward" else door
			for bl, station in pr["seam"][0 if part == "forward" else 1 :]:
				# its own corner there: the furthest toward the other door
				near = points[np.abs(points[:, 2] - bl) < 0.75, 0]
				near = near[np.abs(near - station) < 3]
				yield result("layout.probe", f"{name}'s edge at the seam, BL {bl:g}", station, (near.max() if part == "forward" else near.min()) if len(near) else math.nan, 0.25, "FS in")
		# the angle-of-attack probes: each its dark ring on the skin, and the bare
		# metal probe straight out of it, tapering the whole way to a blunt tip:
		# its diameters read square to its own axis, out from the skin on it
		aoa = F["layout"]["aoa"]
		width, thick = aoa["foot"]
		for name in ("aoa_left", "aoa_right"):
			worn = lambda finish: FRAME.source(jet.model.parts(verify.pose(jet.joints, {}), materials=(finish,)).get(name, np.zeros((0, 3, 3))).reshape(-1, 3))
			ring, c = np.unique(np.round(worn("rubber"), 4), axis=0), np.unique(np.round(worn("paint"), 4), axis=0)
			if not len(ring) or not len(c):
				raise KeyError(f"{name}: no probe in a dark ring")
			along = np.linalg.svd(c - c.mean(0))[2][0]
			tip = c[np.argmax(np.abs(c[:, 2]))]
			along = -along if (tip - c.mean(0)) @ along < 0 else along
			# its axis through the middles of its first and last whole rings: the
			# corners' own mean lies off it, some hidden in the skin and gone
			for _ in range(3):
				order = np.argsort(c @ along)
				whole = [c[k].mean(0) for k in np.split(order, np.flatnonzero(np.diff((c @ along)[order]) > 0.05) + 1) if len(k) == 20]
				along = whole[-1] - whole[0]
				along /= np.linalg.norm(along)
			middle = whole[-1]
			out = lambda p: (p - middle) @ along
			off = lambda p: np.linalg.norm(p - middle - np.outer(out(p), along), axis=1)
			start = middle + along * (out(tip[None])[0] + 1)
			d = first_hit(jet.tris(["fuselage"]), FRAME.model(start), FRAME.axes @ -along)
			skin = start - along * (d / FRAME.unit) if d is not None else np.full(3, np.nan)
			s, r = out(c) - out(skin[None])[0], off(c)
			yield result("layout.aoa", f"{name}'s station", aoa["station"], skin[0], 0.3, "FS in")
			yield result("layout.aoa", f"{name}'s waterline", aoa["waterline"], skin[1], 0.3, "WL in")
			# the ring laid on the skin, square to it, not to the probe
			square = np.linalg.svd(ring - ring.mean(0))[2][2]
			square = -square if square @ along < 0 else square
			high = (ring - ring.mean(0)) @ square
			rim_ = ring[high > high.max() - 0.01]
			flat = ring - rim_.mean(0) - np.outer((ring - rim_.mean(0)) @ square, square)
			body = FRAME.source(jet.tris(["fuselage"]).reshape(-1, 3)).reshape(-1, 3, 3)
			beside = closest(rim_, body[np.abs(body - skin).max((1, 2)) < 12])
			yield result("layout.aoa", f"{name}'s dark ring across", width, 2 * float(np.linalg.norm(flat, axis=1).max()), 0.03)
			yield result("layout.aoa", f"{name}'s dark ring off the skin, its least round it", thick, float(beside.min()), 0.04)
			yield result("layout.aoa", f"{name}'s dark ring off the skin, its most round it", thick, float(beside.max()), 0.04)
			yield result("layout.aoa", f"{name} standing off the skin", aoa["cone"], float(s.max()), 0.15)
			for d, w in aoa["profile"][1:]:
				ring_ = r[np.abs(s - (thick + d)) < 0.02]
				yield result("layout.aoa", f"{name}'s diameter {d:g} in out", w, 2 * float(ring_.max()) if len(ring_) else 0.0, 0.03)
		# the pitot-static tubes: the photos' tip and strut, tm101724's extent
		pt, cited = F["layout"]["pitot"], F["fittings"]["pitot"]
		parts = jet.model.parts(verify.pose(jet.joints, {}), materials=("chrome",))
		plates = jet.model.parts(verify.pose(jet.joints, {}), materials=("rubber",))
		for name in ("pitot_left", "pitot_right"):
			p = jet.points([name])
			yield result("layout.pitot", f"{name} tip", pt["tip"][0], p[:, 0].min(), 0.5, "FS in")
			front = p[p[:, 0] < pt["tip"][0] + 0.5]
			yield result("layout.pitot", f"{name} tip's waterline", pt["tip"][1], (front[:, 1].min() + front[:, 1].max()) / 2, 0.5, "WL in")
			yield result("layout.pitot", f"{name} tube's buttline", pt["buttline"], np.abs((front[:, 2].min() + front[:, 2].max()) / 2), 0.3, "BL in")
			metal = FRAME.source(parts[name].reshape(-1, 3)) if name in parts else np.full((1, 3), np.nan)
			yield result("layout.pitot", f"{name} strut's aft root", pt["root"][1], metal[:, 0].max(), 0.5, "FS in")
			yield result("fittings.pitot", f"{name} forward end", cited["from"], p[:, 0].min(), 1.0, "FS in")
			yield result("fittings.pitot", f"{name} aft end", cited["to"], p[:, 0].max(), 1.0, "FS in")
			# the tube's taper, its diameter across at each station of its
			# profile and where it holds the tube's diameter, ahead of the strut
			(point, end), (lead, trail) = pt["tip"], pt["foot"]
			for d, width in [(d, w) for d, w in pt["profile"] if d > 0] + [((lead - point) - 0.4, pt["tube"])]:
				q = jet.cut([name], [point + d, 100, 0], [1, 0, 0])
				got = np.ptp(q[:, 1]) if len(q) else math.nan
				yield result("layout.pitot", f"{name} tube's diameter {d:g} in aft of its tip", width, got, 0.05)
			# the tube's aft end at the strut's trailing foot, and the strut's
			# chord halfway down, between its root's and its foot's
			axis = end + pt["rise"]
			tube = metal[metal[:, 1] < axis + pt["tube"] / 2 + 0.05]
			yield result("layout.pitot", f"{name} tube's aft end", trail, tube[:, 0].max() if len(tube) else math.nan, 0.2, "FS in")
			middle = (pt["waterline"] + axis) / 2
			q = jet.cut([name], [170, middle, 0], [0, 1, 0])
			q = q[q[:, 0] < pt["root"][1] + 1] if len(q) else q
			yield result("layout.pitot", f"{name} strut's leading edge halfway down", (pt["root"][0] + lead) / 2, q[:, 0].min() if len(q) else math.nan, 0.4, "FS in")
			yield result("layout.pitot", f"{name} strut's trailing edge halfway down", (pt["root"][1] + trail) / 2, q[:, 0].max() if len(q) else math.nan, 0.4, "FS in")
			# the dark plate round its root laid on the skin, a pin's height off it
			outline = np.array(pt["plate"])
			flange = FRAME.source(plates[name].reshape(-1, 3)) if name in plates else np.full((1, 3), np.nan)
			yield result("layout.pitot", f"{name} plate's forward end", outline[:, 0].min(), flange[:, 0].min(), 0.2, "FS in")
			yield result("layout.pitot", f"{name} plate's aft end", outline[:, 0].max(), flange[:, 0].max(), 0.2, "FS in")
			yield result("layout.pitot", f"{name} plate off the skin, its furthest", 0.15, aloft(plates.get(name, np.zeros((0, 3, 3))), jet.tris(["fuselage"])), 0.05)
		# the fairings on each side, the photos' own: each one's ends, middle and
		# width, how fast it narrows toward its ends and how far it stands off
		# the skin; the ECM covers against tm101724's too
		ecm, blisters = F["fittings"]["ecm"], F["layout"]["blisters"]
		for side in ("left", "right"):
			for key, spec in blisters.items():
				if not isinstance(spec, dict):
					continue
				name = f"fairing_upper_{side}" if key == "upper" else f"fairings_{side}"
				p, wl, middle, length = jet.points([name]), spec["waterline"], (spec["from"] + spec["to"]) / 2, spec["to"] - spec["from"]
				q = p[(p[:, 0] > spec["from"] - 1) & (p[:, 0] < spec["to"] + 1) & (np.abs(p[:, 1] - wl) < spec["width"])]
				if not len(q):
					raise KeyError(f"{name}: no {key} fairing")
				yield result("layout.blisters", f"{name} {key} fairing's forward end", spec["from"], q[:, 0].min(), 0.3, "FS in")
				yield result("layout.blisters", f"{name} {key} fairing's aft end", spec["to"], q[:, 0].max(), 0.3, "FS in")
				yield result("layout.blisters", f"{name} {key} fairing's middle", wl, (q[:, 1].min() + q[:, 1].max()) / 2, 0.3, "WL in")
				girth = {}
				for u in (0.0, -0.7, 0.7):
					cut = jet.cut([name], [middle + u * length / 2, 100, 0], [1, 0, 0])
					cut = cut[np.abs(cut[:, 1] - wl) < spec["width"]] if len(cut) else np.zeros((1, 3))
					foot = cut[[np.argmin(cut[:, 1]), np.argmax(cut[:, 1])]]
					girth[u] = float(np.linalg.norm(foot[1] - foot[0]))
					if u == 0:
						top = cut[np.argmax(np.abs(cut[:, 2]))]
						body = jet.cut(["fuselage"], [middle, 100, 0], [1, 0, 0])
						beside = body[np.sign(body[:, 2]) == np.sign(top[2])]
						proud = abs(top[2]) - np.abs(beside[np.argmin(np.abs(beside[:, 1] - top[1])), 2])
						yield result("layout.blisters", f"{name} {key} fairing standing off the skin", spec["proud"], proud, 0.2)
						if key == "ecm":
							yield result("fittings.ecm", f"{name} ECM cover standing off the skin", ecm["proud"], proud, 0.3)
				yield result("layout.blisters", f"{name} {key} fairing's width", spec["width"], girth[0.0], 0.2)
				for u in (-0.7, 0.7):
					yield result("layout.blisters", f"{name} {key} fairing's width 0.7 of the way to its {'aft' if u > 0 else 'forward'} end, a share of its middle's", 1 - 0.7 ** (spec.get("aft", spec["power"]) if u > 0 else spec["power"]), girth[u] / max(girth[0.0], 1e-6), 0.06, "share")
				if key == "ecm":
					yield result("fittings.ecm", f"{name} ECM cover's middle", ecm["station"], (q[:, 0].min() + q[:, 0].max()) / 2, 0.6, "FS in")
					yield result("fittings.ecm", f"{name} ECM cover's length", ecm["length"], np.ptp(q[:, 0]), 0.6)
					yield result("fittings.ecm", f"{name} ECM cover's width", ecm["width"], girth[0.0], 0.3)
		# the formation light strips
		f = F["layout"]["formation"]
		for name in ("formation_left", "formation_right"):
			p = jet.points([name])
			yield result("layout.formation", f"{name} forward end", f["from"], p[:, 0].min(), 0.5, "FS in")
			yield result("layout.formation", f"{name} aft end", f["to"], p[:, 0].max(), 0.5, "FS in")
			yield result("layout.formation", f"{name} middle", f["waterline"], (p[:, 1].min() + p[:, 1].max()) / 2, 0.5, "WL in")
			yield result("layout.formation", f"{name} height", f["height"], p[:, 1].max() - p[:, 1].min(), 0.4)
			count, gaps = panels_along(p.reshape(-1, 3, 3), np.array([1.0, 0.0, 0.0]))
			yield result("layout.formation", f"{name}'s panels", f["panes"], count, 0, "panels")
			yield result("layout.formation", f"{name}'s gaps between its panels", f["gap"], float(np.mean(gaps)) if gaps else 0.0, 0.1, "in")
		yield from gun_fairing(jet)
		# the simple cockpit (the detailed one's pieces, from the cockpit
		# photos) against what the exterior's photos see of it through the
		# canopy: the seat's headbox, the HUD frame's tops and the helmet. The
		# tolerances are the cockpit's precision tiers (the plan's step 6:
		# the seat to 0.5 in, the HUD to 0.1 in) widened by the exterior's
		# rays' own misses there (0.1-1.8 in)
		ck = F["layout"]["cockpit"]
		panels = jet.points(["cockpit_panels"])
		box = ck["headbox"]
		near = panels[(panels[:, 0] > min(p[0] for p in box) - 6) & (panels[:, 0] < max(p[0] for p in box) + 1) & (np.abs(panels[:, 2]) < ck["widths"]["headbox"] + 2) & (panels[:, 1] > box[0][1])]
		breakers = F["layout"]["panel"]["seat"]["headbox"].get("breakers")
		inboard = near if not breakers else near[np.abs(near[:, 2]) < ck["widths"]["headbox"] - breakers.get("inset", 0.03) - breakers["thickness"] - 0.1]   # the top itself, inboard of the canopy breakers rising at its corners
		yield result("layout.cockpit", "seat's headbox top", max(p[1] for p in box), inboard[:, 1].max(), 0.6, "WL in")
		head = near[near[:, 1] > max(p[1] for p in box) - 0.5]   # its top face, above the headrest pad's top (0.7 in under it)
		yield result("layout.cockpit", "seat's headbox top's front", box[1][0], head[:, 0].min(), 0.8, "FS in")
		yield result("layout.cockpit", "seat's headbox top's aft end", box[2][0], head[:, 0].max(), 0.8, "FS in")
		yield result("layout.cockpit", "seat's headbox top, either side", ck["widths"]["headbox"], float(np.abs(head[:, 2]).max()), 0.6, "BL in")
		# the helmet: the figure's head is placed by the photos' helmet, its
		# shell's back and top on theirs (cockpit.py figure()). Its top holds
		# to a tenth; its back is read off the section at the helmet's middle
		# height, clear of the neck and shoulders under it, where the shell's
		# curve and facets stand up to 0.15 in inside its widest. Its front is
		# the head's, the visor's and the mask's own size from there, and the
		# photos' pilots, whoever flew that day, spread 1.4-3 in fore and aft
		# (layout.cockpit helmet's where): that tolerance is the spread. All
		# are read within 3 in of the centreline, the helmet's own breadth
		# there: the harness's risers rise to the headbox either side of it
		pilot = jet.points(["pilot"])
		pilot = pilot[np.abs(pilot[:, 2]) < 3.0]
		helmet = pilot[pilot[:, 1] > ck["helmet"]["bottom"] + 1.0]
		middle = (ck["helmet"]["top"] + ck["helmet"]["bottom"]) / 2
		crown = pilot[pilot[:, 1] > middle]
		section = jet.cut(["pilot"], [0.0, middle, 0.0], [0, 1, 0])
		section = section[np.abs(section[:, 2]) < 3.0] if len(section) else section
		yield result("layout.cockpit", "helmet's top", ck["helmet"]["top"], pilot[:, 1].max(), 0.1, "WL in")
		yield result("layout.cockpit", "helmet's front", ck["helmet"]["front"], helmet[:, 0].min(), 3.0, "FS in")
		yield result("layout.cockpit", "helmet's back", ck["helmet"]["back"], section[:, 0].max() if len(section) else math.nan, 0.25, "FS in")
		# the pilot (layout.pilot): his helmet clear of the seat's headrest
		# pad, its front `thickness` ahead of the headbox's raked face from
		# its bottom to its top and `half` either side: how far any point of
		# the helmet over the pad's height passes behind the pad's front
		hb = F["layout"]["panel"]["seat"]["headbox"]
		pad = hb["headrest"]
		low, high = hb["front"] if isinstance(hb["front"], list) else (hb["front"], hb["front"])
		over = crown[(crown[:, 1] > pad["bottom"]) & (crown[:, 1] < pad["top"]) & (np.abs(crown[:, 2]) < pad["half"])]
		front = low + (high - low) * (over[:, 1] - hb["bottom"]) / (hb["top"] - hb["bottom"]) - pad["thickness"]
		yield result("layout.pilot", "pilot's helmet passing into the seat's headrest", 0.0, max(0.0, float((over[:, 0] - front).max())) if len(over) else math.nan, 0.0, "in")
		# and his neck and collar a quarter inch or more ahead of the back
		# pad: how far short of that any section of him from the pad's head up
		# to the headrest comes, off the pad's face's foot-to-head line carried
		# on up (sections, a plain neck having no points between its ends)
		(f0, w0), (f1, w1) = (F["layout"]["panel"]["seat"]["back"][k] for k in ("foot", "head"))
		neck = [jet.cut(["pilot"], [0.0, w, 0.0], [0, 1, 0]) for w in np.linspace(w1, pad["bottom"], 9)[1:-1]]
		neck = np.concatenate([s.reshape(-1, 3)[np.abs(s.reshape(-1, 3)[:, 2]) < 3.0] for s in neck])
		yield result("layout.pilot", "pilot's neck short of a quarter inch ahead of the seat's back pad", 0.0, max(0.0, 0.25 + float((neck[:, 0] - (f0 + (f1 - f0) * (neck[:, 1] - w0) / (w1 - w0))).max())) if len(neck) else math.nan, 0.0, "in")
		# his surface map: read at the middle of each of his faces, the visor
		# as shiny and the suit as dull as their finishes' roughness
		# (layout.panel paint surface), the shiniest and the median of them;
		# a painted build that lost the map wears one roughness all over
		if atlas(jet.path, "pilot") is not None:
			given = F["layout"]["panel"]["paint"]["surface"]["roughness"]
			sheen = atlas(jet.path, "pilot", True, "metallicRoughnessTexture")
			worn = [math.nan]
			_, uvs = jet.textured(("pilot",))
			if sheen is not None:
				u, v = np.clip(uvs.mean(1), 0, 1).T
				worn = sheen[np.minimum((v * sheen.shape[0]).astype(int), sheen.shape[0] - 1), np.minimum((u * sheen.shape[1]).astype(int), sheen.shape[1] - 1), 1]
			yield result("layout.pilot", "pilot's visor's roughness", given["visor"], float(np.quantile(worn, 0.01)), 0.06, "")
			yield result("layout.pilot", "pilot's suit's roughness", given["suit"], float(np.median(worn)), 0.06, "")
			# and no part of him wearing another's paint: his atlas's texels two
			# of his faces share, but for the odd one at a sliver's rounding
			yield result("layout.pilot", "pilot's texels two of his faces share", 0, overlaid(uvs, F["layout"]["pilot"]["paint"]["atlas"]), 20, "")
		# the HUD frame's forward top corners, which the exterior's photos
		# mark: the posts' bars within 3 in ahead of them and 2.5 in aft, the
		# highest of those and the ones within half an inch of it
		station, top = ck["hud"]
		frame = panels[(panels[:, 0] > station - 3) & (panels[:, 0] < station + 2.5) & (np.abs(panels[:, 2]) < ck["widths"]["hud"] + 1.5) & (panels[:, 1] > top - 3)]
		tops = frame[frame[:, 1] > frame[:, 1].max() - 0.5]
		yield result("layout.cockpit", "HUD frame's forward top corners' height", top, frame[:, 1].max(), 0.6, "WL in")
		yield result("layout.cockpit", "HUD frame's forward top corners' station", station, tops[:, 0].min(), 0.6, "FS in")
		yield result("layout.cockpit", "HUD frame's posts off the centreline", ck["widths"]["hud"], float(np.abs(tops[:, 2]).max()), 0.4, "BL in")
		# the cockpit lies under the canopy: nothing of it, nor of what the
		# canopy carries, stands outside the fuselage's and canopy's sections,
		# from the windscreen to the partition behind the seat (layout.panel
		# surfaces partition, its foot at FS 319.5) and through it to its top
		held = [n for n in ("cockpit_panels", "cockpit_canopy", "cockpit_combiner", "canopy_actuator", "canopy_actuator_tube", "pilot") if n in jet.model.index]
		inside = 0.0
		for s in [*np.arange(220.0, 320.0, 2.0), 319.55, 320.5, 321.4, 322.2]:
			hull = jet.cut(["fuselage", "canopy", "windscreen"], [s, 100, 0], [1, 0, 0])
			parts = jet.cut(held, [s, 100, 0], [1, 0, 0])
			if len(hull) and len(parts):
				inside = max(inside, outside(hull, parts))
		yield result("layout.cockpit", "cockpit standing outside the fuselage and canopy", 0.0, inside, 0.05)
		# and what the canopy carries, its bow frame above all, through the
		# canopy's skin about the bow, where the photos look closest: 0.008 in
		# through it drew black slivers at the front corners (stations a
		# quarter inch apart: it stood out between the ones above)
		proud = 0.0
		for s in np.arange(236.0, 244.01, 0.25):
			hull, parts = (jet.cut(names, [s, 100, 0], [1, 0, 0]) for names in (["fuselage", "canopy", "windscreen"], ["cockpit_canopy"]))
			if len(hull) and len(parts):
				proud = max(proud, outside(hull, parts))
		yield result("layout.cockpit", "canopy's inside frame standing out through its skin at the bow", 0.0, proud, 0.003)
		# nothing behind the seat opens into the fuselage: rays straight down
		# from under the canopy's glass (WL 150) over FS 279-317 and BL -12 to
		# 12 each meet the cockpit (the deck, or the equipment on it) at the
		# deck's height or above; open, they fell 42 in to the nose wheel
		# well's roof. Aft of there, to the glass's end, from WL 154 onto the
		# partition's lean or the fixed skin behind it
		deck = F["layout"]["panel"]["surfaces"]["deck"]["a"][0][1]
		tris = jet.tris(["cockpit_panels", "fuselage"])
		down = FRAME.axes @ np.array([0.0, -1.0, 0.0])
		lowest = math.inf
		for s, top in [*((s, 150.0) for s in np.arange(279.0, 318.0, 2.0)), *((s, 154.0) for s in np.arange(318.5, 322.5, 0.5))]:
			for b in np.arange(-12.0, 12.5, 2.0):
				d = first_hit(tris, FRAME.model(np.array([s, top, b])), down)
				lowest = min(lowest, top - d / FRAME.unit if d is not None else -math.inf)
		yield result("layout.cockpit", "lowest a ray straight down from under the canopy behind the seat falls", deck, lowest, 0.15, "WL in")
		# the formation strips on the fins' and nacelles' faces and on the
		# wingtip launchers' adapters, above the rail and below it
		# (layout.strips), and the lenses on the fins, the LEX's edges and the
		# right fin's pod (layout.lights): each flush on the built face where
		# the photos put it, so a buttline off the photos' is the face's, not
		# the strip's
		st, lamps = F["layout"]["strips"], F["layout"]["lights"]["points"]
		for side, sign in (("left", -1), ("right", 1)):
			for key in ("fin", "body", "tip", "undertip"):
				p = jet.points([f"formation_{key}_{side}"])
				ends = np.array(st[key], float) * [1, 1, sign]
				middle = ends.mean(axis=0)
				axis = (ends[1] - ends[0]) / np.linalg.norm(ends[1] - ends[0])
				centre = (p.min(axis=0) + p.max(axis=0)) / 2
				# along the face where the photos put it; the face itself (the
				# buttline) within the rays' own misses, up to 2.1 in
				for i, word, tolerance in ((0, "FS", 0.8), (1, "WL", 0.8), (2, "BL", 2.0)):
					yield result("layout.strips", f"{key} strip's middle on the {side}" + (", the face it stands on" if word == "BL" else ""), middle[i], centre[i], tolerance, f"{word} in")
				along = (p - middle) @ axis
				yield result("layout.strips", f"{key} strip's length on the {side}", float(np.linalg.norm(ends[1] - ends[0])), float(along.max() - along.min()), 0.8, "in")
				if key in ("fin", "body"):
					count, gaps = panels_along(p.reshape(-1, 3, 3), axis)
					yield result("layout.strips", f"{key} strip's panels on the {side}", st["panes"], count, 0, "panels")
					yield result("layout.strips", f"{key} strip's gaps between its panels on the {side}", st["gaps"], float(np.mean(gaps)) if gaps else 0.0, 0.1, "in")
				if key in st["gap"]:
					# a tip strip's edge against the LAU-7's nearer edge, at the
					# strip's middle: the gap the photos show within themselves
					# the rail's edge where a vertical line through its middle
					# meets it at the strip's middle station (the rail
					# outboard of the adapter's faces); the strip's own edge
					rail = jet.points([f"rail_{1 if sign < 0 else 9}"]).reshape(-1, 3, 3)
					body = rail[(np.abs(rail[..., 2]) > 227.5).all(-1)].reshape(-1, 3)
					column = vertical(rail, middle[0], (body[:, 2].min() + body[:, 2].max()) / 2)
					near = p[np.abs(p[:, 0] - middle[0]) < 1.0]
					gap = near[:, 1].min() - column.max() if key == "tip" else column.min() - near[:, 1].max()
					yield result("layout.strips", f"{key} strip's gap to the wingtip rail's {'top' if key == 'tip' else 'bottom'} edge on the {side}", st["gap"][key], float(gap), 0.3, "in")
			# the strobes on the fins' faces (the buttline the face's), the position
			# lights under the LEX's edges (the waterline the face's)
			# and the position lights on the underwing fairings' noses, cast aft
			# and up onto them (both the station and the height the nose's)
			for key, faces in ((f"strobe_{side}", (2,)), (f"position_lex_{side}", (2,)), (f"position_fold_{side}", (0, 1))):
				p = jet.points([f"lamp_{key}"])
				centre = (p.min(axis=0) + p.max(axis=0)) / 2
				at = np.array(lamps[key]["at"], float)
				for i, word in enumerate(("FS", "WL", "BL")):
					yield result("layout.strips", f"{key} lens" + (", the face it stands on" if i in faces else ""), at[i], centre[i], 2.0 if i in faces else 0.8, f"{word} in")
			# each flush lens and strip whole on its face, none of it under the
			# skin it stands on
			for part, carrier in ((f"formation_fin_{side}", f"fin_{side}"), (f"formation_body_{side}", "fuselage"),
					(f"lamp_strobe_{side}", f"fin_{side}"), (f"lamp_position_lex_{side}", f"lex_{side}")):
				yield result("layout.strips", f"{part}'s outer face under the skin it stands on, its share", 0.0, buried(jet, part, carrier, np.array([0.0, 0.0, float(sign)])), 0.02, "share")
		# the fairings under the outer panels (layout.wing_fairing): their tips,
		# their buttline and width at the widest, their depth under the wing
		# ahead of the aileron's hinge
		uw = F["layout"]["wing_fairing"]
		body, tail = jet.points(["fairing_wing_right"]), jet.points(["fairing_aileron_right"])
		yield result("layout.wing_fairing", "front tip", uw["front"][0], body[:, 0].min(), 1.0, "FS in")
		yield result("layout.wing_fairing", "aft tip", uw["aft"][0], tail[:, 0].max(), 1.0, "FS in")
		middle = (uw["front"][0] + uw["aft"][0]) / 2
		c = jet.cut(["fairing_wing_right", "fairing_aileron_right"], [middle, 0, 0], [1, 0, 0])
		if not len(c):
			raise KeyError(f"no underwing fairing at FS {middle}")
		yield result("layout.wing_fairing", "width at its middle", uw["width"], c[:, 2].max() - c[:, 2].min(), 0.5, "in")
		yield result("layout.wing_fairing", "buttline at its middle", (uw["front"][2] + uw["aft"][2]) / 2, (c[:, 2].max() + c[:, 2].min()) / 2, 0.5, "BL in")
		station = uw["front"][0] + uw["nose"] + 4.0
		c, wing = jet.cut(["fairing_wing_right"], [station, 0, 0], [1, 0, 0]), jet.cut(["wing_outer_right", "flap_leading_outer_right"], [station, 0, 0], [1, 0, 0])
		across = (uw["front"][2] + uw["aft"][2]) / 2
		a_, b_ = wing[0::2], wing[1::2]
		hit = (a_[:, 2] - across) * (b_[:, 2] - across) < 0
		if not len(c) or not hit.any():
			raise KeyError(f"no underwing fairing or wing at FS {station}")
		t = (across - a_[hit, 2]) / (b_[hit, 2] - a_[hit, 2])
		lower = float((a_[hit, 1] + (b_[hit, 1] - a_[hit, 1]) * t).min())
		yield result("layout.wing_fairing", f"depth under the wing at FS {station:g}", uw["depth"], lower - c[:, 1].min(), 1.0, "in")
		p = jet.points(["lamp_position_tail"])
		centre = (p.min(axis=0) + p.max(axis=0)) / 2
		yield result("layout.strips", "tail light's lens, on its pod's end, off where the photos put the light", 0.0, float(np.linalg.norm(centre - np.array(lamps["position_tail"]["at"], float))), 1.5, "in")
		# the spine's antennas and the small ones under the radome
		an = F["layout"]["antennas"]
		for key in ("dorsal", "spine"):
			p = jet.points([f"antenna_{key}"])
			corners = an[key]
			yield result("layout.antennas", f"{key} blade's tip", max(w for _, w in corners), p[:, 1].max(), 0.3, "WL in")
			tip = p[p[:, 1] > p[:, 1].max() - 0.3]
			yield result("layout.antennas", f"{key} blade's tip front", corners[3][0], tip[:, 0].min(), 0.4, "FS in")
			yield result("layout.antennas", f"{key} blade's tip aft", corners[2][0], tip[:, 0].max(), 0.4, "FS in")
			yield result("layout.antennas", f"{key} blade on the centreline", 0.0, (p[:, 2].min() + p[:, 2].max()) / 2, 0.1, "BL in")
		# the fairings on the spine's shoulders: along each its ends, how high
		# its crest stands off the skin (a line down through its middle), where
		# that is highest, and its width across its foot there
		shoulder = an["shoulder"]
		for side, sign in (("left", -1), ("right", 1)):
			p = jet.points([f"antenna_shoulder_{side}"])
			first, last = shoulder["along"][0], shoulder["along"][-1]
			yield result("layout.antennas", f"{side} shoulder fairing's forward end", first[0], p[:, 0].min(), 0.4, "FS in")
			yield result("layout.antennas", f"{side} shoulder fairing's aft end", last[0], p[:, 0].max(), 0.4, "FS in")
			crest = max(shoulder["along"], key=lambda a: a[2])
			station, height, width = hump(jet.points(["fuselage"]).reshape(-1, 3, 3), p.reshape(-1, 3, 3), sign, shoulder)
			yield result("layout.antennas", f"{side} shoulder fairing's crest off the skin", shoulder["proud"], height, 0.4, "in")
			yield result("layout.antennas", f"{side} shoulder fairing's crest", crest[0], station, 1.0, "FS in")
			yield result("layout.antennas", f"{side} shoulder fairing's width across its foot", shoulder["width"], width, 0.5, "in")
			seal = jet.points([f"antenna_seal_{side}"])
			yield result("layout.antennas", f"{side} shoulder fairing's sealant ahead of its forward end", shoulder["seal"], float(p[:, 0].min() - seal[:, 0].min()), 0.25, "in")
		# the blade under the forward fuselage, off the centreline
		p = jet.points(["antenna_ventral"])
		corners = an["ventral"]
		yield result("layout.antennas", "ventral blade's tip", min(c[1] for c in corners), p[:, 1].min(), 0.3, "WL in")
		# the tip's edge slopes 0.3 in, and the slab stands 0.4 in through
		tip = p[p[:, 1] < max(c[1] for c in corners[2:]) + 0.2]
		yield result("layout.antennas", "ventral blade's tip front", corners[3][0], tip[:, 0].min(), 0.4, "FS in")
		yield result("layout.antennas", "ventral blade's tip aft", corners[2][0], tip[:, 0].max(), 0.4, "FS in")
		yield result("layout.antennas", "ventral blade's tip off the centreline", (corners[2][2] + corners[3][2]) / 2, float(tip[:, 2].mean()), 0.4, "BL in")
		base = p[p[:, 1] > p[:, 1].max() - 1.3]
		yield result("layout.antennas", "ventral blade's base off the centreline", (corners[0][2] + corners[1][2]) / 2, float(base[:, 2].mean()), 0.4, "BL in")
		# the total temperature probe on the left side: its head, what lies at
		# or below the head's axis (the strut ends on the axis), and its strut,
		# what stands clear of the head above it
		t = F["layout"]["temperature"]
		(fs, wl, bl), (hs, hw, hb) = t["foot"], t["head"]
		radius = t["diameter"] / 2
		p = jet.points(["temperature"])
		head = p[p[:, 1] < hw + 0.01]
		yield result("layout.temperature", "total temperature probe's head, its front", hs - t["length"] / 2, head[:, 0].min(), 0.05, "FS in")
		yield result("layout.temperature", "total temperature probe's head, its aft end", hs + t["length"] / 2, head[:, 0].max(), 0.05, "FS in")
		# across at the axis's level, where the strut is thinner than the head
		level = p[np.abs(p[:, 1] - hw) < 0.02]
		yield result("layout.temperature", "total temperature probe's head, its diameter", t["diameter"], float(np.ptp(level[:, 2])), 0.03, "in")
		yield result("layout.temperature", "total temperature probe's head, its bottom", hw - radius, p[:, 1].min(), 0.05, "WL in")
		yield result("layout.temperature", "total temperature probe's head, off the centreline", hb, float((head[:, 2].min() + head[:, 2].max()) / 2), 0.05, "BL in")
		strut = p[p[:, 1] > hw + radius + 0.1]
		yield result("layout.temperature", "total temperature probe's strut, its chord", t["chord"], float(strut[:, 0].max() - strut[:, 0].min()), 0.05, "in")
		# its thickness square to its chord (along the stations) and its span
		# (from the foot to the head)
		across = np.cross([1.0, 0.0, 0.0], np.subtract(t["head"], t["foot"]))
		yield result("layout.temperature", "total temperature probe's strut, its thickness", t["thickness"], float(np.ptp(strut @ (across / np.linalg.norm(across)))), 0.03, "in")
		# the foot on the left side's skin: the fuselage met from outboard at
		# the foot's station and waterline
		body = FRAME.source(jet.tris(["fuselage"]).reshape(-1, 3)).reshape(-1, 3, 3)
		k, bary = hits(body, np.array([[fs, wl, -60.0]]), np.array([0.0, 0.0, 1.0]))
		yield result("layout.temperature", "total temperature probe's foot, the skin off the centreline there", bl, float(body[k[0], :, 2].mean()) if k[0] >= 0 else math.nan, 0.3, "BL in")
		yield result("layout.temperature", "total temperature probe's strut reaching the skin, its highest", wl, float(strut[:, 1].max()), 1.0, "WL in")
		dome = jet.points(["antenna_dome"])
		station, waterline, buttline, diameter, proud = an["dome"]
		yield result("layout.antennas", "dome's middle", station, (dome[:, 0].min() + dome[:, 0].max()) / 2, 0.5, "FS in")
		yield result("layout.antennas", "dome's side", buttline, (dome[:, 2].min() + dome[:, 2].max()) / 2, 1.0, "BL in")
		chin = jet.points(["antenna_chin"])
		line, low = np.array(an["chin"]["line"]), an["chin"]["foot"]
		yield result("layout.antennas", "chin fairing's forward end", line[0, 0], chin[:, 0].min(), 0.2, "FS in")
		body = chin[chin[:, 0] < line[-1, 0] + 0.5]
		yield result("layout.antennas", "chin fairing's aft end", line[-1, 0], body[:, 0].max(), 0.2, "FS in")
		yield result("layout.antennas", "chin fairing's width", an["chin"]["width"], np.ptp(body[:, 2]), 0.15)
		for st, wl in line[1:-1]:
			cut = jet.cut(["antenna_chin"], [st, 100, 0], [1, 0, 0])
			yield result("layout.antennas", f"chin fairing's lower line at FS {st:g}", wl, cut[:, 1].min() if len(cut) else math.nan, 0.12, "WL in")
		# the comb: each post reaching down to the foot, its faces there
		# within a tenth of its width of the photos' (it tapers), and nothing
		# between two posts
		feet = chin[(chin[:, 1] < low + 0.2) & (chin[:, 0] > line[-1, 0] + 0.5)]
		yield result("layout.antennas", "comb's lowest", low, feet[:, 1].min() if len(feet) else math.nan, 0.05, "WL in")
		for post in an["comb"]:
			mine = feet[(feet[:, 0] > post["from"] - 0.2) & (feet[:, 0] < post["to"] + 0.2)]
			yield result("layout.antennas", f"comb's post at FS {post['from']:g}, its middle", (post["from"] + post["to"]) / 2, (mine[:, 0].min() + mine[:, 0].max()) / 2 if len(mine) else math.nan, 0.05, "FS in")
			yield result("layout.antennas", f"comb's post at FS {post['from']:g}, its width fore and aft", (post["to"] - post["from"]) * (1 if post.get("square") else 0.9), np.ptp(mine[:, 0]) if len(mine) else 0.0, 0.05)
			feet = feet[(feet[:, 0] < post["from"] - 0.2) | (feet[:, 0] > post["to"] + 0.2)]
		yield result("layout.antennas", "comb's points off its posts", 0, len(feet), 0, "points")
		# the antenna pods on the fins' trailing edges, each the piece whose
		# middle stands nearest its own (none within 3 in reads as a miss), and
		# with them the cable cover on both faces and the vent under the strobe
		for name in ("pod_left", "pod_right"):
			every = [p for p in bodies(jet.points([name]))]
			middles = np.array([(p.min(0) + p.max(0)) / 2 for p in every]).reshape(-1, 3)
			c, v = F["layout"]["pods"]["cover"], F["layout"]["pods"]["vent"]
			base, rim, lamp = F["layout"]["pods"]["base"], F["layout"]["pods"]["rim"]["outer"], F["layout"]["lights"]["points"][name.replace("pod", "strobe")]["at"]
			lying = lambda rows: ([rows[0][0], rows[-1][0]], [min(b[1] for b in rows), max(b[2] for b in rows)])
			cant, side = math.radians(value(F["fin"]["cant"])), 1 if name == "pod_right" else -1

			def onto(points, station, level):
				# points as they stand on the fin at a station: stood()
				return stood(jet.cut([name.replace("pod", "fin")], [station, 100, 0], [1, 0, 0]).reshape(-1, 2, 3), cant, side)(points, level)
			bare = jet.model.parts(verify.pose(jet.joints, {}), materials=("dome",)).get(name, np.zeros((0, 3, 3)))
			bare = FRAME.source(bare.reshape(-1, 3))
			for what, stations, waterlines, face in (("outboard cable cover", c["outboard"]["stations"], c["outboard"]["waterlines"], 1), ("inboard cable cover", c["inboard"]["stations"], c["inboard"]["waterlines"], 2),
				("conduit", *lying(F["layout"]["pods"]["conduit"]["rows"]), 2), ("vent's body", v["stations"][1:], v["waterlines"], 1),
				("large pod's outboard base plate", *lying(base["rows"]), 1), ("large pod's inboard base plate", *lying(base["inboard"]), 2),
				("strobe's rim", [lamp[0] - rim[0] / 2, lamp[0] + rim[0] / 2], [lamp[1] - rim[1] / 2, lamp[1] + rim[1] / 2], 1),
				*((f"stub at FS {s['foot'][0]:g}", [s["foot"][0], s["top"][1]], [s["foot"][2], s["top"][2]], 2) for s in F["layout"]["pods"]["stubs"] if name[4:] in s["sides"])):
				near = [p for p in every if abs(p[:, 0].min() - stations[0]) < 0.6 and abs(p[:, 0].max() - stations[-1]) < 0.6 and abs(p[:, 1].min() - waterlines[0]) < 0.6 and abs(p[:, 1].max() - waterlines[1]) < 0.6]
				# on the face it lies on: none of it off the other one
				near = [p for p in near if onto(p, sum(stations[-2:]) / 2, sum(waterlines) / 2)[:, 3 - face].max() < 0]
				yield result("layout.pods", f"{name}: its {what} where the photo has it", 1, len(near), 0, "found")
			for k, place in enumerate(F["layout"]["pods"]["list"]):
				start, end, waterline, diameter = (place[q] for q in ("front", "aft", "waterline", "height"))
				end = end[name[4:]] if isinstance(end, dict) else end   # where the two fins' differ
				off = np.linalg.norm(middles[:, :2] - [(start + end) / 2, waterline], axis=1) if len(middles) else np.array([np.inf])
				if off.min() > 3.0:
					yield result("layout.pods", f"{name} {k}: its points", 1.0, 0.0, 0.5, "found")
					continue
				p = every[int(off.argmin())]
				if k == 0 and name in CLOSED:
					# with what the lens over its end leaves of it, in pieces of their own
					p = np.concatenate([q for q in every if (np.abs(q[:, :2] - [(start + end) / 2, waterline]) < [(end - start) / 2 + 1, diameter / 2 + 0.2]).all()])
				yield result("layout.pods", f"{name} {k}: front", start, p[:, 0].min(), 0.5, "FS in")
				yield result("layout.pods", f"{name} {k}: aft end", end, p[:, 0].max(), 0.5, "FS in")
				yield result("layout.pods", f"{name} {k}: middle", waterline, (p[:, 1].min() + p[:, 1].max()) / 2, 0.5, "WL in")
				yield result("layout.pods", f"{name} {k}: height", diameter, tall(p, math.radians(value(F["fin"]["cant"]))), 0.3)
				# a pod whose two faces differ, each at every row of its own the fin
				# still stands behind but its first: how proud, its foot and its top
				for word, face in place.get("faces", {}).items():
					column = 1 if word == "outboard" else 2
					thin = min(out for _, out in face["section"])
					for station, low, high, proud in (row for row in face["rows"][1:] if row[0] < 648):
						q = onto(FRAME.source(verify.cut(FRAME.model(p).reshape(-1, 3, 3), FRAME.model([station + 0.01, 0, 0]), FRAME.axes @ np.array([1.0, 0, 0])).reshape(-1, 3)), station + 0.01, (low + high) / 2)
						own = q[q[:, column] > thin * proud - 0.1] if len(q) else np.full((1, 3), np.nan)
						for what, given, measured, by in (("how proud", proud - 0.03, own[:, column].max(), 0.1), ("foot", low, own[:, 0].min(), 0.2), ("top", high, own[:, 0].max(), 0.2)):
							yield result("layout.pods", f"{name} {k}: its {word} face at FS {station:g}, {what}", given, measured, by, "in" if what == "how proud" else "WL in")
				if "nose" in place:
					# its nose's two flats: half its height half way from its tip
					# to its shoulder, and half its thickness half way to its
					# crown; a round nose is thicker there and taller at its tip
					nose, sliced = place["nose"], lambda at_: FRAME.source(verify.cut(FRAME.model(p).reshape(-1, 3, 3), FRAME.model([at_, 0, 0]), FRAME.axes @ np.array([1.0, 0, 0])).reshape(-1, 3))
					section = sliced((start + nose["shoulder"]) / 2)
					yield result("layout.pods", f"{name} {k}: its nose's height half way to its shoulder", diameter / 2, tall(section, math.radians(value(F["fin"]["cant"]))) if len(section) else 0.0, 0.3)
					# across at its middle's height, less the fin's between its faces
					def over(at_):
						wide = []
						for q in (sliced(at_), jet.cut([name.replace("pod", "fin")], [at_, 0, 0], [1, 0, 0])):
							a, b = q.reshape(-1, 2, 3)[:, 0], q.reshape(-1, 2, 3)[:, 1]
							met = (a[:, 1] - waterline) * (b[:, 1] - waterline) < 0
							a, b = a[met], b[met]
							wide.append(np.ptp(a[:, 2] + (b[:, 2] - a[:, 2]) * (waterline - a[:, 1]) / (b[:, 1] - a[:, 1])) if met.any() else 0.0)
						return float(wide[0] - wide[1])
					for word, at_, share in (("half way to its crown", (start + nose["crown"]) / 2, 0.5), ("at its crown", nose["crown"], 1.0)):
						yield result("layout.pods", f"{name} {k}: its nose's thickness over the fin's {word}", 2 * (nose["from"] + share * (nose["proud"] - nose["from"])), over(at_), 0.2)
				if "dome" in place:
					mine = bare[(bare[:, 1] > waterline - 0.6 * diameter) & (bare[:, 1] < waterline + 0.6 * diameter)]
					yield result("layout.pods", f"{name} {k}: its bare dome's joint", place["dome"], mine[:, 0].min() if len(mine) else np.inf, 0.1, "FS in")
				# it straddles the fin at its middle; its blunt end stands at or past the trailing edge
				fin = jet.cut([name.replace("pod", "fin")], [(start + end) / 2, 100, 0], [1, 0, 0])
				sides = [a[2] + (b[2] - a[2]) * (waterline - a[1]) / (b[1] - a[1]) for a, b in fin.reshape(-1, 2, 3) if (a[1] - waterline) * (b[1] - waterline) <= 0 and a[1] != b[1]]
				yield result("layout.pods", f"{name} {k}: on its fin", (min(sides) + max(sides)) / 2 if sides else np.inf,
					(p[:, 2].min() + p[:, 2].max()) / 2, 0.5, "BL in")
		# the blade antenna under the nose
		b = F["layout"]["blade"]
		p = jet.points(["blade_nose"])
		bottom = p[p[:, 1] < p[:, 1].min() + 0.5]
		yield result("layout.blade", "nose blade's bottom edge", b["bottom"][2], p[:, 1].min(), 0.3, "WL in")
		yield result("layout.blade", "nose blade's bottom front corner", b["bottom"][0], bottom[:, 0].min(), 0.5, "FS in")
		yield result("layout.blade", "nose blade's bottom aft corner", b["bottom"][1], bottom[:, 0].max(), 0.5, "FS in")
		# its bottom corners rounded, its front edge thinned, and its plate under the skin
		level = lambda waterline: jet.cut(["blade_nose"], [160, waterline, 0], [0, 1, 0]).reshape(-1, 3)
		up, r = 0.1, b["corner"]
		ends, middle = level(b["bottom"][2] + up), level(82.0)
		yield result("layout.blade", f"nose blade's length {up} in above its rounded bottom corners", b["bottom"][1] - b["bottom"][0] - 2 * (r - math.sqrt(r ** 2 - (r - up) ** 2)), np.ptp(ends[:, 0]) if len(ends) else np.inf, 0.05)
		front = middle[middle[:, 0] < middle[:, 0].min() + 0.02] if len(middle) else middle
		for what, expected, points in (("", b["thickness"], middle), (" at its front edge", b["edge"][1], front)):
			yield result("layout.blade", f"nose blade's thickness{what}", expected, np.ptp(points[:, 2]) if len(points) else np.inf, 0.02)
		station = sum(b["foot"]["stations"][1:3]) / 2
		foot, skin = (jet.cut([part], [station, 0, 0], [1, 0, 0]).reshape(-1, 3) for part in ("blade_nose", "fuselage"))
		foot, skin = foot[np.abs(foot[:, 2]) > b["thickness"]], skin[np.abs(skin[:, 2]) < 2.5]
		yield result("layout.blade", "nose blade's plate, how far under the skin", b["foot"]["deep"], skin[:, 1].min() - foot[:, 1].min() if len(foot) and len(skin) else np.inf, 0.08)
		yield result("layout.blade", "nose blade on the centreline", 0.0, (p[:, 2].min() + p[:, 2].max()) / 2, 0.1, "BL in")
		hook = F["layout"]["hook"]
		h = jet.points(["hook"])
		yield result("layout.hook", "stowed hook's aftmost point, the point's", hook["point"][0], h[:, 0].max(), 0.5, "FS in")
		# the photo marks the middle of the point's end face: the mean of the
		# corners within a tenth of an inch of the furthest along the shank
		pivot = np.array(jet.hinge("hook"))
		corners = np.unique(np.round(h, 4), axis=0)
		axis = (np.array(hook["point"]) - pivot[:2]) / np.linalg.norm(np.array(hook["point"]) - pivot[:2])
		reach = (corners[:, :2] - pivot[:2]) @ axis
		face = corners[reach > reach.max() - 0.1]
		yield result("layout.hook", "stowed hook's tip height, its end face's middle", hook["point"][1], float(face[:, 1].mean()), 1.0, "WL in")
		yield result("layout.hook", "hook's pivot station", hook["pivot"][0], pivot[0], 0.1, "FS in")
		yield result("layout.hook", "hook's pivot height", hook["pivot"][1], pivot[1], 0.1, "WL in")
		yield result("layout.hook", "hook's length, pivot to tip", hook["length"], float(np.hypot(*(np.array(hook["point"]) - pivot[:2]))), 0.3, "in")
		# lowered, the shoe's lowest point in the direction the photos put it
		# from the pivot (its distance, 2.9 in past the stowed tip's, unsettled)
		down_hook = jet.points(["hook"], {"hook": 1})
		low = down_hook[np.argmin(down_hook[:, 1])]
		want = math.degrees(math.atan2(pivot[1] - hook["lowered"][1], hook["lowered"][0] - pivot[0]))
		yield result("layout.hook", "lowered hook's lowest point below the pivot's horizontal, aft", want, math.degrees(math.atan2(pivot[1] - low[1], low[0] - pivot[0])), 1.0, "deg")
		# the keel: its bottom on the photos' line, its aft end at the pivot,
		# its forward end where it leaves the body
		keel = F["layout"]["keel"]
		# the keel with its aft end, the hook's pivot fitting, which turns with
		# the hook's swing (build.py mechanisms())
		k = jet.points(["keel", "hook_swing"])
		for station, waterline in keel["bottom"]:
			near = k[np.abs(k[:, 0] - station) < 2.0]
			yield result("layout.keel", f"keel's bottom at FS {station}", waterline, float(near[:, 1].min()) if len(near) else 999.0, 0.5, "WL in")
		blade = k[k[:, 1] < 90]
		# its aft end along its bottom, within 0.3 in of its aft bottom line (the
		# pivot fitting's round reaches to 0.2 in above it since the pivot came
		# down to WL 76.9, so a band below the fitting held nothing)
		bottom = k[k[:, 1] < keel["bottom"][-1][1] + 0.3]
		yield result("layout.keel", "keel's aft end, along its bottom below the pivot fitting", keel["stations"][1], float(bottom[:, 0].max()) if len(bottom) else 0.0, 1.0, "FS in")
		# measured just forward of the pivot fitting, against the taper's width there
		front, back = keel["stations"]
		at = back - F["layout"]["hook"]["fitting"]["radius"] - 2.0
		near = blade[np.abs(blade[:, 0] - at) < 1.5]
		yield result("layout.keel", f"keel's width at FS {at:.0f}, tapering to its front", keel["width"] * (at - front) / (back - front), float(np.ptp(near[:, 2])) if len(near) else 0.0, 0.6, "in")

	yield from guard("fittings", "fittings", fittings)

	# The hook's castings (layout.hook shank, head, fittings): the shank round
	# (its width across the jet and its depth square to that, cut square to its
	# line at a quarter, half and three quarters of its length); the point one
	# casting, the shank flaring into its body with no edge between them (its
	# section round the shank's line, cut every tenth of an inch from the shank
	# to the bore's ring, its equivalent radius growing by no more than FLARE
	# an inch: a body cylinder on a two-inch neck grew 0.7), the body's width
	# and top, the shoe's width, its lowest point's depth below the line and
	# place ahead of the aft face, its thickness along the shank, the through
	# bolt's heads hexagons as wide as the bolts' size spanning the bolts'
	# span, and the bore facing straight aft: a ray in along the shank's line
	# from behind meets it first (a box shank 4.4 in wide and 2.8 deep, and a
	# box shoe, were what the photos show round; a cylinder boss on a box skid
	# with round bolts what they show cast in one)
	def hook():
		k = F["layout"]["hook"]
		pivot = np.array(jet.hinge("hook"))
		line = np.array(k["point"]) - pivot[:2]
		length = float(np.linalg.norm(line))
		axis = np.array([line[0], line[1], 0.0]) / length
		up = np.array([-axis[1], axis[0], 0.0])
		up = up if up[1] > 0 else -up
		across = np.array([0.0, 0.0, 1.0])
		for share in (0.25, 0.5, 0.75):
			c = jet.cut(["hook"], pivot + axis * share * length, axis)
			if not len(c):
				raise KeyError(f"no hook shank {share:.0%} along it")
			want = float(np.interp(share, [q[0] for q in k["shank"]], [q[1] for q in k["shank"]]))
			width, depth = float(np.ptp(c[:, 2])), float(np.ptp(c @ up))
			yield result("layout.hook", f"shank's width across, {share:.0%} along it", want, width, 0.3)
			yield result("layout.hook", f"shank's depth, {share:.0%} along it", want, depth, 0.3)
			yield result("layout.hook", f"shank's depth over its width, {share:.0%} along it", 1.0, depth / width, 0.15, "ratio")
		head = k["head"]
		body, shoe, bolts = head["body"], head["shoe"], head["bolts"]
		h = jet.points(["hook"])
		end = float(((h - pivot) @ axis).max())
		face = end - head["ring"][1]   # the body's aft face, the bore's ring proud of it

		def section(s):
			# the hook's section at s along the shank square to it, round its line
			best = held(jet.cut(["hook"], pivot + axis * s, axis).reshape(-1, 2, 3), pivot + axis * s, across, up)
			if best is None:
				raise KeyError(f"no hook section round its line {s:.1f} in along it")
			return best[0][:, 0], best[0][:, 1], best[1]

		# from 2 in ahead of the flare 0.8 in into the body, ahead of the shoe
		# (the faces it encloses are culled, so the body's section opens there)
		stations = np.arange(face - body["length"] - head["flare"] - 2.0, face - body["length"] + 0.8, 0.1)
		yield result("layout.hook", "point's casting, shank into body: its section's equivalent radius's steepest change along the shank", 0.0, steepest(jet, ["hook"], pivot, axis, across, up, stations), FLARE, "in/in")
		x, y, _ = section(face - body["length"] / 2)
		yield result("layout.hook", "point's body's width across", body["width"], float(np.ptp(x)), 0.2)
		yield result("layout.hook", "point's body's top above the shank's line", body["top"], float(y.max()), 0.2)
		# the shoe: below the body
		rel = h - pivot
		low = h[(rel @ up < -(body["bottom"] + 0.5)) & (rel @ axis > face - body["length"] - head["flare"])]
		if not len(low):
			raise KeyError("no hook shoe")
		yield result("layout.hook", "point's shoe's width across", shoe["width"], float(np.ptp(low[:, 2])), 0.3)
		deepest = low[np.argmin((low - pivot) @ up)]
		yield result("layout.hook", "point's shoe's lowest point below the shank's line", shoe["reach"], float(-(deepest - pivot) @ up), 0.3)
		lean = math.radians(shoe["lean"])
		yield result("layout.hook", "point's shoe's lowest point ahead of the aft face (its lean)", shoe["recess"] + (shoe["reach"] - shoe["root"]) * math.tan(lean),
			face - float((deepest - pivot) @ axis), 0.5)
		middle = -(shoe["root"] + shoe["reach"]) / 2
		c = jet.cut(["hook"], pivot + up * middle, up)
		c = c[np.abs(c[:, 2]) < shoe["width"] / 2 - 1.0]
		if not len(c):
			raise KeyError("no hook shoe half way down it")
		yield result("layout.hook", "point's shoe's thickness along the shank half way down it", shoe["thickness"] / math.cos(lean), float(np.ptp((c - pivot) @ axis)), 0.3)
		# the bolt's heads: hexagons, cut half way out from the body's sides
		back, lift = bolts["place"]
		middle = (bolts["span"] / 2 + body["width"] / 2) / 2
		chrome = FRAME.source(jet.model.parts(verify.pose(jet.joints, {}), materials=("chrome",)).get("hook", np.zeros((0, 3, 3))).reshape(-1, 3))
		heads = []
		for sign in (-1, 1):
			centre = pivot + axis * (face - back) + up * lift
			loop = None
			for candidate in loops(jet.cut(["hook"], centre + across * sign * middle, across).reshape(-1, 2, 3)):
				if np.linalg.norm(candidate.mean(0) - (centre + across * sign * middle)) < bolts["size"]:
					loop = candidate
			if loop is None:
				raise KeyError(f"no bolt head on the hook's point, {'starboard' if sign > 0 else 'port'}")
			flat = np.c_[(loop - centre) @ axis, (loop - centre) @ up]
			yield result("layout.hook", f"point's {'starboard' if sign > 0 else 'port'} bolt head's corners, half way out", 6, corners(flat), 0, "corners")
			yield result("layout.hook", f"point's {'starboard' if sign > 0 else 'port'} bolt head across its corners", bolts["size"], float(np.max(np.linalg.norm(flat[:, None] - flat[None], axis=2))), 0.1)
			# its outer face: the farthest of its corners (the thread's end inside them)
			off = chrome - centre
			radial = np.linalg.norm(off - np.outer(off @ across, across), axis=1)
			near = chrome[(radial > 0.45) & (radial < bolts["size"] / 2 + 0.05) & (off @ across * sign > body["width"] / 2)]
			heads.append(float(np.abs((near - centre) @ across).max()) if len(near) else 0.0)
		yield result("layout.hook", "point's bolts' span across their heads", bolts["span"], sum(heads), 0.2)
		tris = jet.tris(["hook"])
		bores = jet.model.parts(verify.pose(jet.joints, {}), materials=("rubber",)).get("hook")
		if bores is None:
			raise KeyError("no bore in the hook's point")
		origin = FRAME.model(pivot + axis * (end + 20.0))
		direction = FRAME.axes @ -axis
		every, bore = first_hit(tris, origin, direction), first_hit(bores, origin, direction)
		yield result("layout.hook", "point's bore: a ray in along the shank's line from behind meets it first", 0.0, abs(every - bore) / FRAME.unit if every is not None and bore is not None else 99.0, 0.01)
		# its finishes (layout.paint gear): the shank, the forging at the pivot
		# and the point grey, their bolts polished and their bores dark; the
		# hold-down damper's cylinder and rod end white, its piston polished
		finishes = {}
		for tri, material in jet.model.meshes[jet.model.nodes[jet.model.index["hook"]]["mesh"]]:
			finishes[material] = finishes.get(material, 0.0) + float(np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1).sum() / 2)
		total = sum(finishes.values())
		yield result("layout.hook", "hook's area in neither the grey, the bolts' chrome nor the bores' dark", 0.0, (total - sum(finishes.get(m, 0.0) for m in ("hub", "chrome", "rubber"))) / total, 0.0, "share")
		source = lambda t: FRAME.source(t.reshape(-1, 3)).reshape(-1, 3, 3) if t is not None else np.zeros((0, 3, 3))
		greys = source(jet.model.parts(verify.pose(jet.joints, {}), materials=("hub",)).get("hook"))
		every = source(jet.model.parts(verify.pose(jet.joints, {})).get("hook"))
		# the forging and the point all but their bolts and bores; the shank all
		for what, lo, hi, within in (("the forging at the pivot", -3.0, 8.0, 0.15), ("the shank", 0.2 * length, 0.8 * length, 0.01), ("the point", face - body["length"] - head["flare"], end, 0.15)):
			yield result("layout.hook", f"hook's {what}: its area in the grey", 1.0, area_within(greys, pivot, axis, lo, hi) / max(area_within(every, pivot, axis, lo, hi), 1e-9), within, "share")
		# the hold-down damper (fittings rod) telescoping between its pins: stowed,
		# its cylinder's end clear of its rod end's top; down, its piston still
		# that far inside it (its top read on the line to its rod end)
		rod = k["fittings"]["rod"]
		top = np.array([rod["top"][0], rod["top"][1], 0.0])
		for drives, what in (({}, "stowed"), ({"hook": 1}, "down")):
			cylinder_ = jet.points(["hook_rod"], drives)
			white = FRAME.source(jet.model.parts(verify.pose(jet.joints, drives), materials=("white",)).get("hook_piston", np.zeros((0, 3, 3))).reshape(-1, 3))
			chrome = FRAME.source(jet.model.parts(verify.pose(jet.joints, drives), materials=("chrome",)).get("hook_piston", np.zeros((0, 3, 3))).reshape(-1, 3))
			if not len(white) or not len(chrome):
				raise KeyError("no hook damper's rod end or piston")
			# its rod end's eye: the piston's hinge, posed
			eye = FRAME.source(jet.model.worlds(verify.pose(jet.joints, drives))[jet.model.index["hook_piston"]][:3, 3][None])[0]
			towards = eye - top
			pins = float(np.linalg.norm(towards))
			towards /= pins
			end = float(((cylinder_ - top) @ towards).max())
			if what == "stowed":
				yield result("layout.hook", "hook's damper stowed: its cylinder's end clear of its rod end's top", pins - rod["end"][0] - rod["cylinder"][1],
					float(((white - top) @ towards).min()) - end, 0.3)
			else:
				yield result("layout.hook", "hook's damper down: its piston's length still inside its cylinder", rod["cylinder"][1] - (pins - rod["end"][0] - rod["piston"]),
					end - float(((chrome - top) @ towards).min()), 0.3)
		for name, want in (("hook_rod", ("white",)), ("hook_piston", ("white", "chrome"))):
			f = {}
			for tri, material in jet.model.meshes[jet.model.nodes[jet.model.index[name]]["mesh"]]:
				f[material] = f.get(material, 0) + len(tri)
			yield result("layout.hook", f"{name}'s faces in neither {' nor '.join(want)}", 0, sum(n for m, n in f.items() if m not in want), 0, "faces")

	yield from guard("layout.hook", "hook", hook)

	# Layout placements the build should land on
	L = F["layout"]

	def placements():
		gear = L["gear"]
		for name, station, tyre in (("gear_right_wheel", gear["main"], "main"), ("gear_nose_wheel", gear["nose"], "nose")):
			p = jet.points([name], down)
			yield result("layout.gear", f"{name} axle", station, (p[:, 0].max() + p[:, 0].min()) / 2, 0.5, "FS in")
			yield result("layout.gear", f"{name} diameter", gear["tyres"][tyre]["diameter"], p[:, 1].max() - p[:, 1].min(), 0.3)
		# the tyres alone: the hubs' caps and the brakes stand out of them
		tyres = {k: FRAME.source(v.reshape(-1, 3)) for k, v in jet.model.parts(verify.pose(jet.joints, down), materials=("rubber",)).items()}
		p = tyres["gear_right_wheel"]
		p = p[np.hypot(*(p[:, :2] - (p[:, :2].max(0) + p[:, :2].min(0)) / 2).T) > 0.5 * gear["tyres"]["main"]["diameter"] / 2]
		yield result("layout.gear", "main wheels' track", gear["track"], p[:, 2].max() + p[:, 2].min(), 0.5)
		# the nose pair's outer sidewalls, less one tyre's width: the centres' spacing
		p = tyres["gear_nose_wheel"]
		yield result("layout.gear", "nose wheels' spacing", gear["spacing"], p[:, 2].max() - p[:, 2].min() - gear["tyres"]["nose"]["width"], 0.3)
		# each tyre's hub, gear down: the rubber reaching in from the tread to
		# the hub's edge, its share of the tyre's radius seen from the side
		rubber = jet.model.parts(verify.pose(jet.joints, down), materials=("rubber",))
		for name, tyre in (("gear_right_wheel", "main"), ("gear_left_wheel", "main"), ("gear_nose_wheel", "nose")):
			if name not in rubber:
				raise KeyError(f"no rubber on {name}")
			p = FRAME.source(rubber[name].reshape(-1, 3))
			for half in ((p[:, 2] > 0, p[:, 2] < 0) if tyre == "nose" else (np.ones(len(p), bool),)):
				q = p[half]
				centre = (q.max(0) + q.min(0)) / 2
				r = np.hypot(q[:, 0] - centre[0], q[:, 1] - centre[1])
				r = r[r > 0.5 * r.max()]   # the tyre's: past the lightening holes' dark ovals on the hub's face
				yield result("layout.gear", f"{name}'s hub at BL {centre[2]:.1f}, of its tyre's radius", gear["tyres"][tyre]["hub"], r.min() / r.max(), 0.01, "share")
		# each wheel's faces (layout.gear tyres): the outer's rim, holes, bolts,
		# plate and caps, and the inner's dish or its brake's pistons
		for name, tyre, sides_ in (("gear_right_wheel", "main", (1,)), ("gear_left_wheel", "main", (-1,)), ("gear_nose_wheel", "nose", (-1, 1))):
			spec = gear["tyres"][tyre]
			p = np.unique(FRAME.source(np.concatenate([q[name] for q in (jet.model.parts(verify.pose(jet.joints, down), materials=(m,)) for m in sorted({m for mesh in jet.model.meshes for _, m in mesh})) if name in q]).reshape(-1, 3)), axis=0)
			for sgn in sides_:
				q = p[p[:, 2] * sgn > 0] if tyre == "nose" else p
				# the wheel's middle and axis, off its tread: the way it is thinnest
				middle, axis = (q.max(0) + q.min(0)) / 2, np.array([0.0, 0.0, 1.0])
				for _ in range(3):
					tread = q[np.linalg.norm(np.cross(q - middle, axis), axis=1) > spec["diameter"] / 2 * 0.985]
					middle = (tread.max(0) + tread.min(0)) / 2
					axis = np.linalg.svd(tread - middle, full_matrices=False)[2][2]
				axis = axis * math.copysign(1, axis[2] * sgn)
				u = np.cross(axis, [1.0, 0.0, 0.0])
				u /= np.linalg.norm(u)
				v = (q - middle) @ np.array([u, np.cross(axis, u), axis]).T
				bead = spec["diameter"] / 2 * spec["hub"]
				hubs = v[np.hypot(v[:, 0], v[:, 1]) < bead + 0.05]
				label = f"{name}'s {'outer ' if tyre == 'main' else ''}face at BL {middle[2]:.1f}"
				places, caps = wheel_face(spec["face"], spec["width"] / 2, bead)
				yield result("layout.gear", f"{label}: its rim's, holes', bolts' and plate's corners off their places, the most", 0.0, dialled(hubs[hubs[:, 2] > spec["width"] / 2 * 0.7 - spec["face"]["recess"] - 0.1], places, 1 if "plate" in spec["face"] else spec["face"].get("valves", spec["face"]["holes"])["count"]), 0.12, "in")
				off = 0.0
				for radius, along in caps:
					rim = hubs[(np.abs(hubs[:, 2] - along) < 0.02) & (np.hypot(hubs[:, 0], hubs[:, 1]) < radius + 0.45)]
					off = max(off, float(np.abs(np.hypot(rim[:, 0], rim[:, 1]) - radius).min()) if len(rim) else 9.0)   # the nearest ring at that height, as two caps may end at one
				yield result("layout.gear", f"{label}: its caps' rims off their sizes, the most", 0.0, off, 0.05, "in")
				if "inner" in spec["face"]:
					dish = spec["face"]["inner"]
					rings = [([(dish[k] * math.cos(a), dish[k] * math.sin(a), -(spec["width"] * 0.35 - dish["recess"])) for a in np.radians(range(0, 360, 90))], 0.0) for k in ("wall", "hub")]
					yield result("layout.gear", f"{label}: its inner side's dish off its place, the most", 0.0, dialled(hubs[hubs[:, 2] < 0], rings, 4), 0.12, "in")
				if tyre == "main":
					ps = spec["brake"]["pistons"]
					ring_ = [(ps["radius"] * math.cos(a), ps["radius"] * math.sin(a), -(spec["width"] * 0.35 + spec["brake"]["depth"] + 0.8)) for a in np.radians(np.arange(ps["count"]) * 360 / ps["count"])]
					yield result("layout.gear", f"{label}: its brake's pistons off their places, the most", 0.0, dialled(hubs[hubs[:, 2] < 0], [(ring_, ps["diameter"] / 2)], ps["count"]), 0.1, "in")
		# the legs where the photos put them, gear down (layout.gear legs)
		legs, axes = gear["legs"], (("FS", 0), ("WL", 1), ("BL", 2))
		m = legs["main"]
		for side in ("left", "right"):
			# where the post crosses the photos' top's waterline (it runs on up
			# inside the airframe to its retraction pivot), the arm's pivot end
			# (its foremost ring), the side brace's top (its innermost ring)
			# The post's head and the shock's clevis stand round the post at the
			# photos' top, so its axis is taken from two plain rings below them,
			# between the clamp bands (their outlines' middles), and run up to the
			# top's waterline; the arm's from two cuts of its own white metal
			# (not its barrel round the boss, nor its brake line), each less its
			# section's own offset, run back to the pivot by their distances
			sgn = 1 if side == "right" else -1
			mc = m["castings"]
			rings = []
			plain = (mc["bands"][0] + 0.8, mc["bands"][1] - 0.8)   # in from the top, between the bands
			for waterline in (m["top"][1] - plain[0], m["top"][1] - plain[1]):
				ring = jet.cut([f"gear_{side}_strut"], [0, waterline, 0], [0, 1, 0], down)
				if not len(ring):
					raise KeyError(f"no {side} main post at WL {waterline:.1f}")
				rings.append((ring.max(0) + ring.min(0)) / 2)
			top = rings[0] + (rings[0] - rings[1]) * ((m["top"][1] - rings[0][1]) / (rings[0][1] - rings[1][1]))
			white = jet.model.parts(verify.pose(jet.joints, down), materials=("white",)).get(f"gear_{side}_oleo")
			if white is None:
				raise KeyError(f"no white metal on gear_{side}_oleo")
			facts_root = np.array(m["arm"]["root"], float) * [1, 1, sgn]
			facts_tip = np.array(m["arm"]["tip"], float) * [1, 1, sgn]
			along_ = (facts_tip - facts_root) / np.linalg.norm(facts_tip - facts_root)
			upward_ = np.array([0.0, 1.0, 0.0]) - along_ * along_[1]
			upward_ /= np.linalg.norm(upward_)
			outboard_ = np.array([0.0, 0.0, float(sgn)]) - along_ * along_[2] * sgn
			outboard_ /= np.linalg.norm(outboard_)
			rows_ = np.array(mc["arm"]["sections"], float)
			centres = []
			for s_ in (5.0, 8.0):
				q = FRAME.source(verify.cut(white, FRAME.model((facts_root + along_ * s_)[None])[0], FRAME.axes @ along_).reshape(-1, 3))
				if not len(q):
					raise KeyError(f"no {side} main arm {s_} in aft of its pivot")
				# the middle of the cut, less how far the facts stand it off
				# the line from the root to the tip there
				high, low, off_ = (float(np.interp(s_, rows_[:, 0], rows_[:, i])) for i in (1, 2, 3))
				v = q - facts_root
				up_, out_ = v @ upward_, v @ outboard_
				centres.append(facts_root + along_ * s_ + upward_ * ((up_.max() + up_.min() - high - low) / 2) + outboard_ * ((out_.max() + out_.min()) / 2 - off_))
			root_ = centres[0] + (centres[0] - centres[1]) * (5.0 / 3.0)
			# the side brace gear down: its knee (the lower half's hinge) where
			# the photos last see the brace before it enters the bay, its lower
			# half's axis on from there to its foot at the bolt, and the knee's
			# boss across its pin (layout.motion braces side boss)
			worlds = jet.model.worlds(verify.pose(jet.joints, down))
			pose_ = worlds[jet.model.index[f"gear_{side}_brace"]]
			knee = FRAME.source(pose_[:3, 3])
			lower_ = np.unique(jet.points([f"gear_{side}_brace"], down), axis=0)
			bolt_ = np.array(m["brace"][1], float) * [1, 1, sgn]
			line = (bolt_ - knee) / np.linalg.norm(bolt_ - knee)
			tube = lower_[((lower_ - knee) @ line > 3.0)]
			off = np.linalg.norm((tube - knee) - np.outer((tube - knee) @ line, line), axis=1)
			foot = knee + line * float(((tube - knee) @ line).max())
			for label, want, got, axes_ in (("post at the photos' top", m["top"], top, (("FS", 0), ("BL", 2))), ("arm's root, in its barrel", m["arm"]["root"], root_, axes),
					("side brace's knee where the photos last see the brace", m["brace"][0], knee, axes), ("side brace's foot at its bolt", m["brace"][1], foot, axes)):
				for unit, i in axes_:
					yield result("layout.gear", f"{side} main {label}", want[i], abs(got[i]) if i == 2 else got[i], 1.0, f"{unit} in")
			yield result("layout.gear", f"{side} main side brace's lower half running from its knee to its bolt, its tube off that line", 0.0, float(np.median(off)) - FACTS["layout"]["motion"]["braces"]["value"]["link"] / 2, 0.1, "in")
			hinge = (pose_[:3, :3] @ np.array(jet.joints[f"gear_{side}_brace"]["axis"], float)) @ FRAME.axes
			hinge /= np.linalg.norm(hinge)
			near = lower_[np.linalg.norm(lower_ - knee, axis=1) < 2.0]
			radial = np.linalg.norm((near - knee) - np.outer((near - knee) @ hinge, hinge), axis=1)
			yield result("layout.gear", f"{side} main side brace's knee boss across", FACTS["layout"]["motion"]["braces"]["value"]["side"]["boss"][0], 2 * float(radial.max()), 0.15, "in")
			# the connecting link's axis, gear down, through the rod's two ends,
			# within their disagreement with the axis fitted to the views'
			# centrelines (0.9-1.1 in)
			link = np.unique(jet.points([f"gear_{side}_link"], down), axis=0)
			middle = link.mean(0)
			line = np.linalg.svd(link - middle, full_matrices=False)[2][0]
			for k, collar in enumerate(m["link"]["collars"]):
				q = np.array(collar, float) * [1, 1, 1 if side == "right" else -1]
				off = float(np.linalg.norm((q - middle) - line * ((q - middle) @ line)))
				yield result("layout.gear", f"{side} main connecting link off its rod's {('upper', 'lower')[k]} end", 0.0, off, 1.2, "in")
		n = legs["nose"]
		# the polished piston where it leaves the post, gear down as the photos
		# stand the jet: the post's lowest metal round the piston's axis (the
		# strut's points inside the post's footprint), and the piston's axis
		# just under it, a level cut through the oleo round the column
		column, post = n["oleo"][0], n["post"] / 2
		strut = np.unique(jet.points(["gear_nose_strut"], down), axis=0)
		inside = strut[(np.abs(strut[:, 0] - column) < post - 0.3) & (np.abs(strut[:, 2]) < post - 0.3)]
		if not len(inside):
			raise KeyError("no nose post round the piston's axis")
		yield result("layout.gear", "nose piston's top, where it leaves the post", n["oleo"][1], inside[:, 1].min(), 0.5, "WL in")
		cut = jet.cut(["gear_nose_oleo"], [0.0, n["oleo"][1] - 1.0, 0.0], [0.0, 1.0, 0.0], down)
		cut = cut[np.abs(cut[:, 0] - column) < n["piston"]]
		if not len(cut):
			raise KeyError("no nose piston under the post")
		yield result("layout.gear", "nose piston's axis under the post", column, (cut[:, 0].min() + cut[:, 0].max()) / 2, 0.5, "FS in")
		# the piston stays in the post through the oleo's stroke: out in flight
		# its top 2 in or more above the post's foot, in by the whole stroke
		# under the post's head (2 in over the trunnion)
		def piston_top(drives):
			chrome = jet.model.parts(verify.pose(jet.joints, drives), materials=("chrome",)).get("gear_nose_oleo")
			if chrome is None:
				raise KeyError("no chrome on gear_nose_oleo")
			q = np.unique(FRAME.source(chrome.reshape(-1, 3)), axis=0)
			return q[np.abs(q[:, 0] - column) < n["piston"]][:, 1].max()
		yield result("layout.gear", "nose piston's top short of 2 in into the post in flight", 0.0, max(0.0, n["oleo"][1] + 2.0 - piston_top({"gear": 1})), 0.05)
		yield result("layout.gear", "nose piston's top past the post's head, the oleo in", 0.0, max(0.0, piston_top(down) - (n["trunnion"][1] + 2.0)), 0.05)
		# and fully in, at the points file's full (the most the engine pushes
		# it), the piston's top meets the head
		full = jet.document["points"]["gear"]["nose"]["full"]
		yield result("layout.gear", "nose piston's top off the post's head, fully in", n["trunnion"][1] + 2.0, piston_top({**down, "oleo.nose": full}), 0.05, "WL in")
		bar = np.unique(jet.points(["launch_bar"], down), axis=0)
		ends = bar[np.abs(bar[:, 2]) > n["bar"]["head"][1] / 2 - 0.02]
		tip = (ends.min(0) + ends.max(0)) / 2   # the cross-head's axis
		yield result("layout.gear", "launch bar's raised tip", n["bar"]["tip"][0], tip[0], 1.0, "FS in")
		yield result("layout.gear", "launch bar's raised tip", n["bar"]["tip"][1], tip[1], 1.0, "WL in")
		# the bar's section and its head: across the bar at its middle, square
		# to it in the side view and across the jet; the head across at the tip,
		# and the hole through it
		b = n["bar"]
		pivot, far = np.array(b["pivot"], float), np.array(b["tip"], float)
		along = (far - pivot) / np.linalg.norm(far - pivot)
		middle = jet.cut(["launch_bar"], [*((pivot + far) / 2), 0.0], [along[0], along[1], 0.0], down)
		if not len(middle):
			raise KeyError("no launch bar at its middle")
		yield result("layout.gear", "launch bar's depth at its middle", float(np.interp(np.linalg.norm(far - pivot) / 2, *zip(*b["depth"]))), float(np.ptp(middle[:, :2] @ np.array([-along[1], along[0]]))), 0.1)
		yield result("layout.gear", "launch bar across at its middle", float(np.interp(np.linalg.norm(far - pivot) / 2, *zip(*b["width"]))), float(np.ptp(middle[:, 2])), 0.1)
		web = middle[np.abs(middle[:, :2] @ np.array([-along[1], along[0]]) - (pivot + far) @ np.array([-along[1], along[0]]) / 2) < np.interp(np.linalg.norm(far - pivot) / 2, *zip(*b["depth"])) / 4]   # clear of the fillets up to its flanges
		yield result("layout.gear", "launch bar's web across at its middle, its sides recessed", float(np.interp(np.linalg.norm(far - pivot) / 2, *zip(*b["width"]))) - 2 * b["recess"]["deep"], float(np.ptp(web[:, 2])) if len(web) else math.nan, 0.15)
		bore = np.linalg.norm(ends[:, :2] - tip[:2], axis=1)
		yield result("layout.gear", "launch bar's head's bore", b["bore"], 2 * float(bore.min()), 0.05)
		yield result("layout.gear", "launch bar's head's diameter", b["head"][0], 2 * float(bore.max()), 0.05)
		yield result("layout.gear", "launch bar's tongue ahead of the head's axis", b["tongue"][0][0], float(((bar[:, :2] - tip[:2]) @ along).max()), 0.1)
		yield result("layout.gear", "launch bar's head across", b["head"][1], float(np.ptp(bar[:, 2])), 0.1)
		# the strut's castings, gear down (layout.gear legs nose castings),
		# measured on cuts through the strut's metal where only the part
		# measured reaches: across at a waterline, or down a buttline
		c = n["castings"]

		# the post's metal: its castings, not the seal under the web's foot
		metal = jet.model.parts(verify.pose(jet.joints, down), materials=tuple({m for mesh in jet.model.meshes for _, m in mesh} - {"rubber"}))["gear_nose_strut"]

		def level(waterline):
			return FRAME.source(verify.cut(metal, FRAME.model([0.0, waterline, 0.0]), FRAME.axes @ np.array([0.0, 1.0, 0.0])).reshape(-1, 3))

		def upright(buttline):
			return FRAME.source(verify.cut(metal, FRAME.model([0.0, 0.0, buttline]), FRAME.axes @ np.array([0.0, 0.0, 1.0])).reshape(-1, 3))

		def some(p, what):
			if not len(p):
				raise KeyError(f"no nose strut metal {what}")
			return p
		# the two collars round the post, each cut half way up: its front and
		# back on the centreline and its width; and the dark seal over them
		# under the foot of the web's casting, its height and width
		for label, k in (("collar", c["collar"]), ("valve block", c["valve"])):
			cut = some(level(sum(k["waterlines"]) / 2), f"at the {label}")
			middle = some(cut[(np.abs(cut[:, 2]) < 0.5) & (cut[:, 0] < k["stations"][1] + 1.0)], f"at the {label}'s middle")
			yield result("layout.gear", f"nose {label}'s front", k["stations"][0], middle[:, 0].min(), 0.15, "FS in")
			yield result("layout.gear", f"nose {label}'s back", k["stations"][1], middle[:, 0].max(), 0.15, "FS in")
			yield result("layout.gear", f"nose {label}'s width", k["width"], 2 * np.abs(cut[cut[:, 0] < k["stations"][1]][:, 2]).max(), 0.15)
		dark = jet.model.parts(verify.pose(jet.joints, down), materials=("rubber",)).get("gear_nose_strut")
		dark = some(FRAME.source(dark.reshape(-1, 3)) if dark is not None else np.zeros((0, 3)), "in the seal's finish")
		k = c["seal"]
		yield result("layout.gear", "nose post's seal's bottom", k["waterlines"][0], dark[:, 1].min(), 0.05, "WL in")
		yield result("layout.gear", "nose post's seal's top", k["waterlines"][1], dark[:, 1].max(), 0.05, "WL in")
		yield result("layout.gear", "nose post's seal across", k["diameter"], float(np.ptp(dark[:, 2])), 0.1)
		# the web, one casting with the post out to the drag brace's pin: its top
		# and bottom edges between the two, its sides on the common tangent to
		# the post and the round about the pin, and sunk by the pocket's depth
		# half way between its lower edge's flange and its top's
		k = c["web"]
		column, near_, far_ = n["oleo"][0], n["post"] / 2, k["thickness"] / 2
		lean = math.asin((near_ - far_) / (n["brace"][0] - column))
		edge = k["outline"] + k["outline"][:1]
		for station in (281.0, round(n["brace"][0] - k["boss"][0] / 2 - 0.3, 1)):   # the second just ahead of the pin's boss
			ws = [w0 + (w1 - w0) * (station - f0) / (f1 - f0) for (f0, w0), (f1, w1) in zip(edge, edge[1:]) if (f0 - station) * (f1 - station) < 0]
			cut = jet.cut(["gear_nose_strut"], [station, 0.0, 0.0], [1.0, 0.0, 0.0], down)
			web_ = some(cut[(np.abs(cut[:, 2]) < near_ + 0.1) & (cut[:, 1] < max(ws) + 1.0) & (cut[:, 1] > min(ws) - 0.5)], f"at FS {station:.1f}")
			half = (near_ - (station - column) * math.sin(lean)) / math.cos(lean)
			yield result("layout.gear", f"nose web's top, at FS {station:.1f}", max(ws), web_[:, 1].max(), 0.15, "WL in")
			yield result("layout.gear", f"nose web's bottom, at FS {station:.1f}", min(ws), web_[:, 1].min(), 0.15, "WL in")
			yield result("layout.gear", f"nose web's thickness, at FS {station:.1f}", 2 * half, 2 * np.abs(web_[:, 2]).max(), 0.1)
			if station < k["pocket"]["lower"][-1][0] - 1.0:
				shelf = float(np.interp(station, [f for f, _ in k["pocket"]["lower"]], [w for _, w in k["pocket"]["lower"]]))
				middle = (shelf + max(ws) - k["pocket"]["flange"]) / 2
				line = some(web_[np.abs(web_[:, 1] - middle) < (max(ws) - k["pocket"]["flange"] - shelf) / 2 - 0.5], "in the web's pocket")   # clear of its sloping sides
				yield result("layout.gear", "nose web's pocket's depth", k["pocket"]["depth"], half - float(np.abs(line[:, 2]).max()), 0.04)
		# the yoke's cheeks on the drag brace's rod either side of its boss, one
		# face deep: laid over each other they bake black
		yield result("layout.gear", "nose drag brace's yoke's faces lying on each other", 0, layered(some(jet.points(["gear_nose_brace_rod"], down).reshape(-1, 3, 3), "on the rod")), 0.3, "sq in")
		cut = level(n["brace"][1])
		boss = some(cut[np.abs(cut[:, 0] - n["brace"][0]) < k["boss"][0] / 2 + 0.2], "at the pin")
		yield result("layout.gear", "nose web's pin boss's length", k["boss"][1], 2 * np.abs(boss[:, 2]).max(), 0.1)
		# the arm under the collars: its bottom and its width aft of the post,
		# and the eyes at its front either side of the launch bar's root
		k = c["arm"]
		station = n["oleo"][0] + n["post"] / 2 + 2.4
		low = min(w0 + (w1 - w0) * (station - f0) / (f1 - f0) for (f0, w0), (f1, w1) in zip(k["outline"], k["outline"][1:] + k["outline"][:1]) if (f0 - station) * (f1 - station) < 0)
		cut = jet.cut(["gear_nose_strut"], [station, 0.0, 0.0], [1.0, 0.0, 0.0], down)
		cut = some(cut[(np.abs(cut[:, 2]) < 4.0) & (cut[:, 1] < c["collar"]["waterlines"][0] - 0.2)], "under the collar")
		yield result("layout.gear", "nose arm's bottom aft of the post", low, cut[:, 1].min(), 0.15, "WL in")
		yield result("layout.gear", "nose arm's width", k["width"], 2 * np.abs(cut[:, 2]).max(), 0.1)
		eye_ = np.unique(jet.points(["gear_nose_strut"], down), axis=0)
		eye_ = some(eye_[(np.abs(np.abs(eye_[:, 2]) - sum(k["cheeks"]) / 2) < (k["cheeks"][1] - k["cheeks"][0]) / 2 + 0.02) & (np.hypot(eye_[:, 0] - n["bar"]["pivot"][0], eye_[:, 1] - n["bar"]["pivot"][1]) < k["eye"] / 2 + 0.3)], "round the launch bar's pivot")
		yield result("layout.gear", "nose arm's eyes across, under the launch bar's pivot", k["eye"], 2 * float(n["bar"]["pivot"][1] - eye_[:, 1].min()), 0.1)
		yield result("layout.gear", "nose arm's eyes' outer faces", k["cheeks"][1], float(np.abs(eye_[:, 2]).max()), 0.05, "BL in")
		# the torque link's disks either side, their inner faces and aft edges at
		# their middle's height, where the round reaches furthest
		k = c["disk"]
		cut = level(k["at"][1])
		disks = some(cut[cut[:, 0] > k["at"][0] - 1.0], "at the torque link's disks")
		yield result("layout.gear", "nose torque link's disks' inner faces", k["buttline"], np.abs(disks[:, 2]).min(), 0.05, "BL in")
		yield result("layout.gear", "nose torque link's disks' aft edge", k["at"][0] + k["radius"], disks[:, 0].max(), 0.1, "FS in")
		# the pin across the pivot plates' heads: how far it stands out
		ends_ = np.unique(jet.points(["gear_nose_strut"], down), axis=0)
		k = c["shaft"]
		ends_ = some(ends_[np.hypot(ends_[:, 0] - k["at"][0], ends_[:, 1] - k["at"][1]) < 0.8], "at the pivot plates' pin")
		yield result("layout.gear", "nose pivot plates' pin's end", k["reach"][1], float(np.abs(ends_[:, 2]).max()), 0.05, "BL in")
		# what stands to one side of the post, on a node of its own: the
		# steering's upright body to port, its two diameters, its middle and its
		# foot; the valve block and the pipe on top of it
		parts_ = {m: jet.model.parts(verify.pose(jet.joints, down), materials=(m,)).get("gear_nose_block") for m in ("white", "hub", "rubber")}
		parts_ = {m: np.unique(FRAME.source(p.reshape(-1, 3)), axis=0) if p is not None else np.zeros((0, 3)) for m, p in parts_.items()}
		whole = np.concatenate(list(parts_.values()))
		k = c["steering"]
		body = parts_["white"][np.hypot(parts_["white"][:, 0] - k["at"][0], parts_["white"][:, 2] - k["at"][1]) < max(k["diameters"]) / 2 + 0.05]
		body = some(body[body[:, 2] < k["at"][1]], "on the steering's body")
		for label, across_, low, high in (("upper", k["diameters"][0], k["waterlines"][1] + 0.1, k["waterlines"][2] - 0.1), ("lower", k["diameters"][1], k["waterlines"][0] + 0.1, k["waterlines"][1] - 0.5)):
			ring_ = some(body[(body[:, 1] > low) & (body[:, 1] < high)], f"on the steering's {label} body")
			yield result("layout.gear", f"nose steering's {label} body's port side", k["at"][1] - across_ / 2, float(ring_[:, 2].min()), 0.08, "BL in")
			yield result("layout.gear", f"nose steering's {label} body across", across_, float(np.ptp(ring_[:, 0])), 0.12)
		yield result("layout.gear", "nose steering's body's foot", k["waterlines"][0], float(body[:, 1].min()), 0.05, "WL in")
		k = c["block"]
		low, high = k["waterlines"]
		for label, material_, w0, w1 in (("block", "hub", low, high - k["cap"]), ("block's cap", "rubber", high - k["cap"], high)):
			p = parts_[material_]
			p = some(p[(p[:, 1] > low - 0.1) & (p[:, 1] < high + 0.1) & (p[:, 2] < max(k["buttlines"]) + 0.1) & (p[:, 0] > k["stations"][0] - 0.1)], f"on the steering's {label}")
			for what, want, got in (("front", k["stations"][0], p[:, 0].min()), ("back", k["stations"][1], p[:, 0].max()), ("outer side", min(k["buttlines"]), p[:, 2].min()), ("bottom", w0, p[:, 1].min()), ("top", w1, p[:, 1].max())):
				yield result("layout.gear", f"nose steering's {label}'s {what}", want, float(got), 0.05, "in")
		pipe = k["pipe"]
		tube = parts_["white"]
		tube = some(tube[(np.hypot(tube[:, 0] - pipe["at"][0], tube[:, 2] - pipe["at"][1]) < pipe["diameter"] / 2 + 0.05) & (tube[:, 1] > low + 0.5)], "on the pipe by the block")
		yield result("layout.gear", "nose steering's pipe's top", pipe["top"], tube[:, 1].max(), 0.05, "WL in")
		yield result("layout.gear", "nose steering's pipe across", pipe["diameter"], float(np.ptp(tube[:, 0])), 0.08)
		# the boxes, bolts, connectors and lines round it: each box's corners,
		# each round's rims and each line's own path, the furthest any one of
		# them lies from the metal of its finish
		off = 0.0
		for stations, waterlines, buttlines, finish_ in c["boxes"]:
			corners = np.array([[f, w, b] for f in stations for w in waterlines for b in buttlines], float)
			off = max(off, float(np.linalg.norm(some(parts_[finish_], f"in {finish_}")[None] - corners[:, None], axis=2).min(1).max()))
		yield result("layout.gear", "nose leg's boxes' corners off their places, the most", 0.0, off, 0.25, "in")
		off = 0.0
		for p, q, across_, finish_ in c["rounds"]:
			p, q = np.array(p, float), np.array(q, float)
			way = (q - p) / np.linalg.norm(q - p)
			for end_ in (p, q):
				v = parts_[finish_] - end_
				rim = np.linalg.norm(np.cross(v, way), axis=1)[(np.abs(v @ way) < 0.03) & (np.linalg.norm(v, axis=1) < across_ / 2 + 0.15)]
				off = max(off, abs(float(rim.max()) - across_ / 2) if len(rim) else 9.0)
		yield result("layout.gear", "nose leg's round fittings' rims off their size, the most", 0.0, off, 0.05, "in")
		off = 0.0
		on_post, on_fork, on_catch = (jet.points(list(n_), down).reshape(-1, 3, 3) for n_ in (("gear_nose_strut", "gear_nose_block"), ("gear_nose_oleo",), ("gear_nose_holdback",)))
		for line in c["hoses"]:
			off = max(off, mislaid(some(parts_[line["finish"]], f"in {line['finish']}"), line["path"], on_post, line["diameter"] / 2 + 0.1) - line["diameter"] / 2)
		yield result("layout.gear", "nose leg's lines off their paths, the most past their own thickness", 0.0, max(0.0, off), 0.1, "in")
		# and every corner the rest of the leg's fittings are given by, each
		# fitting's furthest from what is built (layout.gear legs nose castings):
		# a rounded corner's by what its rounding takes off
		both = lambda points, *faces: [(f_, w_, s_ * b_) for f_, w_ in points for b_ in faces for s_ in (-1, 1)]
		ring = lambda middle, radius, across=(1, 0, 0), up=(0, 1, 0): [np.array(middle, float) + radius * (math.cos(a) * np.array(across, float) + math.sin(a) * np.array(up, float)) for a in np.radians(range(0, 360, 45))]
		post_ = np.unique(np.concatenate([jet.points([name_], down) for name_ in ("gear_nose_strut", "gear_nose_block")]), axis=0)
		on_wheel, on_oleo, on_bar = (np.unique(jet.points([name_], down), axis=0) for name_ in ("gear_nose_wheel", "gear_nose_oleo", "gear_nose_holdback"))
		st, dk, ln, pl, sh, fk_, hb, ey, wb, vl = (c[k_] for k_ in ("steering", "disk", "link", "plates", "shaft", "fork", "holdback", "eyes", "web", "valve"))
		around, tall_, high_, turn_ = st["plate"]
		body_ = st["diameters"][0] / 2
		plate_ = [(st["at"][0] - (body_ + 0.04) * math.cos(a), high_ + h_ * tall_ / 2, st["at"][1] - (body_ + 0.04) * math.sin(a)) for a in (math.radians(turn_) + s_ * around / body_ / 2 for s_ in (-1, 1)) for h_ in (-1, 1)]
		rod_ = np.array([*ln["from"], 0.0]) - np.array([*ln["to"], 0.0])
		rod_ /= np.linalg.norm(rod_)
		square = np.cross(rod_, [0.0, 0.0, 1.0])
		(l0, l1), lug_, proud_ = ey["lug"]
		outer_face = dk["buttline"] + dk["thickness"]
		flat = lambda points: np.asarray(points, float)[:, :2]
		for label, built, places, slack in (
				("steering's lugs", post_, [(f_, w_, st["reach"][2]) for f_ in st["reach"][:2] for lug in st["lugs"] for w_ in lug], 0.15),
				("steering's plate", post_, plate_, 0.05),
				("torque link's levers", post_, both(dk["lever"], outer_face + 0.16), 0.05),
				("torque link's cranks", post_, both(dk["crank"], dk["buttline"] + 0.65), 0.2),
				("torque link's rods' ends", post_, [p_ for s_ in (-1, 1) for end_ in (ln["from"], ln["to"]) for p_ in ring((*end_, s_ * ln["buttline"]), ln["diameter"] / 2, square, (0, 0, 1))], 0.12),
				("pivot plates", post_, both(pl["outline"], pl["buttline"] + pl["thickness"] / 2), 0.25),
				("pivot plates' pin", post_, [p_ for s_ in (-1, 1) for at_, across_ in ((sh["reach"][0], sh["diameters"][0]), (sh["reach"][0], sh["diameters"][1]), (sh["reach"][1], sh["diameters"][1] - 0.2)) for p_ in ring((*sh["at"], s_ * at_), across_ / 2)], 0.15),
				("eye rings' lugs", post_, both([(f_, w_) for f_ in (l0, l1) for w_ in lug_], n["post"] / 2 + proud_), 0.2),
				("valve block's rims", post_, [((vl["stations"][0] + vl["stations"][1]) / 2, w_, s_ * vl["width"] / 2) for w_ in vl["waterlines"] for s_ in (-1, 1)], 0.2),
				("arm's eyes' inner faces", post_, both(c["arm"]["outline"][:1], c["arm"]["cheeks"][0]), 0.25),
				("block", post_, [(f_, w_, b_) for f_ in c["block"]["stations"] for w_ in c["block"]["waterlines"] for b_ in c["block"]["buttlines"]], 0.25),
				("web's outline", np.unique(flat(post_), axis=0), wb["outline"], 0.4),
				("web's pocket's edge", np.unique(flat(post_), axis=0), wb["pocket"]["lower"], 0.3),
				("fork's outline", on_oleo, both(fk_["outline"], fk_["width"] / 2), 0.4),
				("fork's collar", on_oleo, ring((n["oleo"][0], fk_["collar"][1], 0.0), fk_["collar"][0] / 2, up=(0, 0, 1)), 0.2),
				("holdback", on_bar, both(hb["outline"], hb["width"] / 2), 0.25),
				("holdback's spring's ends", np.unique(flat(on_bar), axis=0), [np.array(hb["spring"][k_]) + s_ * hb["coil"] / 2 * np.array([-(hb["spring"][1][1] - hb["spring"][0][1]), hb["spring"][1][0] - hb["spring"][0][0]]) / math.dist(*hb["spring"]) for k_ in (0, 1) for s_ in (-1, 1)], 0.3),   # its coils' turns differ by 0.25
				("lines' ends", whole, [line["path"][k_] for line in c["hoses"] for k_ in (0, -1)], None)):
			if slack is None:   # past their own thickness
				yield result("layout.gear", f"nose leg's {label} off their places, the most past their own thickness", 0.0, max(0.0, max(mislaid(whole, [line["path"][k_] for k_ in (0, -1)], on_post, line["diameter"] / 2 + 0.05) - line["diameter"] / 2 for line in c["hoses"])), 0.05, "in")
			else:
				yield result("layout.gear", f"nose leg's {label} off their places, the most", 0.0, astray(built, places) if built.shape[1] == 2 else mislaid(built, places, on_fork if built is on_oleo else on_catch if built is on_bar else on_post, slack), slack, "in")
		hub_ = on_wheel - [(on_wheel[:, 0].max() + on_wheel[:, 0].min()) / 2, gear["axles"]["nose"], 0.0]
		for label, at_, across_ in (("inside the fork", 4.2, fk_["tube"][0]), ("at the wheels", 6.0, fk_["tube"][1])):
			rim = hub_[(np.abs(np.abs(hub_[:, 2]) - at_) < 0.02) & (np.hypot(hub_[:, 0], hub_[:, 1]) < 3.0)]
			yield result("layout.gear", f"nose axle across, {label}", across_, 2 * float(np.hypot(rim[:, 0], rim[:, 1]).max()) if len(rim) else 0.0, 0.05, "in")
		# the oleo's fork and the holdback, gear down
		oleo = np.unique(jet.points(["gear_nose_oleo"], down), axis=0)
		k = c["holdback"]
		held = np.unique(jet.points(["gear_nose_holdback"], down), axis=0)
		p = held[held[:, 0] > max(f for f, _ in c["fork"]["outline"]) + 0.5]
		if not len(p):
			raise KeyError("no nose holdback aft of the fork")
		yield result("layout.gear", "nose holdback's tail", max(f for f, _ in k["outline"]), p[:, 0].max(), 0.3, "FS in")
		yield result("layout.gear", "nose holdback's spring's top", max(w for _, w in k["spring"]) + k["coil"] / 2, p[:, 1].max(), 0.3, "WL in")
		# with the oleo out, in flight, the bar lies folded up along the piston's
		# aft face as the photos in flight show it (layout.gear where): nothing of
		# it further aft of its root than its own depth with the spring on it
		root_ = min(f for f, _ in k["outline"])
		depth = max(w for _, w in k["spring"]) + k["coil"] / 2 - min(w for _, w in k["outline"])
		held = np.unique(jet.points(["gear_nose_holdback"], {"gear": 1}), axis=0)
		yield result("layout.gear", "nose holdback's reach aft of its root past its own depth, the oleo out", 0.0, max(0.0, float(held[:, 0].max()) - root_ - depth - 0.5), 0.0, "in")
		k = c["fork"]
		p = oleo[(oleo[:, 1] < gear["axles"]["nose"] + 0.5) & (oleo[:, 0] < 285.0)]
		yield result("layout.gear", "nose fork's bottom", min(w for _, w in k["outline"]), p[:, 1].min(), 0.3, "WL in")
		# the strut's lamps, gear down (layout.lights gear): the landing lamp's
		# lens (its front, its middle, its size) and the approach lights' three
		# lenses (the middle one's place, their spacing)
		lit, spots = np.unique(jet.points(["lamp_gear_nose", "lamp_approach_green", "lamp_approach_amber", "lamp_approach_red"], down), axis=0), F["layout"]["lights"]
		landing = np.array(spots["points"]["landing"]["at"], float)
		near = lit[np.linalg.norm(lit - landing, axis=1) < 4.0]
		if not len(near):
			raise KeyError("no landing lens near the landing light's point")
		yield result("layout.lights", "landing lamp's lens front", landing[0], near[:, 0].min(), 0.8, "FS in")
		for i, unit in ((1, "WL"), (2, "BL")):
			yield result("layout.lights", "landing lamp's lens middle", landing[i], (near[:, i].min() + near[:, i].max()) / 2, 0.8, f"{unit} in")
		yield result("layout.lights", "landing lamp's lens across", spots["gear"]["landing"]["diameter"] - 0.6, near[:, 1].max() - near[:, 1].min(), 0.5, "in")
		approach = np.array(spots["points"]["approach"]["at"], float)
		spacing = spots["gear"]["approach"]["spacing"]
		middles = []
		for k in (1, 0, -1):
			lens = lit[np.linalg.norm(lit - (approach + [0, k * spacing, 0]), axis=1) < 0.9]
			if not len(lens):
				raise KeyError(f"no approach lens {k:+d} from the amber one")
			middles.append((lens.min(axis=0) + lens.max(axis=0)) / 2)
		for i, unit in enumerate(("FS", "WL", "BL")):
			yield result("layout.lights", "approach lights' amber lens", approach[i], middles[1][i], 0.8, f"{unit} in")
		yield result("layout.lights", "approach lights' lenses apart, green to red", 2 * spacing, middles[0][1] - middles[2][1], 0.3, "in")
		# the box behind its lenses: none of the housing round them stands
		# further out along the way the lenses face than their own fronts
		turn = math.radians(spots["gear"]["approach"]["facing"])
		facing = np.array([-math.cos(turn), 0.0, -math.sin(turn)])   # forward and to the left, in stations and buttlines
		housing = np.unique(jet.points(["gear_nose_lamps"], down), axis=0)
		box = housing[np.linalg.norm(housing - approach, axis=1) < 6.0]
		lenses = lit[np.linalg.norm(lit - approach, axis=1) < 2 * spacing + 1.0]
		if not len(box):
			raise KeyError("no approach lights' box near the amber lens")
		yield result("layout.lights", "approach lights' box standing out ahead of its lenses' fronts", 0.0, max(0.0, float((box @ facing).max() - (lenses @ facing).max())), 0.05, "in")
		# the nose drag brace with the gear down (layout.gear legs nose): the
		# cylinder's pin in the fuselage and the rod's eye on the web's pin,
		# each its part's hinge; the brace's lean between them; the rod showing
		# past the cylinder's end
		worlds = jet.model.worlds(verify.pose(jet.joints, down))
		def origin(name):
			if name not in jet.model.index:
				raise KeyError(f"not built: {name}")
			return FRAME.source(worlds[jet.model.index[name]][:3, 3][None])[0]
		act = n["actuator"]
		cylinder_pin, eye = origin("gear_nose_brace"), origin("gear_nose_brace_rod")
		for i, unit in enumerate(("FS", "WL", "BL")):
			yield result("layout.gear", "nose drag brace's cylinder pin", (act["pin"] + [0.0])[i], cylinder_pin[i], 0.05, f"{unit} in")
			yield result("layout.gear", "nose drag brace's rod eye", (n["brace"][:2] + [0.0])[i], eye[i], 0.5, f"{unit} in")
		line = cylinder_pin - eye
		yield result("layout.gear", "nose drag brace's lean from vertical", n["brace"][2], math.degrees(math.atan2(math.hypot(line[0], line[2]), line[1])), 1.0, "deg")
		yield result("layout.gear", "nose drag brace's rod showing", act["showing"], float(np.linalg.norm(line)) - act["cylinder"], 1.0)
		# the cylinder's diameters, cut square to the brace: halfway between its
		# bands, at the first of them and through its collar's end, clear of the
		# valve standing on it, each over its upper half, clear of the line
		# along its flank and its hangers; and the
		# rod's, its polished body's furthest from the brace's axis
		u = -line / np.linalg.norm(line)
		over = np.cross(u, [0.0, 0.0, 1.0])
		over *= math.copysign(1, over[1])
		(first, band), (second, _) = act["barrel"]["bands"]
		c0, c1, collar = act["barrel"]["collar"]
		for what, along, want in (("cylinder diameter, across its widest", (first + second) / 2, act["diameters"][0]), ("cylinder's band across", first, band), ("cylinder's collar across", c1 - 0.25, collar), ("cylinder's neck across", act["barrel"]["start"] - 2, act["barrel"]["neck"])):
			c = jet.cut(["gear_nose_brace"], cylinder_pin + u * along, u, down) - (cylinder_pin + u * along)
			c = c[c @ over > 0.5] if len(c) else c
			if not len(c):
				raise KeyError(f"no nose drag brace cylinder {along:g} in from its pin")
			yield result("layout.gear", f"nose drag brace's {what}", want, 2 * float(np.linalg.norm(c, axis=1).max()), 0.1)
		# and, apart from the numbers it was built from, where dvids9820808 sees
		# the barrel's axis and the door's near lower edge (layout.gear legs
		# nose actuator seen), which between them place its upper pin
		seen = act["seen"]
		for fs, wl in seen["axis"]:
			away = np.array([fs, wl, 0.0]) - cylinder_pin
			yield result("layout.gear", f"nose drag brace's axis off where dvids9820808 sees it at FS {fs:g}", 0.0, float(away @ over), 0.5)
		for fs, wl in seen["door"]:
			c = jet.cut([TRAY], [fs, 0.0, 0.0], [1.0, 0.0, 0.0], down)
			c = c[c[:, 2] > act["door"]["half"] - 0.3] if len(c) else c
			if not len(c):
				raise KeyError(f"no {TRAY} at FS {fs}")
			yield result("layout.gear", f"nose drag brace's door's near lower edge at FS {fs:g}, gear down", wl, float(c[:, 1].min()), 0.6, "WL in")
		# closed, the door as the view from below casts it (seen below): its half
		# width ahead of its flare, where that starts and ends, and its bend
		q = np.unique(jet.points([TRAY]), axis=0)
		q = q[q[:, 1] < q[:, 1].min() + 1.2]
		below_ = seen["below"]
		ahead = q[(q[:, 0] > act["door"]["bend"] + 1) & (q[:, 0] < below_["flare"][0] - 1)]
		yield result("layout.gear", "nose drag brace's door closed, half its width ahead of its flare", below_["half"], float(np.abs(ahead[:, 2]).max()), 0.3, "BL in")
		yield result("layout.gear", "nose drag brace's door closed, half its width at its aft end", below_["wide"], float(np.abs(q[:, 2]).max()), 0.3, "BL in")
		broad = q[np.abs(q[:, 2]) > np.abs(q[:, 2]).max() - 0.02]
		yield result("layout.gear", "nose drag brace's door closed, its flare's aft end", below_["flare"][1], float(broad[:, 0].min()), 1.0, "FS in")
		yield result("layout.gear", "nose drag brace's door closed, its aft end", below_["aft"], float(q[:, 0].max()), 1.0, "FS in")
		yield result("layout.gear", "nose drag brace's door closed, its bend", below_["bend"], float(q[:, 0].min()), 1.0, "FS in")
		# its front end turned up behind the long door, clear of the rod over it
		up_ = np.unique(jet.points(["gear_nose_door_ramp"]), axis=0)
		front_ = up_[up_[:, 0] < up_[:, 0].min() + 0.1]
		yield result("layout.gear", "nose drag brace's door's front end, closed", seen["front"][0], float(up_[:, 0].min()), 1.0, "FS in")
		yield result("layout.gear", "nose drag brace's door's front end, closed", seen["front"][1], float(front_[:, 1].min()), 0.8, "WL in")
		body = jet.model.parts(verify.pose(jet.joints, down), materials=("chrome",)).get("gear_nose_brace_rod")
		if body is None:
			raise KeyError("no polished nose drag brace rod")
		q = FRAME.source(body.reshape(-1, 3)) - cylinder_pin
		yield result("layout.gear", "nose drag brace's rod diameter, across its widest", act["diameters"][1], 2 * float(np.linalg.norm(q - np.outer(q @ u, u), axis=1).max()), 0.1)
		# the rod's end fitting: from the web's pin to where the polished body begins
		yield result("layout.gear", "nose drag brace's rod fitting, the pin to its polished body", act["fitting"], float(np.linalg.norm(line)) - float((q @ u).max()), 0.3)
		# round and as broad as the rod where it meets it, no collar standing
		# proud (dvids9820808 and 9820799)
		white = jet.model.parts(verify.pose(jet.joints, down), materials=("white",)).get("gear_nose_brace_rod")
		if white is None:
			raise KeyError("no white end fitting on the nose drag brace's rod")
		w_ = FRAME.source(white.reshape(-1, 3)) - cylinder_pin
		w_ = w_[w_ @ u < float((w_ @ u).min()) + 0.05]   # it flares to the yoke from there
		yield result("layout.gear", "nose drag brace's rod's fitting across, where the rod meets it", act["diameters"][1], 2 * float(np.linalg.norm(w_ - np.outer(w_ @ u, u), axis=1).max()), 0.15)
		# closed, no part of the tray's white walls shows under its own skin
		rest_ = verify.pose(jet.joints, {})
		walls_, skins_ = (jet.model.parts(rest_, materials=(m,)).get(TRAY) for m in ("white", "paint"))
		if walls_ is None or skins_ is None:
			raise KeyError(f"no walls or no skin on {TRAY}")
		worst = None
		for fs in np.linspace(act["door"]["bend"] + 1, act["door"]["wall_end"] - 1, 15):
			across_ = [FRAME.source(verify.cut(t, FRAME.model([fs, 0.0, 0.0]), FRAME.axes @ np.array([1.0, 0.0, 0.0])).reshape(-1, 3))[:, [2, 1]] for t in (walls_, skins_)]
			got = poking(across_[0], across_[1].reshape(-1, 2, 2))
			worst = got if worst is None else worst if got is None else max(worst, got)
		if worst is None:
			raise KeyError(f"no walls over the skin of {TRAY}")
		yield result("layout.gear", "nose drag brace's door closed, its walls showing below its skin", 0.0, max(0.0, worst), 0.0)
		# the points file's gear, which the engine seats the wheels by: each
		# axle where the model stands it as the photos do (the wheel's hinge),
		# and the nose oleo's static drive, its stroke from its length in flight
		told_gear = jet.document["points"]["gear"]
		for leg in ("nose", "left", "right"):
			hub, axle = origin(f"gear_{leg}_wheel"), FRAME.source(np.array(told_gear[leg]["axle"], float)[None])[0]
			yield result("layout.gear", f"{leg} axle in the points file off the wheel's hub as the jet stands", 0.0, float(np.linalg.norm(hub - axle)), 0.1)
		yield result("layout.gear", "nose oleo's static drive in the points file", down["oleo.nose"], told_gear["nose"]["static"], 1e-4, "m")
		# nothing of the cylinder (its strip's brackets) reaches past its end
		q = np.unique(jet.points(["gear_nose_brace"], down), axis=0)
		yield result("layout.gear", "nose drag brace's cylinder's parts past its end", 0.0, max(0.0, float(((q - cylinder_pin) @ u).max()) - act["cylinder"]), 0.05)
		# each door open as the photos show it: its lowest point
		doors = gear["doors"]
		def skin(station, height):
			# the fuselage's outboard buttline at a height, on the right, a hair
			# aft of the station: a hinge station is a seam of the skin, where a
			# cut through it meets only edges
			c = jet.cut(["fuselage"], [station + 0.01, 0, 0], [1, 0, 0])
			a_, b_ = c[0::2], c[1::2]
			hit = ((a_[:, 1] - height) * (b_[:, 1] - height) < 0) & (np.maximum(a_[:, 2], b_[:, 2]) > 0)
			if not hit.any():
				raise KeyError(f"no fuselage at FS {station}, WL {height}")
			t = (height - a_[hit, 1]) / (b_[hit, 1] - a_[hit, 1])
			return float((a_[hit, 2] + (b_[hit, 2] - a_[hit, 2]) * t).max())

		# the forward doors open, their tops where they hinge, at the marks' heights
		fwd = doors["forward"]
		q = jet.points(["gear_nose_door_right"], down)
		for (station, _), height in zip(fwd["hinge"], fwd["height"]):
			near = q[np.abs(q[:, 0] - station) < 2.0]
			if not len(near):
				raise KeyError(f"no gear_nose_door_right near FS {station}")
			yield result("layout.gear", f"gear_nose_door_right open, its top at FS {station:g}", height, near[:, 1].max(), 1.0, "WL in")
		# each nose door's free edge, open: the middle of its two ends (a rigid
		# door hinged on the build's skin leans 2-2.5 in otherwise than the
		# photos' at one end of the forward and long doors, the skin's slope at
		# the bay's edges: #71)
		for key, names in (("forward", ["gear_nose_door_right", "gear_nose_door_left"]), ("long", ["gear_nose_door_long"])):
			for name in names:
				q = jet.points([name], down)
				ends = []
				marks = doors[key]["edge"]["left" if name.endswith("left") else "right"] if key == "forward" else doors[key]["edge"]
				for fs, wl, bl in marks:
					near = q[np.abs(q[:, 0] - fs) < 2.0]
					if not len(near):
						raise KeyError(f"no {name} near FS {fs}")
					ends.append(near[np.argmin(near[:, 1])])
				got, want = np.mean(ends, axis=0), np.mean(np.array(marks, float), axis=0)
				if "height" in doors[key]:
					# the forward doors' marks are their open outer faces: their
					# hinges stand on the skin at the marks' heights, and the free
					# edge comes in by as much
					want[2] -= float(np.mean([b - skin(f, h) for (f, b), h in zip(doors[key]["hinge"], doors[key]["height"])]))
				yield result("layout.gear", f"{name} open, its free edge's middle", want[1], got[1], 1.5, "WL in")
				yield result("layout.gear", f"{name} open, its free edge's middle", want[2], abs(got[2]), 1.5, "BL in")
		# closed, the forward doors meet at the seam the views from below see,
		# left of the centreline (doors forward seam)
		for name, reach in (("gear_nose_door_right", min), ("gear_nose_door_left", max)):
			q = jet.points([name])
			for fs, _ in doors["forward"]["hinge"]:
				near = q[np.abs(q[:, 0] - fs) < 1.0]
				if not len(near):
					raise KeyError(f"no {name} near FS {fs}")
				yield result("layout.gear", f"{name} closed, its free edge at FS {fs:g}", doors["forward"]["seam"], float(reach(near[:, 2])), 0.1, "BL in")
		# closed, the long nose door and the outer main doors span what the
		# views from below see: their edges' buttlines at each end, the outer
		# doors' front and aft stations
		q = jet.points(["gear_nose_door_long"])
		swung = jet.points(["gear_nose_door_long"], down)
		for (fs, hinge), (_, free) in zip(doors["long"]["hinge"], doors["long"]["free"]):
			# open, its hinge edge turned up behind the skin beside it: no sky
			# between them from the side (dvids9820808)
			inward_ = 1.5 * math.copysign(1, np.mean([s for s, _ in doors["long"]["hinge"]]) - fs)
			c = jet.cut(["fuselage"], [fs + inward_, 0.0, 0.0], [1.0, 0.0, 0.0])
			beside = c[(np.abs(c[:, 2] - hinge) < 0.6) & (c[:, 1] < 95.0)]
			top = swung[np.abs(swung[:, 0] - fs - inward_) < 1.5]
			if not len(beside) or not len(top):
				raise KeyError(f"no skin beside gear_nose_door_long, or no door, near FS {fs}")
			yield result("layout.gear", f"long nose door open, sky between its top and the skin at FS {fs:g}", 0.0, max(0.0, float(beside[:, 1].max() - top[:, 1].max())), 0.02)
			near = q[np.abs(q[:, 0] - fs) < 1.5]
			if not len(near):
				raise KeyError(f"no gear_nose_door_long near FS {fs}")
			yield result("layout.gear", f"long nose door closed, its hinge at FS {fs:g}", hinge, near[:, 2].max(), 0.5, "BL in")
			yield result("layout.gear", f"long nose door closed, its free edge at FS {fs:g}", free, near[:, 2].min(), 0.5, "BL in")
		# and its free edge where each photo from below casts it (doors long
		# cast), within the half inch the two photos agree to: the casts, not
		# the build's own input, so a free edge moved again shows here
		for photo, fs, want, got in cast_edge(lambda fs: jet.cut(["gear_nose_door_long"], [fs, 0.0, 0.0], [1.0, 0.0, 0.0]), doors["long"]["cast"]):
			yield result("layout.gear", f"long nose door closed, its free edge at FS {fs:g} where {photo} casts it", want, got, 0.5, "BL in")
		o = doors["outer"]
		for side in ("left", "right"):
			q = jet.points([f"gear_door_outer_{side}"])
			yield result("layout.gear", f"{side} outer main door closed, its front", o["hinge"][0], q[:, 0].min(), 0.5, "FS in")
			yield result("layout.gear", f"{side} outer main door closed, its aft edge", o["hinge"][1], q[:, 0].max(), 0.5, "FS in")
			yield result("layout.gear", f"{side} outer main door closed, its hinge", o["hinge"][2], np.abs(q[:, 2]).max(), 0.5, "BL in")
			yield result("layout.gear", f"{side} outer main door closed, its inboard edge", o["seam"], np.abs(q[:, 2]).min(), 0.5, "BL in")
			# open, its top edge where the photos put it, and the red lip that
			# hangs below its lower one
			for fs, wl, bl in o["top"]:
				k = np.argmin(np.hypot(q[:, 0] - fs, np.abs(q[:, 2]) - o["hinge"][2]) + np.where(q[:, 1] < 85, 0.0, 99.0))
				miss = jet.points([f"gear_door_outer_{side}"], down)[k] - [0, wl, bl if side == "right" else -bl]
				yield result("layout.gear", f"{side} outer main door open, its top at FS {fs:g} off the photos'", 0.0, math.hypot(*miss[1:]), 1.0, "in")
			# half way along both, since the door's edge runs down aft
			half = (o["hinge"][0] + o["hinge"][1]) / 2
			moved = np.array(o["free"][0][1]) / 2 + np.array(o["free"][1][1]) / 2 - [half, 0.0, 0.0]
			hung, lip = (jet.cut([f"gear_door_{piece}_{side}"], [half + moved[0], 0.0, 0.0], [1.0, 0.0, 0.0], down).reshape(-1, 3)[:, 1].min() for piece in ("outer", "lip"))
			yield result("layout.gear", f"{side} outer main door open, how far its red lip hangs below it", o["lip"]["hang"], hung - lip, 0.15, "in")
		# each main door panel: closed, a corner of the build's at each corner
		# the views from below put; open, each of those corners where the
		# gear-down photos put it (the corner pairs its turn was fitted to),
		# less the stations' common offset between the two solves
		panels = (("gear_door_inner", doors["inner"]["forward"]), ("gear_door_strip", doors["inner"]["strip"]), ("gear_door_outer", doors["outer"]))
		for side, sign in (("left", -1), ("right", 1)):
			for name, e in panels:
				# a panel opened `beyond` its fit (the inner forward doors
				# clearing the side brace's spool, the user's ruling) is judged
				# at the angle the photos fit, that much short of its open one:
				# its corners are where the photos put them only there (allowing
				# the arc instead passed a corner up to 5.4 in off any way)
				node = f"{name}_{side}"
				fitted = down
				if e.get("beyond"):
					angle = verify.setting(jet.joints[node], node, verify.driven(jet.joints, down))
					fitted = {**down, "joints": {node: angle - math.copysign(math.radians(e["beyond"]), angle)}}
				rest, opened = jet.points([node]), jet.points([node], fitted)
				outline = e.get("outline") or [[e["hinge"][0], e["seam"]], [e["hinge"][0], e["hinge"][2]], [e["hinge"][1], e["hinge"][2]], [e["hinge"][1], e["seam"]]]
				for fs, bl in outline:
					gap = np.hypot(rest[:, 0] - fs, rest[:, 2] - sign * bl).min()
					yield result("layout.gear", f"{name}_{side} closed, a corner at FS {fs:g}, BL {sign * bl:g}", 0.0, float(gap), 0.6, "in")
				for (fs, bl), (tf, tw, tb) in e["free"]:
					k = np.argmin(np.hypot(rest[:, 0] - fs, rest[:, 2] - sign * bl) + np.where(rest[:, 1] < 85, 0.0, 99.0))
					miss = float(np.linalg.norm(opened[k] - [tf - doors["offset"], tw, sign * tb]))
					fit = f" to its fit ({e['beyond']:g} deg short of open)" if e.get("beyond") else ""
					yield result("layout.gear", f"{name}_{side} open{fit}, its corner from FS {fs:g}, BL {sign * bl:g} off the photos'", 0.0, miss, 1.5, "in")
			# what stands on the inner door's inner face: how deep its red walls
			# and its latch reach in from the skin, the latch's place, and where
			# the plate ends short of what swings past behind it
			pad, node = doors["inner"]["forward"]["pad"], f"gear_door_pad_{side}"
			skin = FRAME.source(jet.faces(f"gear_door_inner_{side}").reshape(-1, 3)).reshape(-1, 3, 3)
			parts = {finish: FRAME.source(jet.model.parts(verify.pose(jet.joints, {}), materials=(finish,))[node].reshape(-1, 3)) for finish in ("white", "rubber")}
			# its walls along the door's front and outboard edges, and the latch, both dark
			(s0, s1), (q0, q1) = pad["latch"]["stations"], pad["latch"]["across"]
			dark = parts["rubber"]
			own = (dark[:, 0] > s0 - 0.5) & (dark[:, 0] < s1 + 0.5) & (np.abs(dark[:, 2]) > q0 - 0.5) & (np.abs(dark[:, 2]) < q1 + 0.5)
			latch = dark[own]
			yield result("layout.gear", f"{node}'s dark walls, their deepest under the skin", pad["depth"], float(closest(dark[~own], skin).max()), 0.05, "in")
			yield result("layout.gear", f"{node}'s plate, its deepest under the skin", pad["depth"], float(closest(parts["white"], skin).max()), 0.05, "in")
			yield result("layout.gear", f"{node}'s latch, its deepest under the skin", pad["latch"]["depth"][1], float(closest(latch, skin).max()), 0.05, "in")
			for word, got, want in (("front", latch[:, 0].min(), pad["latch"]["stations"][0]), ("aft end", latch[:, 0].max(), pad["latch"]["stations"][1])):
				yield result("layout.gear", f"{node}'s latch, its {word}", want, float(got), 0.3, "FS in")
			plate = parts["white"][(np.abs(parts["white"][:, 2]) > 22) & (parts["white"][:, 0] < 482)]
			yield result("layout.gear", f"{node}'s plate, its aft end", max(row[2] for row in pad["border"]), float(plate[:, 0].max()), 0.3, "FS in")
		c = L["canopy"]
		for k, (st, wl, bl) in enumerate(c["sill"]):
			sill = jet.cut(["canopy"], [st, 100, 0], [1, 0, 0])
			low = sill[sill[:, 2] > 0]
			yield result("layout.canopy", f"canopy's sill at FS {st}", wl, low[:, 1].min() if len(low) else np.inf, 1.0, "WL in")
		# the glass's section: its half-width halfway from the sill to the top, against the fitted superellipse,
		# near each end of the canopy (the exponent runs from one at the bow's foot to the other at the aft
		# corner), aft where the glass alone still makes the section: behind FS 290 the fairing's shoulders
		# rise beside it (flared())
		for st in (250.0, 290.0):
			b = np.interp(st, [p[0] for p in c["sill"]], [p[2] for p in c["sill"]])
			w = np.interp(st, [p[0] for p in c["sill"]], [p[1] for p in c["sill"]])
			glass = jet.cut(["canopy"], [st, 100, 0], [1, 0, 0])
			halfway = w + (glass[:, 1].max() - w) / 2
			near = glass[np.abs(glass[:, 1] - halfway) < 0.4]
			n = np.interp(st, [c["sill"][0][0], c["sill"][-1][0]], c["glass"])
			# the section the exponent draws, and the shell stood the seal's step
			# proud of it along its normal there (layout.motion canopy seal)
			x = (1 - 0.5 ** n) ** (1 / n)
			across, up = x ** (n - 1) / b, 0.5 ** (n - 1) / (glass[:, 1].max() - w)
			seal = F["layout"]["motion"]["canopy"]["value"]["seal"] * across / math.hypot(across, up)
			yield result("layout.canopy", f"glass's half-width halfway up at FS {st:.0f}", b * x + seal, np.abs(near[:, 2]).max() if len(near) else np.inf, 0.3, "BL in")
		# the glass's lower edge, where the metal panel below it meets it, read off two left-side photos
		glass = jet.model.parts(verify.pose(jet.joints, {}), materials=("glass",)).get("canopy", np.zeros((0, 3, 3)))
		crown = lambda st: float(np.interp(st, [p[0] for p in L["spine"]["crown"]], [p[1] for p in L["spine"]["crown"]]))
		for st, wl in c["glass_edge"]:
			across = FRAME.source(verify.cut(glass, FRAME.model([st, 100, 0]), FRAME.axes @ np.array([1.0, 0, 0])).reshape(-1, 3)) if len(glass) else np.zeros((0, 3))
			left = across[across[:, 2] < 0]
			yield result("layout.canopy", f"glass's lower edge at FS {st:g}, left", wl, left[:, 1].min() if len(left) else np.inf, 0.75, "WL in")
		# the bow and the aft edge lean: the glass's lowest stretch starts at the bow's foot and ends at the aft corner
		whole = jet.points(["canopy"])
		foot = whole[whole[:, 1] < c["bow"]["foot"] + 1.0]
		yield result("layout.canopy", "canopy's lowest front (the bow's foot)", c["sill"][0][0], foot[:, 0].min() if len(foot) else np.inf, 0.6, "FS in")
		corner = whole[whole[:, 1] < c["sill"][-1][1] + 1.0]
		yield result("layout.canopy", "canopy's lowest aft (the aft corner)", c["sill"][-1][0], corner[:, 0].max() if len(corner) else np.inf, 0.6, "FS in")
		# no ledge under the sill: the body an inch below it stands within an inch of the sill's buttline
		ledge = 0.0
		for st in (250.0, 280.0, 310.0):
			b = np.interp(st, [p[0] for p in c["sill"]], [p[2] for p in c["sill"]])
			w = np.interp(st, [p[0] for p in c["sill"]], [p[1] for p in c["sill"]])
			body = jet.cut(["fuselage"], [st, 100, 0], [1, 0, 0])
			level = body[np.abs(body[:, 1] - (w - 1.0)) < 0.4]
			if len(level):
				ledge = max(ledge, np.abs(level[:, 2]).max() - b)
		yield result("layout.canopy", "body standing out an inch under the sill", 0.0, max(0.0, ledge), 1.0)
		# the top line behind the crown, as the profiles show it
		for st, wl in c["top"]:
			cut = jet.cut(["canopy"], [st, 100, 0], [1, 0, 0])
			yield result("layout.canopy", f"canopy's top at FS {st:.0f}", wl, cut[:, 1].max() if len(cut) else np.inf, 0.3, "WL in")
		# the hood behind the glass falling over the canopy's aft end to the
		# spine's crown (layout.canopy tail, the side photos' skylines), and the
		# spine running on along the crown behind it
		whole = np.concatenate([jet.points(["fuselage"]).reshape(-1, 3, 3), jet.points(["canopy"]).reshape(-1, 3, 3)])
		end = c["tail"]["end"]
		for st, wl in c["tail"]["top"] + [[s, crown(s)] for s in (end, end + 3.5)]:
			top = lines(whole, "above", np.array([st - 0.01, st, st + 0.01]), np.array([0.0, 0.01]))[0][1]
			yield result("layout.canopy", f"hood's top at FS {st:g} (the side photos' skylines)", wl, top, 0.3, "WL in")
		# the glass ends in its tip under the hood, metal behind it
		yield result("layout.canopy", "glass's aft tip", c["tail"]["glass"], FRAME.source(glass.reshape(-1, 3))[:, 0].max() if len(glass) else np.inf, 0.3, "FS in")
		hood = jet.cut(["canopy"], [c["crown"]["station"], 100, 0], [1, 0, 0])
		yield result("layout.canopy", "canopy crown", c["crown"]["waterline"], hood[:, 1].max(), 0.4, "WL in")
		whole = jet.points(["canopy"])
		yield result("layout.canopy", "canopy's aft end", c["aft"]["station"], whole[:, 0].max(), 0.6, "FS in")
		# the windscreen's glass reaches its frame along the sides at the base
		# line, from the front base down to the bow's foot (a wide U in plan)
		front, bow = c["windscreen"]["station"], c["bow"]["station"]
		glass = jet.worn("windscreen", ("windscreen",))
		for station in (front + 8, (front + bow) / 2, bow - 6):
			base = c["windscreen"]["waterline"] + (c["bow"]["foot"] - c["windscreen"]["waterline"]) * (station - front) / (bow - front)
			low = verify.cut(glass, [station, 0, 0], [1, 0, 0]).reshape(-1, 3)
			yield result("layout.canopy", f"windscreen glass's lowest at FS {station:.0f}, on its base line", base, float(low[:, 1].min()) if len(low) else 999.0, 1.0, "WL in")
		# the windscreen's section above its frame sill (screen): its half-width
		# halfway from the sill to the top against the fitted superellipse, where
		# its exponent is held (FS 198) and rising to the canopy's (FS 220)
		sill = c["screen"] + c["sill"]
		for st in (198.0, 220.0):
			b = np.interp(st, [p[0] for p in sill], [p[2] for p in sill])
			w = np.interp(st, [p[0] for p in sill], [p[1] for p in sill])
			cut = jet.cut(["fuselage", "windscreen"], [st, 100, 0], [1, 0, 0])
			halfway = w + (cut[:, 1].max() - w) / 2 if len(cut) else 0.0
			# where the section's segments cross the halfway height (none: a failure)
			crossings = [a[2] + (b_[2] - a[2]) * (halfway - a[1]) / (b_[1] - a[1]) for a, b_ in cut.reshape(-1, 2, 3) if (a[1] - halfway) * (b_[1] - halfway) <= 0 and a[1] != b_[1]]
			n = np.interp(st, [c["screen_glass"][0], c["sill"][0][0], c["sill"][-1][0]], [c["screen_glass"][1], c["glass"][0], c["glass"][1]])
			yield result("layout.canopy", f"windscreen's half-width halfway up at FS {st:.0f}", b * (1 - 0.5 ** n) ** (1 / n),
				max(np.abs(crossings)) if crossings else np.inf, 0.3, "BL in")
		screen = jet.points(["windscreen"])
		yield result("layout.canopy", "windscreen's front base", c["windscreen"]["station"], screen[:, 0].min(), 0.6, "FS in")
		bow = jet.cut(["canopy", "windscreen"], [c["bow"]["station"], 100, 0], [1, 0, 0])
		yield result("layout.canopy", "bow's top", c["bow"]["waterline"], bow[:, 1].max(), 0.4, "WL in")
		# the glazing's arch drawn smooth from the seat, a foot from the bow:
		# no section every half inch through the windscreen's last 6 in, nor
		# through the bow's frame and the glass to a foot aft of it, turning
		# at one place beyond its own curve (built at the loft's columns, the
		# frame's edge turned 11-12 deg at each)
		bow = c["bow"]["station"]
		for name, first, last in (("windscreen", bow - 6, bow - 0.5), ("canopy", bow + 0.5, bow + 12)):
			turn = max(arch(jet.cut([name], [station, 100, 0], [1, 0, 0])) for station in np.arange(first, last + 0.01, 0.5))
			yield result("layout.canopy", f"{name}'s sections over FS {first:g}-{last:g} turning at one place beyond their curve, the most", 0.0, turn, 2.5, "deg")
		yield from banded(jet.worn("windscreen", ("paint",)), jet.worn("windscreen", ("windscreen",)), jet.worn("canopy", ("paint",)), jet.worn("canopy", ("glass",)), c)
		yield from mounted(jet.worn("canopy", ("paint",)), jet.worn("canopy", ("glass",)), L["panel"]["canopy"])
		yield result("layout.surfaces", "inboard leading-edge flap's outer end", L["surfaces"]["lef"]["inner"][1],
			jet.points(["flap_leading_inner_right"])[:, 2].max(), 0.5, "BL in")
		yield result("layout.surfaces", "aileron's outer end", L["surfaces"]["aileron"][1], jet.points(["aileron_right"])[:, 2].max(), 0.5, "BL in")
		yield result("layout.surfaces", "aileron's inner end", L["surfaces"]["aileron"][0], jet.points(["aileron_right"])[:, 2].min(), 0.5, "BL in")
		yield result("layout.surfaces", "trailing-edge flap's outer end", L["surfaces"]["tef"][1], jet.points(["flap_trailing_right"])[:, 2].max(), 0.5, "BL in")
		# The slot between the flap and the aileron (layout.surfaces): as wide
		# as the photos read it, open behind the hinge line (the inner
		# panel's back cut across it on the line), and kept open through
		# each surface's travel to its limits (tp209033), where the hinge
		# line's sweep turns their ends' faces across the span. Both wings: a
		# strip left in one slot changes no bounding box shape.mirror compares.
		# Each surface is driven by its own joint's drive, since pose() leaves
		# a drive it does not know at rest, and travel that moves neither
		# surface measures nothing and fails
		flap_, aileron_ = L["surfaces"]["tef"][1], L["surfaces"]["aileron"][0]
		limits = F["surfaces"]["limits"]
		for side, sign in (("right", 1), ("left", -1)):
			flap, aileron = f"flap_trailing_{side}", f"aileron_{side}"
			wide = np.abs(jet.points([aileron])[:, 2]).min() - np.abs(jet.points([flap])[:, 2]).max()
			yield result("layout.surfaces", f"{side} slot between the trailing-edge flap and the aileron, its width", aileron_ - flap_, wide, 0.1, "BL in")
			fronts = [jet.cut([part], [0, 0, sign * bl], [0, 0, 1]) for part, bl in ((flap, flap_ - 0.05), (aileron, aileron_ + 0.05))]
			inner = jet.cut([f"wing_inner_{side}"], [0, 0, sign * (flap_ + aileron_) / 2], [0, 0, 1])
			yield result("layout.surfaces", f"{side} slot between the trailing-edge flap and the aileron open behind the hinge line: the inner panel's aft edge in its middle",
				float(np.mean([f[:, 0].min() for f in fronts])) if all(len(f) for f in fronts) else 999.0, float(inner[:, 0].max()) if len(inner) else -999.0, 0.05, "FS in")
			surfaces = lambda posed: [FRAME.source(jet.model.triangles(posed, include=[part]).reshape(-1, 3)).reshape(-1, 3, 3) for part in (flap, aileron)]
			rest = surfaces(verify.pose(jet.joints, {}))
			least, moved = np.inf, 0.0
			for flap_angle in (-limits["tef"]["up"], 0.0, limits["tef"]["down"]):
				for aileron_angle in (-limits["aileron"]["up"], 0.0, limits["aileron"]["down"]):
					posed = surfaces(verify.pose(jet.joints, {jet.joints[flap]["drive"]: math.radians(flap_angle), jet.joints[aileron]["drive"]: math.radians(aileron_angle)}))
					moved = max([moved] + [float(np.abs(p - r).max()) for p, r in zip(posed, rest)])
					least = min(least, apart(*posed))
			yield result("layout.surfaces", f"{side} slot between the trailing-edge flap and the aileron over their travel to its limits, the least, as a share of its width", 1.0, least / wide if wide > 0 and moved > 1.0 else 0.0, 0.25, "share")
			# and with the flaps down under the loads the manual allows there
			# (surfaces.envelope): the wing's flex tilts the two hinge lines
			# apart, and at -2 to -3 g with both at full droop they cross, which
			# no flight with the flaps down reaches. The flap HALF or FULL, the
			# aileron at its droop for that setting (surfaces.tef, droop) and at
			# either limit; a load that bends neither fails
			low, high = F["surfaces"]["envelope"]["flaps"]
			least, bent = np.inf, 0.0
			for setting in ("half", "full"):
				flap_angle, droop = F["surfaces"]["tef"][setting]["value"], F["surfaces"]["droop"][setting]["value"]
				drooped = surfaces(verify.pose(jet.joints, {jet.joints[flap]["drive"]: math.radians(flap_angle), jet.joints[aileron]["drive"]: math.radians(droop)}))
				for aileron_angle in (-limits["aileron"]["up"], droop, limits["aileron"]["down"]):
					for load in (low, high):
						posed = surfaces(verify.pose(jet.joints, {jet.joints[flap]["drive"]: math.radians(flap_angle), jet.joints[aileron]["drive"]: math.radians(aileron_angle), "load": load}))
						if aileron_angle == droop:
							bent = max([bent] + [float(np.abs(p - r).max()) for p, r in zip(posed, drooped)])
						least = min(least, apart(*posed))
			yield result("surfaces.envelope", f"{side} slot between the trailing-edge flap and the aileron, the flaps HALF and FULL at {low:g} to {high:g} g, the least, as a share of its width", 1.0, least / wide if wide > 0 and bent > 0.05 else 0.0, 0.25, "share")
		# where the aileron runs inboard of the fold line, the inner panel stops
		# at its hinge, its aft edge streamwise (parallel to the fold's axis) a
		# seam ahead of the aileron's leading edge at its inner end, so the
		# aileron's nose, turned about the fold, clears it
		stub, fold_ = L["surfaces"]["aileron"][0], value(F["wing"]["fold"])
		hinge = jet.cut(["aileron_right"], [0, 0, stub + 0.05], [0, 0, 1])
		for between in (stub + 1.0, (stub + fold_) / 2, fold_ - 0.5):
			inner = jet.cut(["wing_inner_right"], [0, 0, between], [0, 0, 1])
			yield result("layout.surfaces", f"inner panel's aft edge at BL {between:.1f}, a seam ahead of the aileron's leading edge at its inner end",
				float(hinge[:, 0].min()) - SEAM if len(hinge) else 999.0, float(inner[:, 0].max()) if len(inner) else -999.0, 0.05, "FS in")

	yield from guard("layout", "placements", placements)

	def castings():
		# The main legs' castings and every wheel's detail (layout.gear legs
		# main castings, tyres), gear down: each part's girth on cuts square to
		# its axis, the median over the angles round it of the farthest metal
		# (a lug or a line beside it fills only a few of them); each wheel's
		# tread grooves, holes, bolts, cap and brake counted round its axis
		gear = L["gear"]
		m = gear["legs"]["main"]
		mc = m["castings"]

		def frame(along):
			e1 = np.cross(along, [0.0, 0.0, 1.0]) if abs(along[2]) < 0.9 else np.cross(along, [1.0, 0.0, 0.0])
			e1 /= np.linalg.norm(e1)
			return e1, np.cross(along, e1)

		def girth(names, origin, along, s, drives=down, reach=8.0):
			q = jet.cut(names, list(origin + along * s), list(along), drives)
			if not len(q):
				raise KeyError(f"nothing of {names[0]} {s:.1f} in along it")
			e1, e2 = frame(along)
			v = q - origin
			d = np.linalg.norm(np.cross(v, along), axis=1)
			keep = d < reach
			bins = np.floor((np.arctan2(v[keep] @ e2, v[keep] @ e1) + np.pi) / (2 * np.pi) * 36).astype(int) % 36
			best = np.zeros(36)
			np.maximum.at(best, bins, d[keep])
			return 2 * float(np.median(best[best > 0]))

		def around(q, centre, axis, gap=5.0):
			# how many groups the points make round the axis, a group's
			# neighbours more than `gap` degrees from it (more than the widest
			# step between one part's own corners: the brakes' pistons, wide on
			# a small circle, need 8.5)
			e1, e2 = frame(axis)
			v = q - centre
			a = np.sort(np.degrees(np.arctan2(v @ e2, v @ e1)))
			steps = np.append(np.diff(a), a[0] + 360.0 - a[-1])
			return max(1, int(np.sum(steps > gap)))

		for leg, sgn in (("left", -1), ("right", 1)):
			top = np.array(m["top"], float) * [1, 1, sgn]
			pivot = np.array(m["pivot"], float) * [1, 1, sgn]
			fork = np.array(m["foot"], float) * [1, 1, sgn]
			length = float(np.linalg.norm(fork - top))
			post = (fork - top) / length
			strut = [f"gear_{leg}_strut"]
			yield result("layout.gear", f"{leg} main post's head across", mc["head"]["diameter"], girth(strut, top, post, mc["head"]["length"] - 0.8), 0.15)
			yield result("layout.gear", f"{leg} main post across between its bands", m["post"], girth(strut, top, post, (mc["bands"][0] + mc["bands"][1]) / 2), 0.15)
			# the bands: where the post stands proud of its own girth
			ss = np.arange(mc["head"]["length"] + 1.5, mc["flare"]["from"] - 0.5, 0.1)
			proud = np.array([girth(strut, top, post, s_) > m["post"] + 0.12 for s_ in ss])
			edges = np.flatnonzero(np.diff(proud.astype(int)))
			found = [float((ss[a + 1] + ss[b]) / 2) for a, b in zip(edges[::2], edges[1::2])]
			yield result("layout.gear", f"{leg} main post's clamp bands", len(mc["bands"]), len(found), 0, "bands")
			for want, got in zip(mc["bands"], found):
				yield result("layout.gear", f"{leg} main post's clamp band, in from its top", want, got, 0.2)
			# the tie-down: the lug and its ring past the head's girth, under
			# the head; the ring's lowest point down the post, its reach out of
			# it and its bearing round from forward toward outboard
			strut_points = jet.points(strut, down)
			v = strut_points - top
			s_ = v @ post
			radial = v - np.outer(s_, post)
			d = np.linalg.norm(radial, axis=1)
			td = mc["tiedown"]
			tie = (d > m["post"] / 2 + 1.0) & (s_ > mc["head"]["length"]) & (s_ < mc["bands"][1]) & (v[:, 0] < 0)   # ahead of it: the shock's clevis stands aft
			if not tie.any():
				raise KeyError(f"no {leg} main tie-down past the post")
			yield result("layout.gear", f"{leg} main tie-down ring's lowest point, down the post", td["at"] + td["ring"][0] - td["ring"][1] / 2, float(s_[tie].max()), 0.1)
			yield result("layout.gear", f"{leg} main tie-down's reach from the post's axis", m["post"] / 2 - 0.3 + td["lug"][1] - 0.5 + td["ring"][0] / 2, float(d[tie].max()), 0.1)
			forward = np.array([-1.0, 0.0, 0.0]) - post * (-post[0])
			forward /= np.linalg.norm(forward)
			far = radial[tie][np.argmax(d[tie])]
			outboard = np.array([0.0, 0.0, float(sgn)]) - post * post[2] * sgn
			bearing = math.degrees(math.atan2(far @ (outboard / np.linalg.norm(outboard)), far @ forward))
			yield result("layout.gear", f"{leg} main tie-down's bearing outboard of forward", td["turn"], bearing, 5.0, "deg")
			# the lower casting half way down: its section fore and aft, half
			# way from the post's to the fork's; and three tenths of the way
			# down, over the fork's inboard arm, its web across the middle of
			# its inboard face, sunk by the pocket's depth (layout.gear legs
			# main castings flare)
			fl, fk = mc["flare"], mc["fork"]
			foot_ = length - fk["crown"]
			side_ = np.array([0.0, 0.0, float(sgn)]) - post * post[2] * sgn
			side_ /= np.linalg.norm(side_)
			fore_ = np.cross(post, side_)
			fore_ *= math.copysign(1.0, -fore_[0])

			def level(s_):
				v = jet.cut(strut, list(top + post * s_), list(post), down) - (top + post * s_)
				v = v[np.linalg.norm(v, axis=1) < 7.0]
				return v @ fore_, v @ side_
			f_, _ = level((fl["from"] + foot_) / 2)
			yield result("layout.gear", f"{leg} main lower casting fore and aft, half way down", (m["post"] + fl["diameter"]) / 2, float(f_.max() - f_.min()) if len(f_) else 0.0, 0.2)
			f_, s__ = level(fl["from"] + (foot_ - fl["from"]) * 0.3)
			blend = 0.3 * 0.3 * (3 - 2 * 0.3)
			web = (np.abs(f_) < 0.3) & (s__ < 0)
			yield result("layout.gear", f"{leg} main lower casting's inboard face to its middle, in its pocket", m["post"] / 2 + (fl["across"] - m["post"]) / 2 * blend - fl["pocket"][0] * math.sin(math.pi * 0.3) ** 0.6, float(-s__[web].min()) if web.any() else 0.0, 0.15)
			# the fork: each arm's lug round under the pivot; the bush proud of
			# each lug's outer face, and its dark bore, across; the hose out of
			# the fork's crown and under the barrel, its furthest from the pivot
			metal_ = np.unique(strut_points, axis=0) - pivot
			black = jet.model.parts(verify.pose(jet.joints, down), materials=("rubber",)).get(f"gear_{leg}_strut")
			if black is None:
				raise KeyError(f"no bore nor hose on gear_{leg}_strut")
			black = np.unique(FRAME.source(black.reshape(-1, 3)), axis=0) - pivot
			for name_, face_ in (("outer", 1), ("inner", -1)):
				h0_, b0_, t0_, _, f0_ = fk["arms"][name_][0]
				ahead_, under_ = metal_ @ fore_ - f0_, metal_ @ post + h0_   # from the lug's own middle
				reach_ = np.hypot(ahead_, under_)
				on_ = (np.abs(metal_ @ side_ - b0_) < t0_ + 0.02) & (under_ > 1.0)
				yield result("layout.gear", f"{leg} main fork's {name_} lug, its round under the pivot", fk["lug"], float(reach_[on_ & (reach_ < fk["lug"] + 1.0)].max()) if on_.any() else 0.0, 0.1)
				rim = (metal_ @ side_) * face_ - (b0_ * face_ + t0_)
				ring_ = (np.abs(rim - fk["bush"]["proud"]) < 0.03) & (reach_ < 2.6)
				yield result("layout.gear", f"{leg} main fork's {name_} bush across", fk["bush"]["diameter"], 2 * float(reach_[ring_].max()) if ring_.any() else 0.0, 0.1)
				rim = (black @ side_) * face_ - (b0_ * face_ + t0_)
				ahead_, under_ = black @ fore_ - f0_, black @ post + h0_
				hole = (np.abs(rim) < 0.2) & (np.hypot(ahead_, under_) < 1.6)
				yield result("layout.gear", f"{leg} main fork's {name_} bush's bore across", fk["bush"]["bore"], 2 * float(np.hypot(ahead_, under_)[hole].max()) if hole.any() else 0.0, 0.15)
			# the eye off its aft inboard edge: its face's middle and its round
			ey_ = fk["eye"]
			middle_ = side_ * ey_["at"][1] - post * ey_["at"][0] + fore_ * ey_["at"][2]
			face_ = metal_[(np.abs((metal_ - middle_) @ side_) < 0.03) & (np.linalg.norm(metal_ - middle_, axis=1) < ey_["diameter"] / 2 + 0.3)]
			yield result("layout.gear", f"{leg} main fork's eye's face off its place", 0.0, float(np.linalg.norm((face_.max(0) + face_.min(0)) / 2 - middle_)) if len(face_) else 9.0, 0.15)
			yield result("layout.gear", f"{leg} main fork's eye across", ey_["diameter"], 2 * float(np.linalg.norm(face_ - middle_, axis=1).max()) if len(face_) else 0.0, 0.1)
			run_ = np.array(fk["hose"]["points"], float)
			yield result("layout.gear", f"{leg} main fork's hose's reach under the pivot", run_[:, 1].max() + fk["hose"]["diameter"] / 2, float((black @ post).max()), 0.3)
			# both arms, cut across at each of their sections: their faces
			# outboard, inboard, ahead and behind; and the hose's points, on it
			off, told_, seen_ = 0.0, 0, 0
			around_ = jet.points([*strut, f"gear_{leg}_casting"], down).reshape(-1, 3, 3) - pivot
			for name_ in ("outer", "inner"):
				for h_, b_, t_, d_, f_ in fk["arms"][name_][:-1]:
					sliced = jet.cut(strut, list(pivot - post * h_), list(post), down) - pivot
					shown_ = judged(sliced, [side_ * (b_ + s_ * t_) + fore_ * f_ - post * h_ for s_ in (-1, 1)] + [side_ * b_ + fore_ * (f_ + s_ * d_) - post * h_ for s_ in (-1, 1)], around_)
					told_, seen_ = told_ + 4, seen_ + len(shown_)
					off = max(off, astray(sliced, shown_) if shown_ else 0.0)
			if seen_ < 0.5 * told_:
				raise KeyError(f"{told_ - seen_} of the {leg} main fork's {told_} places lie covered")
			yield result("layout.gear", f"{leg} main fork's arms' faces off their sections, the most", 0.0, off, 0.3, "in")
			hose_ = np.array([[-x_, 0, sgn * b_] for x_, _, b_ in fk["hose"]["points"]], float) + np.outer(run_[:, 1], post)
			yield result("layout.gear", f"{leg} main fork's hose off its path, the most past its own thickness", 0.0, max(0.0, astray(black, hose_) - fk["hose"]["diameter"] / 2), 0.15, "in")
			# the arm, standing: from the pivot to its tip, where the axle's stub
			# begins; the shock's eye on the lug on its top
			tip = np.array(m["arm"]["tip"], float) * [1, 1, sgn]
			root = np.array(m["arm"]["root"], float) * [1, 1, sgn]
			arm = (tip - root) / float(np.linalg.norm(tip - root))
			eye = np.array(m["shock"]["ends"][1], float) * [1, 1, sgn]
			metal = jet.points([f"gear_{leg}_oleo"], down)
			yield result("layout.gear", f"{leg} main arm's lug at the shock's eye, its nearest metal", 0.0, max(0.0, float(np.linalg.norm(metal - eye, axis=1).min()) - 1.2), 0.0, "in over 1.2")
			# its sections, on cuts square to it clear of its barrel, its clamp,
			# the shock's lug and the brake line: its top and bottom off the
			# line from the pivot to the tip, and its half width
			a_ = mc["arm"]
			rows_ = np.array(a_["sections"], float)
			white = jet.model.parts(verify.pose(jet.joints, down), materials=("white",)).get(f"gear_{leg}_oleo")
			outboard = np.array([0.0, 0.0, float(sgn)]) - arm * arm[2] * sgn
			outboard /= np.linalg.norm(outboard)
			upward = np.cross(arm, outboard)
			upward *= math.copysign(1.0, upward[1])

			def across(s_):
				v = FRAME.source(verify.cut(white, FRAME.model((root + arm * s_)[None])[0], FRAME.axes @ arm).reshape(-1, 3)) - (root + arm * s_)
				if not len(v):
					raise KeyError(f"no {leg} main arm {s_:.1f} in aft of its root")
				return v @ upward, v @ outboard
			# past its front end the tube, as deep and wide as at its clamp,
			# stands round the neck that runs on to the barrel
			full_ = np.array([np.interp(a_["clamp"]["at"] + 0.6, rows_[:, 0], rows_[:, i]) for i in (1, 2, 3, 4)])
			for s_ in (6.0, a_["front"][0] + a_["front"][1] + 0.8, 19.5):
				up_, out_ = across(s_)
				high, low, off_, half = (float(np.interp(s_, rows_[:, 0], rows_[:, i])) for i in (1, 2, 3, 4))
				if a_["front"][0] < s_ < a_["clamp"]["at"]:
					high, low, half = max(high, full_[0]), min(low, full_[1]), max(half, full_[3])
				yield result("layout.gear", f"{leg} main arm's top, {s_:.0f} in aft of its root", high, float(up_.max()), 0.15)
				yield result("layout.gear", f"{leg} main arm's bottom, {s_:.0f} in aft of its root", low, float(up_.min()), 0.15)
				yield result("layout.gear", f"{leg} main arm's half width, {s_:.0f} in aft of its root", half, float(np.ptp(out_)) / 2, 0.15)
			# the tube's blunt front end: nothing of it ahead of there, outboard
			# of the neck
			met = [float(across(s_)[1].max()) for s_ in (a_["front"][0] - 0.4, a_["front"][0] + 0.4)]
			yield result("layout.gear", f"{leg} main arm's tube's blunt front end, how far out of the neck's outboard side it steps", 0.5, met[1] - met[0], 0.35)
			# under the shock's lug, at its shoulder and where it narrows to the
			# axle's housing, its underside alone
			for s_ in (14.5, 17.6, 22.0):
				yield result("layout.gear", f"{leg} main arm's bottom, {s_:.1f} in aft of its root", float(np.interp(s_, rows_[:, 0], rows_[:, 2])), float(across(s_)[0].min()), 0.15)
			# its barrel on the pin between the fork's lugs: how far its round
			# face stands ahead of the pin, and the gap at each lug
			(ho_, bo_, to_, _, fo_), (hi_, bi_, ti_, _, fi_) = (fk["arms"][k_][0] for k_ in ("outer", "inner"))
			outer_, inner_ = (pivot + side_ * b_ - post * h_ + fore_ * f_ for h_, b_, f_ in ((ho_, bo_, fo_), (hi_, bi_, fi_)))
			pin_ = (inner_ - outer_) / np.linalg.norm(inner_ - outer_)
			v_ = FRAME.source(np.asarray(white, float).reshape(-1, 3)) - outer_
			t_ = v_ @ pin_
			round_ = v_ - np.outer(t_, pin_)
			barrel_ = (np.linalg.norm(round_, axis=1) < a_["barrel"]["diameter"] / 2 + 0.6) & (round_[:, 0] < -1.0)   # ahead of the pin, clear of the arm
			yield result("layout.gear", f"{leg} main arm's barrel across", a_["barrel"]["diameter"], 2 * float(np.linalg.norm(round_[barrel_], axis=1).max()) if barrel_.any() else 0.0, 0.1)
			yield result("layout.gear", f"{leg} main arm's barrel short of the fork's outboard lug", a_["barrel"]["gap"], float(t_[barrel_].min()) - to_ if barrel_.any() else 9.0, 0.1)
			yield result("layout.gear", f"{leg} main arm's barrel short of the fork's inboard lug", a_["barrel"]["gap"], float(np.linalg.norm(inner_ - outer_)) - ti_ - float(t_[barrel_].max()) if barrel_.any() else 9.0, 0.1)
			ss = np.arange(a_["clamp"]["at"] - 1.0, a_["clamp"]["at"] + 1.5, 0.05)
			deep = np.array([-across(s_)[0].min() for s_ in ss])   # its underside, the neck standing over it at its top
			proud = ss[deep > -full_[1] + 0.08]
			yield result("layout.gear", f"{leg} main arm's clamp, aft of its root", a_["clamp"]["at"], float(proud.mean()) if len(proud) else 0.0, 0.1)
			yield result("layout.gear", f"{leg} main arm's clamp's width", a_["clamp"]["width"], float(np.ptp(proud)) if len(proud) else 0.0, 0.12)
			# the lower planing rod riding the arm: its front eye beside the
			# pivot, out past it; its far end over the arm's tip and outboard of
			# it; across its thin front, its bellows and its tube; and the clamp
			ro = mc["rod"]
			i = jet.model.index[f"gear_{leg}_oleo"]
			w0 = jet.model.worlds(verify.pose(jet.joints, down))[i]
			moved = lambda p, a, b: FRAME.source((b @ np.linalg.inv(a) @ np.append(FRAME.model(p[None])[0], 1.0))[:3][None])[0]
			front_ = pivot + np.array([0.0, 0.0, sgn * ro["front"]]) + arm * ro["eye"][0] + upward * ro["eye"][1]
			back_ = tip + upward * ro["back"][0] + outboard * ro["back"][1]
			span_ = float(np.linalg.norm(back_ - front_))
			way = (back_ - front_) / span_
			rod = np.unique(jet.points([f"gear_{leg}_rod"], down), axis=0)
			for label, end_ in (("front eye", front_), ("far end", back_)):
				near_ = rod[np.linalg.norm(rod - end_, axis=1) < 1.05]
				yield result("layout.gear", f"{leg} main planing rod's {label} off its pin", 0.0, float(np.linalg.norm((near_.max(0) + near_.min(0)) / 2 - end_)) if len(near_) else 9.0, 0.3)
			for label, s_, want in (("thin front", (0.6 + ro["bellows"]["from"] - 0.5) / 2, ro["diameters"][0] + 0.1), ("tube", (ro["bellows"]["to"] + ro["clamp"]) / 2, ro["diameters"][1] - 0.1)):
				yield result("layout.gear", f"{leg} main planing rod's {label} across", want, girth([f"gear_{leg}_rod"], front_, way, s_, reach=2.0), 0.12)
			bl = ro["bellows"]
			ss = np.arange(bl["from"] - 0.2, bl["to"] + 0.2, 0.03)
			fold = np.array([girth([f"gear_{leg}_rod"], front_, way, s_, reach=2.0) for s_ in ss])
			yield result("layout.gear", f"{leg} main planing rod's bellows across", bl["diameter"], float(fold.max()), 0.1)
			yield result("layout.gear", f"{leg} main planing rod's bellows' folds", bl["folds"], int(np.sum(np.diff((fold > bl["diameter"] - 0.15).astype(int)) > 0)), 0, "folds")
			# the upper rod, from the idler's foot to the clamp on the lower, in
			# every stance, the arm hanging, standing and fully in: its outer
			# half's end on the foot, its inner half's in the clamp's eye and its two
			# halves one within the other; and, standing, the halves across
			lift = upward - way * float(upward @ way)
			lift /= np.linalg.norm(lift)
			full = jet.document["points"]["gear"][leg]["full"]
			for stance, drives in (("hanging", {"gear": 1}), ("standing", down), ("fully in", {"gear": 1, f"oleo.{leg}": full})):
				far_, near_, mount = (np.unique(jet.points([f"gear_{leg}_{k}"], drives), axis=0) for k in ("tie_rod", "tie", "casting"))
				w1 = jet.model.worlds(verify.pose(jet.joints, drives))[i]
				tie = moved(front_ + way * ro["clamp"] + lift * ro["lug"], w0, w1)
				line = np.linalg.svd(far_ - far_.mean(0), full_matrices=False)[2][0]
				line *= math.copysign(1.0, float((far_.mean(0) - near_.mean(0)) @ line))
				along_ = far_ @ line
				end_ = far_[along_ > along_.max() - 0.02].mean(0) - line * 0.2
				yield result("layout.gear", f"{leg} main upper planing rod's end off the clamp, {stance}", 0.0, float(np.linalg.norm(end_ - tie)), 0.15)
				along_ = near_ @ line
				begin = near_[along_ < along_.min() + 1.6]
				yield result("layout.gear", f"{leg} main upper planing rod's foot off the idler's, {stance}", 0.0, float(np.linalg.norm(mount - (begin.max(0) + begin.min(0)) / 2, axis=1).min()), 1.0)
				yield result("layout.gear", f"{leg} main upper planing rod's halves parted, {stance}", 0.0, max(0.0, float((far_ @ line).min() - (near_ @ line).max()) + 0.5), 0.0, "in")
			far_, near_ = (np.unique(jet.points([f"gear_{leg}_{k}"], down), axis=0) for k in ("tie_rod", "tie"))
			line = np.linalg.svd(far_ - far_.mean(0), full_matrices=False)[2][0]
			off = np.linalg.norm(np.cross(far_ - far_.mean(0), line), axis=1)
			yield result("layout.gear", f"{leg} main upper planing rod's inner half across", ro["upper"][1], 2 * float(off.max()), 0.08)
			t_ = (near_ - far_.mean(0)) @ line
			late = near_[np.abs(t_ - (t_.max() if abs(t_.max()) < abs(t_.min()) else t_.min())) < 2.0]
			yield result("layout.gear", f"{leg} main upper planing rod's outer half across", ro["upper"][0], 2 * float(np.linalg.norm(np.cross(late - far_.mean(0), line), axis=1).max()), 0.12)
			# the shock absorber, standing: its cap, the red label on it, its
			# body and the castellated nut at the can's top, each down its line
			# from its pin, the boss where it meets the skin
			lug = np.array(m["shock"]["ends"][0], float) * [1, 1, sgn]
			span = float(np.linalg.norm(eye - lug))
			axis = (eye - lug) / span
			sc = mc["shock"]
			yield result("layout.gear", f"{leg} main shock's cap across", sc["cap"][0], girth([f"gear_{leg}_shock"], lug, axis, sc["cap"][1] - 0.8), 0.15)
			yield result("layout.gear", f"{leg} main shock's body across, under its cap", m["shock"]["diameters"][0], girth([f"gear_{leg}_shock_piston"], lug, axis, sc["cap"][1] + 3.0), 0.15)
			red = jet.model.parts(verify.pose(jet.joints, down), materials=("red",)).get(f"gear_{leg}_shock")
			if red is None:
				raise KeyError(f"no red label on gear_{leg}_shock")
			red = np.unique(FRAME.source(red.reshape(-1, 3)), axis=0) - lug
			t, lb = red @ axis, sc["label"]
			yield result("layout.gear", f"{leg} main shock's red label's top, down from its pin", lb["down"][0], float(t.min()), 0.1)
			yield result("layout.gear", f"{leg} main shock's red label's bottom, down from its pin", lb["down"][1], float(t.max()), 0.1)
			facing = np.array([0.0, 0.0, float(sgn)]) - axis * axis[2] * sgn
			facing /= np.linalg.norm(facing)
			aft_ = np.array([1.0, 0.0, 0.0]) - axis * axis[0]
			aft_ -= facing * (aft_ @ facing)
			turns = np.degrees(np.arctan2(red @ (aft_ / np.linalg.norm(aft_)), red @ facing))
			yield result("layout.gear", f"{leg} main shock's red label's middle, round from outboard toward aft", lb["turn"], float((turns.max() + turns.min()) / 2), 5.0, "deg")
			yield result("layout.gear", f"{leg} main shock's red label's span round the cap", lb["span"], float(np.ptp(turns)), 3.0, "deg")
			# the body black down to its bare foot, over the can's nut
			dark = jet.model.parts(verify.pose(jet.joints, down), materials=("rubber",)).get(f"gear_{leg}_shock_piston")
			t = (FRAME.source(dark.reshape(-1, 3)) - lug) @ axis if dark is not None else np.zeros(1)
			yield result("layout.gear", f"{leg} main shock's body's bare foot over the can", sc["bare"], span * m["shock"]["collar"] - float(t.max()), 0.15)
			can = jet.points([f"gear_{leg}_shock_can"], down)
			t = (can - lug) @ axis
			d = np.linalg.norm(np.cross(can - lug, axis), axis=1)
			ribbed = t[(d > m["shock"]["diameters"][1] / 2 + 0.05) & (t < span * m["shock"]["collar"] + 2.0)]
			yield result("layout.gear", f"{leg} main shock can's castellated nut, along it", sc["collar"], float(np.ptp(ribbed)) if len(ribbed) else 0.0, 0.1)
			yield result("layout.gear", f"{leg} main shock can's castellated nut, at the can's top", span * m["shock"]["collar"], float(ribbed.min()) + 0.2 if len(ribbed) else 0.0, 0.2)
			# the castings' fittings (layout.gear legs main castings fittings):
			# the can's lower end narrowing to its neck, across half way down
			# the narrowing; the shock's top pin hollow, its ends standing off
			# its clevis's cheeks along the axis the shock turns about (square
			# to the plane through its pin and its eye hanging and standing),
			# each one's face and its dark bore across
			fit = mc["fittings"]
			yield result("layout.gear", f"{leg} main shock can's lower end, half way down its narrowing", (m["shock"]["diameters"][1] - 0.8 + fit["neck"][0]) / 2,
				girth([f"gear_{leg}_shock_can"], lug, axis, span - 1.5 - fit["neck"][1] / 2), 0.15)
			i = jet.model.index[f"gear_{leg}_oleo"]
			w0, w1 = (jet.model.worlds(verify.pose(jet.joints, d_))[i] for d_ in (down, {"gear": 1}))
			hung = FRAME.source((w1 @ np.linalg.inv(w0) @ np.append(FRAME.model(eye[None])[0], 1.0))[:3][None])[0]
			turns = np.cross(hung - lug, eye - lug)
			turns /= np.linalg.norm(turns)
			bore = jet.model.parts(verify.pose(jet.joints, down), materials=("hub",)).get(f"gear_{leg}_strut")
			bore = np.unique(FRAME.source(bore.reshape(-1, 3)), axis=0) - lug if bore is not None else np.zeros((0, 3))
			pins = np.unique(jet.points([f"gear_{leg}_strut"], down), axis=0) - lug
			for label, way_ in (("one", 1), ("other", -1)):
				for what, p_, want in (("", pins, fit["pin"][0]), ("'s bore", bore, fit["pin"][1])):
					t_, r_ = p_ @ turns * way_, np.linalg.norm(np.cross(p_, turns), axis=1)
					end_ = (t_ > 1.95) & (t_ < 2.8) & (r_ < want / 2 + 0.3)
					end_ &= t_ > (t_[end_].max() if end_.any() else 0.0) - 0.03
					yield result("layout.gear", f"{leg} main shock's top pin's {label} end{what} across", want, 2 * float(r_[end_].max()) if end_.any() else 0.0, 0.1)
			# the bell crank's round bolt heads: its two ends along the axis it
			# turns about (layout.motion stowed main axis), each a head's face
			crank_ = jet.points([f"gear_{leg}_crank"], down)
			ax = np.array(F["layout"]["motion"]["stowed"]["value"]["main"]["axis"], float) * [1, 1, -sgn]   # the left's, the right its mirror
			ax = ax / np.linalg.norm(ax)
			t_ = (crank_ - crank_.mean(0)) @ ax
			for label, face in (("one", crank_[t_ > t_.max() - 0.02]), ("other", crank_[t_ < t_.min() + 0.02])):
				flat_ = face - face.mean(0)
				yield result("layout.gear", f"{leg} main bell crank's bolt head across, its {label} end", fit["bolt"], 2 * float(np.linalg.norm(flat_ - np.outer(flat_ @ ax, ax), axis=1).max()), 0.1)
			# the connecting link as dvids8678626 shows it (layout.motion braces
			# connecting): its sleeve, polished rod and rod end, each across at
			# its middle, gear down, up its axis from the crank's pin
			k_ = F["layout"]["motion"]["braces"]["value"]["connecting"]
			lk = m["link"]
			u_ = np.array(lk["direction"], float) * [1, 1, sgn]
			u_ = u_ / np.linalg.norm(u_)
			through = np.array(lk["through"], float) * [1, 1, sgn]
			pin_ = through + u_ * ((k_["crank"] - through[1]) / u_[1])
			upper, lower = lk["collars"][0][1], lk["collars"][1][1]
			for label, w, want in (("sleeve", (k_["pin"] + upper) / 2, k_["sleeve"]), ("polished rod", (upper + lower) / 2, k_["rod"]), ("rod end", (lower + k_["crank"]) / 2, k_["end"])):
				yield result("layout.gear", f"{leg} main connecting link's {label} across, at its middle", want, girth([f"gear_{leg}_link"], pin_, u_, (w - k_["crank"]) / u_[1], reach=2.0), 0.1)
		# the steering's ring gear, on the nose collar's top (layout.gear legs
		# nose castings fittings teeth): its teeth round it half way up, and
		# its height
		k = F["layout"]["gear"]["legs"]["nose"]["castings"]
		t_ = k["fittings"]["teeth"]
		middle_ = np.array([sum(k["collar"]["stations"]) / 2, 0.0, 0.0])
		band = jet.cut(["gear_nose_strut"], [0.0, k["collar"]["waterlines"][1] + t_["height"] / 2, 0.0], [0.0, 1.0, 0.0], down)
		r_ = np.linalg.norm((band - middle_)[:, [0, 2]], axis=1)
		# the teeth's tips, at the ring's own radius; counted by their spacing,
		# the median step between neighbours
		tips = band[(r_ > t_["diameter"] / 2 - 0.1) & (r_ < t_["diameter"] / 2 + 0.05)]
		angles = np.sort(np.degrees(np.arctan2(tips[:, 2] - middle_[2], tips[:, 0] - middle_[0])))
		groups = np.split(angles, np.flatnonzero(np.diff(angles) > 1.0) + 1) if len(angles) else []
		steps = np.diff([g.mean() for g in groups])
		yield result("layout.gear", "nose collar's ring gear's teeth, from their spacing", t_["count"], int(round(360.0 / float(np.median(steps)))) if len(steps) else 0, 0, "teeth")
		gear_ = jet.model.parts(verify.pose(jet.joints, down), materials=("hub",)).get("gear_nose_strut")
		gear_ = FRAME.source(gear_.reshape(-1, 3)) if gear_ is not None else np.zeros((1, 3))
		yield result("layout.gear", "nose collar's ring gear's height", t_["height"], float(np.ptp(gear_[:, 1])), 0.05)
		# the eye rings on either side of the post under the bay (castings
		# eyes), white: each one's middle, its outer and inner diameters round
		# it, and its stock's thickness across the jet
		ey = k["eyes"]
		white_ = jet.model.parts(verify.pose(jet.joints, down), materials=("white",)).get("gear_nose_strut")
		white_ = FRAME.source(white_.reshape(-1, 3)) if white_ is not None else np.zeros((0, 3))
		for side, sgn in (("port", -1), ("starboard", 1)):
			eye_ = white_[(sgn * white_[:, 2] > 2.3) & (np.abs(white_[:, 0] - ey["at"][0]) < 2.2) & (np.abs(white_[:, 1] - ey["at"][1]) < ey["diameters"][0] / 2 + 0.03)]
			if not len(eye_):
				yield result("layout.gear", f"nose post's {side} eye ring's outer diameter", ey["diameters"][0], 0.0, 0.1)
				continue
			middle = (eye_[:, :2].min(0) + eye_[:, :2].max(0)) / 2
			r = np.linalg.norm(eye_[:, :2] - middle, axis=1)
			yield result("layout.gear", f"nose post's {side} eye ring's middle", ey["at"][0], float(middle[0]), 0.1, "FS in")
			yield result("layout.gear", f"nose post's {side} eye ring's middle", ey["at"][1], float(middle[1]), 0.1, "WL in")
			yield result("layout.gear", f"nose post's {side} eye ring's outer diameter", ey["diameters"][0], 2 * float(r.max()), 0.1)
			yield result("layout.gear", f"nose post's {side} eye ring's hole", ey["diameters"][1], 2 * float(r.min()), 0.1)
			yield result("layout.gear", f"nose post's {side} eye ring's stock across the jet", ey["stock"], float(np.ptp(eye_[:, 2])), 0.05)
		# the round bolt heads on the launch bar's pivot, on the pivot plates'
		# outer faces, and on the torque link's disks, over their levers; and
		# the drag brace's clevis pin's hollow ends, its face and its bore
		# (castings fittings)
		nose_ = F["layout"]["gear"]["legs"]["nose"]
		fit = k["fittings"]
		strut_ = jet.points(["gear_nose_strut"], down)
		for label, (f_, w_), face_ in (("launch bar's pivot", nose_["bar"]["pivot"], k["plates"]["buttline"] + k["plates"]["thickness"] / 2 + 0.15), ("torque link's disk", k["disk"]["at"], k["disk"]["buttline"] + k["disk"]["thickness"] + 0.16 + 0.15)):   # each its head's face, 0.15 off what it stands on
			near = strut_[(np.abs(np.abs(strut_[:, 2]) - face_) < 0.02) & (np.hypot(strut_[:, 0] - f_, strut_[:, 1] - w_) < 1.2)]
			yield result("layout.gear", f"nose {label}'s bolt heads across", fit["bolt"], 2 * float(np.hypot(near[:, 0] - f_, near[:, 1] - w_).max()) if len(near) else 0.0, 0.1)
		# the axle's fork cast with its edges rounded (fittings round): its
		# bottom at its faces lifted off its bottom on the centreline by the
		# round, at a station clear of the piston
		f_ = (k["fork"]["outline"][2][0] + k["fork"]["outline"][1][0]) / 2
		q = jet.cut(["gear_nose_oleo"], [f_, 0.0, 0.0], [1.0, 0.0, 0.0], down)
		q = q[q[:, 1] < min(w for _, w in k["fork"]["outline"]) + 2.0] if len(q) else q
		middle_ = q[np.abs(q[:, 2]) < 0.5]
		faces_ = q[np.abs(q[:, 2]) > k["fork"]["width"] / 2 - 0.03]
		yield result("layout.gear", f"nose axle's fork's edges rounded, its bottom at its faces over its middle's at FS {f_:.1f}", k["fork"]["round"],
			float(faces_[:, 1].min() - middle_[:, 1].min()) if len(middle_) and len(faces_) else 0.0, 0.05)
		rod_ = jet.points(["gear_nose_brace_rod"], down)
		f_, w_ = nose_["brace"][:2]
		ends_ = rod_[np.abs(rod_[:, 2]) > np.abs(rod_[:, 2]).max() - 0.02]
		yield result("layout.gear", "nose drag brace's clevis pin's ends across", fit["pin"][0], 2 * float(np.hypot(ends_[:, 0] - f_, ends_[:, 1] - w_).max()), 0.1)
		bore = jet.model.parts(verify.pose(jet.joints, down), materials=("rubber",)).get("gear_nose_brace_rod")
		bore = FRAME.source(bore.reshape(-1, 3)) if bore is not None else np.zeros((1, 3))
		yield result("layout.gear", "nose drag brace's clevis pin's bore across", fit["pin"][1], 2 * float(np.hypot(bore[:, 0] - f_, bore[:, 1] - w_).max()), 0.1)
		# the clevis's yoke round where it leaves the polished rod (dvids9820806):
		# its last section up the rod as wide across the jet as it is deep
		chrome_ = jet.model.parts(verify.pose(jet.joints, down), materials=("chrome",)).get("gear_nose_brace_rod")
		chrome_ = FRAME.source(chrome_.reshape(-1, 3)) if chrome_ is not None else np.zeros((0, 3))
		rodwhite = jet.model.parts(verify.pose(jet.joints, down), materials=("white",)).get("gear_nose_brace_rod")
		rodwhite = FRAME.source(rodwhite.reshape(-1, 3)) if rodwhite is not None else np.zeros((0, 3))
		if len(chrome_) and len(rodwhite):
			pinned = np.array([f_, w_, 0.0])
			axis_ = np.linalg.svd(chrome_ - chrome_.mean(0), full_matrices=False)[2][0]
			axis_ = axis_ if (chrome_.mean(0) - pinned) @ axis_ > 0 else -axis_
			t = (rodwhite - pinned) @ axis_
			last = rodwhite[t > t.max() - 0.02] - pinned
			deep = np.cross(axis_, [0.0, 0.0, 1.0])
			deep /= np.linalg.norm(deep)
			ratio = float(np.ptp(last[:, 2]) / np.ptp(last @ deep)) if np.ptp(last @ deep) > 0 else 0.0
		else:
			ratio = 0.0
		yield result("layout.gear", "nose drag brace's yoke where it leaves the polished rod, across the jet against its depth", 1.0, ratio, 0.05, "share")
		# the wheels: each tyre's grooves round its tread, and its outer face's
		# holes, bolts and cap; the main wheels' brakes on their inner faces
		parts = jet.model.parts(verify.pose(jet.joints, down))
		finishes = jet.model.parts(verify.pose(jet.joints, down), materials=("rubber",))
		metals = jet.model.parts(verify.pose(jet.joints, down), materials=("hub", "white"))
		wheels = [("gear_left_wheel", "main", -1, "hub"), ("gear_right_wheel", "main", 1, "hub"), ("gear_nose_wheel", "nose", -1, "white"), ("gear_nose_wheel", "nose", 1, "white")]
		for name, tyre, sgn, metal in wheels:
			t_ = gear["tyres"][tyre]
			label = f"{name}{'' if tyre == 'main' else (' port' if sgn < 0 else ' starboard')}"
			everything = FRAME.source(parts[name].reshape(-1, 3))
			rubber = FRAME.source(finishes[name].reshape(-1, 3))
			if tyre == "nose":
				everything, rubber = everything[everything[:, 2] * sgn > 0], rubber[rubber[:, 2] * sgn > 0]
			axis = np.array([0.0, 0.0, float(sgn)])   # outboard
			tread = rubber[np.hypot(*(rubber[:, :2] - (rubber[:, :2].max(0) + rubber[:, :2].min(0)) / 2).T) > 0.5 * t_["diameter"] / 2]
			centre = (tread.max(0) + tread.min(0)) / 2
			r = np.hypot(rubber[:, 0] - centre[0], rubber[:, 1] - centre[1])
			z = (rubber - centre) @ axis
			outer = r.max()
			flat = np.abs(z) < t_["width"] / 4 + 0.05   # the tread's flat, between its shoulders
			bottoms = z[flat & (r > outer - 0.4) & (r < outer - gear["tyres"]["groove"]["depth"] * 0.5)]
			grooves = 0
			if len(bottoms):
				zs = np.sort(np.round(bottoms, 2))
				grooves = 1 + int(np.sum(np.diff(zs) > 0.25))
			yield result("layout.gear", f"{label}'s tread grooves", t_["grooves"], grooves, 0, "grooves")
			yield result("layout.gear", f"{label}'s tread grooves' depth", gear["tyres"]["groove"]["depth"], float(outer - r[flat & (r > outer - 0.4)].min()), 0.03)
			f_ = t_["face"]
			face = t_["width"] / 2 * 0.7
			holes = rubber[(r < t_["diameter"] / 2 * t_["hub"] - f_["flange"]) & (r > f_["holes"]["radius"] - f_["holes"]["size"][0] / 2 - 0.1) & (z > face - f_["recess"] - f_["holes"]["depth"] - 0.1)]   # its web may lie past the wheel's middle
			yield result("layout.gear", f"{label}'s lightening holes", f_["holes"]["count"], around(holes, centre, axis) if len(holes) else 0, 0, "holes")
			e = everything
			re = np.hypot(e[:, 0] - centre[0], e[:, 1] - centre[1])
			ze = (e - centre) @ axis
			disc = face - f_["recess"]
			bolts = e[(np.abs(re - f_["bolts"]["radius"]) < f_["bolts"]["diameter"] / 2 + 0.05) & (ze > disc + 0.3) & (ze < disc + 0.5)]
			yield result("layout.gear", f"{label}'s bolts round its hub", f_["bolts"]["count"], around(bolts, centre, axis) if len(bolts) else 0, 0, "bolts")
			# the hub's boss, cap and nut, each a step up off the web
			for k_, (across_, high_, _) in enumerate(f_["cap"]):
				step_ = re[(np.abs(ze - disc - high_) < 0.015) & (re < across_ / 2 + 0.06)]   # not a lower step's inner edge standing as high
				yield result("layout.gear", f"{label}'s hub's step {k_ + 1}, {high_:.2f} in off its web, across", across_, 2 * float(step_.max()) if len(step_) else 0.0, 0.1)
			if "inner" in f_:
				# the wheel's inner side, open to the other: its web sunk from the
				# rim, and its hub
				sunk = (ze + face)[(re < f_["inner"]["wall"] + 0.05) & (re > f_["inner"]["hub"] - 0.05) & (ze < 0) & (ze > -face - 0.05)]
				yield result("layout.gear", f"{label}'s inner web in from its rim", f_["inner"]["recess"], float(sunk.min()) if len(sunk) else 0.0, 0.05)
			# the tyre's section on this side, from the tread's edge round the
			# shoulder and down the sidewall to the bead: where it is widest,
			# and no corner on the way (the section had a 65 deg one at the
			# shoulder, a chamfer the photos' round tyres do not show)
			bead, edge = t_["diameter"] / 2 * t_["hub"], t_["width"] / 4
			# the section's points: every ring's vertices fall on one (r, z),
			# but a fifth of an inch apart at most from rounding, so merge
			# what lies closer than that, in order out from the tread
			wall = np.stack([r, z], 1)[(r > bead - 0.05) & (z > edge - 0.01)]
			wall = wall[np.argsort(-wall[:, 0])]
			merged = []
			for q in wall:
				if merged and np.hypot(*(q - merged[-1][-1])) < 0.02:
					merged[-1].append(q)
				else:
					merged.append([q])
			wall = np.array([np.mean(g, axis=0) for g in merged]) if merged else np.zeros((0, 2))
			widest = wall[np.argmax(wall[:, 1]), 0] if len(wall) else 0.0
			yield result("layout.gear", f"{label}'s sidewall widest, of the way from the bead to the tread", gear["tyres"]["bulge"], (widest - bead) / (outer - bead), 0.03, "share")
			legs_ = np.diff(wall, axis=0)
			heading = np.degrees(np.arctan2(legs_[:, 1], legs_[:, 0])) if len(legs_) else np.zeros(1)
			bends = np.abs((np.diff(heading) + 180) % 360 - 180) if len(heading) > 1 else np.zeros(1)
			yield result("shape.gear", f"{label}'s section from the tread round the shoulder to the bead: its sharpest bend", 0.0, float(bends.max()), 25.0, "deg")
			h_ = f_["holes"]
			if h_["count"]:
				# the lightening holes open through the web into the wheel's
				# dark inside, not dark patches on its face
				inside = rubber[np.abs(r - h_["radius"]) < max(h_["size"]) / 2 + 0.1]
				zi = (inside - centre) @ axis
				inner = dished(f_, h_["radius"] - h_["size"][1] / 2)   # the web's rise where each hole's lowest edge lies
				yield result("layout.gear", f"{label}'s lightening holes' reach into the wheel below its web", h_["depth"], float(disc + inner - zi.min()) if len(zi) else 0.0, 0.1)
				# the web's thickness, round each hole's wall in the hub's finish
				m_ = FRAME.source(metals[name].reshape(-1, 3))
				if tyre == "nose":
					m_ = m_[m_[:, 2] * sgn > 0]
				rm, zm = np.hypot(m_[:, 0] - centre[0], m_[:, 1] - centre[1]), (m_ - centre) @ axis
				wall_ = zm[(np.abs(rm - h_["radius"]) < h_["size"][1] / 2 + 0.05) & (zm < disc + inner - 0.02) & (zm > disc - h_["depth"] - 0.1)]
				yield result("layout.gear", f"{label}'s web round its lightening holes", f_["web"], float(disc + inner - wall_.min()) if len(wall_) else 0.0, 0.05)
			if "slip" in f_:
				# the slip mark on the rim's wall over its arc: where it
				# starts and ends, up from straight ahead as the jet stands,
				# within a facet's half, and how far in and out it reaches
				mark = FRAME.source(jet.model.parts(verify.pose(jet.joints, down), materials=("slip",)).get(name, np.zeros((0, 3, 3))).reshape(-1, 3))
				turns = np.degrees(np.arctan2(mark[:, 1] - centre[1], centre[0] - mark[:, 0]))
				for end, want, got in (("lower", f_["slip"]["arc"][0], turns.min() if len(mark) else 360.0), ("upper", f_["slip"]["arc"][1], turns.max() if len(mark) else 360.0)):
					yield result("layout.gear", f"{label}'s slip mark's {end} end round its rim", want, float(got), 4.5, "deg")
				rm = np.hypot(mark[:, 0] - centre[0], mark[:, 1] - centre[1])
				for end, want, got in (("inner", f_["slip"]["radii"][0], rm.min() if len(mark) else 0.0), ("outer", f_["slip"]["radii"][1], rm.max() if len(mark) else 0.0)):
					yield result("layout.gear", f"{label}'s slip mark's {end} edge from the axle", want, float(got), 0.05)
			pl = f_.get("plate")
			if pl:
				# the hub cap's three-lobed plate on the web, outside the boss
				m_ = FRAME.source(metals[name].reshape(-1, 3))
				rm, zm = np.hypot(m_[:, 0] - centre[0], m_[:, 1] - centre[1]), (m_ - centre) @ axis
				on = (zm > disc + 0.02) & (zm < disc + pl["thickness"] + 0.02) & (rm > f_["cap"][0][0] / 2 + 0.05) & (rm < pl["radius"] + 0.5)
				yield result("layout.gear", f"{label}'s cap plate's lobes from the axle", pl["radius"], float(rm[on].max()) if on.any() else 0.0, 0.05)
				tips = m_[on & (rm > pl["radius"] - 0.3)]
				yield result("layout.gear", f"{label}'s cap plate's lobes", 3, around(tips, centre, axis, gap=40.0) if len(tips) else 0, 0, "lobes")
				top = zm[(rm > pl["radius"] - 0.1) & (rm < pl["radius"] + 0.05) & (zm > disc - 0.02) & (zm < disc + 0.5)]   # past its bolts' heads
				yield result("layout.gear", f"{label}'s cap plate's thickness", pl["thickness"], float(top.max() - disc) if len(top) else 0.0, 0.03)
			b_ = t_.get("brake")
			if b_:
				within = re < b_["diameter"] / 2 + 1.0
				housing = re[within & (ze > -face - b_["depth"] - 0.05) & (ze < -face - b_["depth"] + 0.3)]
				yield result("layout.gear", f"{label}'s brake housing across", b_["diameter"], 2 * float(housing.max()) if len(housing) else 0.0, 0.1)
				pistons = e[within & (ze < -face - b_["depth"] - 0.1)]
				yield result("layout.gear", f"{label}'s brake pistons", b_["pistons"]["count"], around(pistons, centre, -axis, gap=8.5) if len(pistons) else 0, 0, "pistons")

	yield from guard("layout.gear", "castings and wheels", castings)

	# The whole shape's own rules, which no fact states (shape.*): stowed parts
	# and the cockpit lie inside the airframe at rest, flush panels lie on the
	# skin with none of it poking through, each left part is its
	# right twin's mirror image, and every other part but the one-sided is
	# symmetric about the centreline
	def shapes():
		# no triangle is built that no view can see, inside or against another
		# part: drawn and painted for nothing
		found = hidden(jet.path, jet.file)
		worst = max(found, key=lambda name: found[name][0], default=None)
		yield result("shape.hidden", f"triangles no view can see{f', most on {worst}' if worst else ''}", 0, sum(n for n, _ in found.values()), 0, "triangles")
		yield from walls(jet)
		# every store part hangs from what carries it, touching it: no daylight
		# between a side rail and its LAU-115, a tank and its pylon (the user
		# saw both)
		shown = {"stores": 1}
		parts = jet.parts(shown)
		for name in sorted(n for n in parts if STATION.match(n)):
			gap = apart(jet.points([name], shown).reshape(-1, 3, 3), jet.points([carrier(name)], shown).reshape(-1, 3, 3))
			yield result("shape.attached", f"{name} off {carrier(name)}, at its nearest", 0.0, gap, 0.1)
		# and every round on its seat touches the part it hangs from: its
		# hooks on its rail
		for station, hardpoint in sorted(jet.document["points"]["hardpoints"].items(), key=lambda kv: int(kv[0])):
			for name, seat in sorted(hardpoint.get("rounds", {}).items()):
				round_ = FRAME.source(hung(seat).reshape(-1, 3)).reshape(-1, 3, 3)
				yield result("shape.attached", f"{seat['kind']} off {name}, at its nearest", 0.0, apart(round_, jet.points([name], shown).reshape(-1, 3, 3)), 0.1)
		# (the gap behind the long nose door, which nothing closes, as closed)
		hull = np.concatenate([jet.points(HULL), FRAME.source(lid(jet).reshape(-1, 3))]).reshape(-1, 3, 3)
		tops = {side: roofs(jet.points([f"well_main_{side}"])) for side in ("left", "right")}
		for name in STOWED:
			corners = np.unique(jet.points([name]), axis=0)
			corners = corners[escaped(corners, hull)]
			yield result("shape.stowed", f"{name}'s corners outside the airframe at rest", 0, int((~ducted(name, corners, hull, tops)).sum()), 0, "corners")
		skin = jet.points(["fuselage"]).reshape(-1, 3, 3)
		# each fin, with its rudder's lower end, stands on the skin all along
		# its root: no daylight under it (the user saw the background through
		# a 5.2 in gap there)
		# Judged either side of the fin's chord plane, through its root's leading
		# edge at its cited cant and toe: fitted to the fin's own points, the
		# plane leaned with the faces the culling takes from under its fairing,
		# and the thin trailing edge's foot fell all to one side
		place, chord = F["layout"]["fin"]["root"], value(F["fin"]["root"]) - F["layout"]["fin"]["trim"]["value"]
		cant, toe = math.radians(value(F["fin"]["cant"])), math.radians(value(F["fin"]["toe"]))
		for side in ("left", "right"):
			sign = 1.0 if side == "right" else -1.0
			part = jet.points([f"fin_{side}", f"rudder_{side}", f"fin_root_{side}"]).reshape(-1, 3, 3)
			normal = np.cross([0.0, math.cos(cant), sign * math.sin(cant)], [math.cos(toe), 0.0, -sign * math.sin(toe)])
			gap = seated(part, skin, np.arange(place["station"] + 1.0, place["station"] + chord - 1.0, 2.0), (np.array([place["station"], place["waterline"], sign * place["buttline"]]), normal))
			yield result("shape.seated", f"fin_{side}'s root standing off the skin beneath it, its furthest", 0.0, float(np.maximum(gap, 0.0)), 0.05)
		# each fin's root fairing runs on to its rudder's lower leading corner and
		# ends there on the fin: no face of it turned aft stands proud of what
		# lies behind it by more than its seam (ended square at the band's end,
		# it stood a wedge 5.3 in across off the fin)
		for side in ("left", "right"):
			fair = jet.points([f"fin_fairing_{side}"]).reshape(-1, 3, 3)
			rudder = jet.points([f"rudder_{side}"])
			low = rudder[rudder[:, 1] < rudder[:, 1].min() + 0.6]
			corner = low[low[:, 0] < low[:, 0].min() + 0.6].mean(0)
			yield result("shape.fairing", f"fin_fairing_{side}'s nearest to its rudder's lower leading corner", 0.0, float(np.linalg.norm(fair.reshape(-1, 3) - corner, axis=1).min()), 1.5)
			behind = jet.points([f"fin_{side}", f"rudder_{side}", f"fin_root_{side}", f"fin_fairing_{side}", "fuselage"]).reshape(-1, 3, 3)
			yield result("shape.fairing", f"fin_fairing_{side}'s faces turned aft standing proud of what lies behind them, the furthest", 0.0, proud(fair, behind), 0.5)
		for name, below in FLUSH:
			gap = rim(jet, name)
			yield result("shape.flush", f"{name}'s closed face off the skin round its opening, its furthest", 0.0, gap, 0.1 if name.startswith("probe_") else 0.02)
			if name in EDGED:
				# a door's edges, as deep as the photos see them (layout.gear
				# doors): the door that deep, its edges in the outer face's down
				# past the hole's rim to a tenth of an inch, red or dark below that
				# to its white inner face
				deep, under = EDGED[name], depths(jet, name, edged(name))
				yield result("shape.flush", f"{name}'s {SHADE[edged(name)]} edge faces under its outer face, their shallowest", EDGE_BAND, float(under.min()), 0.01, "in")
				yield result("shape.flush", f"{name}'s {SHADE[edged(name)]} edge faces under its outer face, their deepest", deep, float(under.max()), 0.02, "in")
				# (drawn in across a bend of the skin, a corner of the inner
				# face lies up to 0.013 in further under the next facet)
				# (the inner face set back along each corner's mean normal: at the
				# bend to its corner panel the door is the cosine of half the
				# bend thinner, 0.69 in at its 10 deg, and drawn in across it from
				# the outline a little more, 0.65 in at its outboard point)
				yield result("shape.flush", f"{name}'s white faces under its outer face, their shallowest", EDGE_BAND if name in LIPPED else deep, float(depths(jet, name, "white").min()), max(0.01, 0.08 * deep), "in")
				if name in LIPPED:
					yield result("shape.flush", f"{name}'s white faces under its outer face, their deepest", deep, float(depths(jet, name, "white").max()), 0.01, "in")
				yield result("shape.flush", f"{name}'s painted faces under its outer face, their deepest", EDGE_BAND, float(depths(jet, name, "paint").max()), 0.01, "in")
			elif name == TRAY:
				# its rim red from half its inner depth under the skin, as the
				# other doors' white is; its walls as high as the photos see them
				wall = F["layout"]["gear"]["legs"]["nose"]["actuator"]["door"]["wall"][1]
				yield result("shape.flush", f"{name}'s red faces under its outer face, their shallowest", UNDER / 2, float(depths(jet, name, "edge").min()), 0.01, "in")
				yield result("shape.flush", f"{name}'s painted faces under its outer face, their deepest", UNDER / 2, float(depths(jet, name, "paint").max()), 0.01, "in")
				yield result("shape.flush", f"{name}'s white walls' tops over its outer face, their highest", wall + UNDER, float(depths(jet, name, "white").max()), 0.1, "in")
				yield result("shape.flush", f"{name}'s bare floor's underside over its outer face, its lowest", UNDER / 2, float(depths(jet, name, "hub").min()), 0.01, "in")
			elif name.startswith("gear_"):
				# its inside finish beginning half its inner depth under the
				# skin it was cut from: the edge's band in the outer face's
				# down past the hole's rim (white begun on the rim itself
				# showed along the closed doors' edges)
				yield result("shape.flush", f"{name}'s white faces under its outer face, their shallowest", PROUD.get(name, 0.0) + UNDER / 2, float(depths(jet, name, "white").min()), 0.01, "in")
				yield result("shape.flush", f"{name}'s painted faces under its outer face, their deepest", PROUD.get(name, 0.0) + UNDER / 2, float(depths(jet, name, "paint").max()), 0.01, "in")
		# each store part's centre in the points file, where the server weighs
		# it, is the middle of the part as drawn, its faces counted by area. A
		# launcher and its rail are weighed whole, but drawn without the faces
		# against their neighbours that no view sees (build.py cull()), which
		# moves the drawn middle by up to 1.44 in
		for station, hardpoint in sorted(jet.document["points"]["hardpoints"].items(), key=lambda kv: int(kv[0])):
			for name in (n for n in hardpoint["parts"] if n in jet.document["points"]["stores"]):
				faces = jet.points([name], {"stores": 1}).reshape(-1, 3, 3)
				areas = np.linalg.norm(np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]), axis=1)
				drawn = (faces.mean(1) * areas[:, None]).sum(0) / areas.sum()
				given = FRAME.source(hardpoint.get("centres", {}).get(name, [math.inf] * 3))
				yield result("shape.mount", f"{name}'s centre in the points file off its drawn middle", 0.0, float(np.linalg.norm(given - drawn)), 1.5 if name.startswith(("launcher", "rail")) else 0.1)
		for spot in F["layout"]["hardpoints"]["stations"]:
			if spot["kind"] != "fuselage":
				continue
			mount = FRAME.source(jet.document["points"]["hardpoints"][str(spot["number"])]["mount"])
			# the section's segments that cross the station's buttline, where they
			# cross it: the skin's, and the cheek fairings' standing on it (the
			# skin under them is gone, the hidden faces' cull)
			a, b = jet.cut(["fuselage", "inlet_left", "inlet_right", "fairing_cheek_left", "fairing_cheek_right"], [spot["station"], 100, 0], [1, 0, 0]).reshape(-1, 2, 3).transpose(1, 0, 2)
			bl = spot["buttline"]
			across = (a[:, 2] - bl) * (b[:, 2] - bl) <= 0
			f = (bl - a[across, 2]) / np.where(b[across, 2] != a[across, 2], b[across, 2] - a[across, 2], 1)
			skin = a[across, 1] + f * (b[across, 1] - a[across, 1])
			if not len(skin):
				raise KeyError(f"no skin below station {spot['number']}")
			yield result("shape.mount", f"station {spot['number']}'s mount off the skin below it", 0.0, float(mount[1] - skin.min()), 0.1)
		# The skin turns sharply only at its real edges: a crease anywhere else is
		# the build joining its sources with straight runs or reading a traced
		# line pixel by pixel. Left out: the nose ahead of FS 95, the windscreen
		# and canopy (on the lines that meet them: from above, and from the side
		# down to 9 in under the sill, where the section is drawn in to it), the
		# inlets from their lips to 12 in behind where their skins hand over to
		# the fuselage (a blend between two shapes, held by shape.joint and
		# layout.nacelle instead), the gear doors' aft step (held by
		# layout.nacelle) and the nozzles
		skin = jet.points(["fuselage", "canopy", "windscreen", "inlet_left", "inlet_right"]).reshape(-1, 3, 3)
		stations = np.arange(95.0, 661.0, 1.0)
		cp = F["layout"]["canopy"]
		lip = min(p[0] for p in F["layout"]["inlet"]["lip"].values())
		# where the inlet's outer skin hands over: its last ring, the inlet's
		# open edge furthest aft (its duct runs on past it inside, closed by
		# the engine face)
		edge = FRAME.source(boundary(jet.tris(["inlet_right"])))
		join = float(edge[:, 0].max())

		def clear(*windows):
			keep = np.ones(len(stations), bool)
			for a, b in windows:
				keep &= ~((stations >= a) & (stations <= b))
			return keep

		# the canopy's hood runs out onto the spine's crown over a few inches
		# behind its aft end, as the profiles show it (layout.canopy tail): a
		# fillet by design, judged on its own below; so is the step up at the
		# aft end of the main gear doors' blister under each nacelle
		# (layout.nacelle door), seen from below and below the sill
		glass, inlet = (cp["windscreen"]["station"] - 14, cp["tail"]["end"] + 2), (lip - 8, join + 12)
		door = F["layout"]["nacelle"]["door"]
		blister = (door[-2][0] - 4, door[-1][0] + 8)
		side = np.arange(88.0, 148.0, 2.0)
		sill = min(p[1] for p in cp["sill"]) - 9
		# Each view's tolerance lies between the fixed build's worst (2.5, 2.9
		# and 2.8 deg: the tunnel's bump at FS 475 and the radome's junction at
		# FS 129 are smooth turns of the shape) and the loft's rings spread out
		# as they were: 20 in apart behind the canopy (3.2 above), 7-8 in over
		# the nose (3.2 outboard)
		for view, across, step, free, tolerance in (("above", np.arange(0.0, 16.0, 1.5), 1.5, clear(glass), 2.8), ("below", np.arange(0.0, 37.0, 1.5), 1.5, clear(inlet, blister), 3.5),
				("outboard", side, 2.0, np.array([clear(glass, inlet) if wl >= sill else clear(inlet, blister) for wl in side]), 3.0)):
			found = bends(lines(skin, view, stations, across), step, free)
			if not found:
				raise KeyError(f"no skin measured seen from {view}")
			yield result("shape.bend", f"skin's sharpest crease seen from {view}, away from its edges", 0.0, max(abs(f[3]) for f in found), tolerance, "deg")
		# the skin's waves on the same lines, from above out to the spine's
		# shoulder: a dip between humps or a hump between dips within 80 in,
		# which no crease check sees (the user saw a 0.4-0.8 in dip then hump
		# behind the canopy three times, where the forebody's sections were
		# blended into the rear fuselage and fitted to the side seam point by
		# point; the smooth loft behind the canopy carries none)
		for view, across, free in (("above", np.arange(0.0, 22.0, 1.5), clear(glass)), ("below", np.arange(0.0, 37.0, 1.5), clear(inlet, blister)),
				("outboard", side, np.array([clear(glass, inlet) if wl >= sill else clear(inlet, blister) for wl in side]))):
			H = lines(skin, view, stations, across)
			if not np.isfinite(H).any():
				raise KeyError(f"no skin measured seen from {view}")
			found = waves(H, stations, free, step=float(across[1] - across[0]))
			worst = max(found, key=lambda f: f[3], default=None)
			where = f" (at FS {worst[1]:g}, {'BL' if view != 'outboard' else 'WL'} {across[worst[0]]:g})" if worst else ""
			yield result("shape.wave", f"skin's largest dip then hump seen from {view}{where}", 0.0, worst[3] if worst else 0.0, 0.15)
		# the LEX's upper surface and its fairing, which eases it down behind the
		# junction onto the nacelle's shoulder: beside the body's wall (where the
		# root meets it) to inside the wing's root, and short of its square aft end
		top = jet.points(["lex_right", "fuselage", "inlet_right", "wing_inner_right"]).reshape(-1, 3, 3)
		end = float(jet.points(["lex_right"])[:, 0].max())
		# (the fixed build's worst 2.96-3.3 deg, near FS 432 inside the aft edge's inner
		# end; 11.5 when it dived to the nacelle's top at JOIN and rose again,
		# 6.9 settling twice, 7-8.6 where its interior turned onto the wing's
		# nose at the junction at once, 4.8 where its edge stepped 0.25 in
		# inboard there). No step on it is an edge: one that stood level and
		# dropped onto the skin at JOIN read as two surfaces meeting;
		# out to 5 in short of its outer edge behind the junction (BL 54.25),
		# each line held that far from the edge where it sweeps in along its
		# triangulated aft edge (layout.lex aft), where the top lands on the
		# wing: a column stood 2 in proud of its neighbours (FS 424, BL 48)
		# while the row looked no further out than BL 35
		across_ = np.arange(26.5, 50.0, 1.5)
		swept = sorted((p[2], p[0]) for p in F["layout"]["lex"]["aft"]["points"])
		base = clear(glass, (end - 6, stations[-1]))
		free = np.array([base & (stations < np.interp(b + 5.0, [s[0] for s in swept], [s[1] for s in swept])) if b + 5.0 >= swept[0][0] else base for b in across_])
		# (but under the fence's feet, where the hidden faces are gone)
		feet = np.isfinite(lines(jet.points(["lex_fence_right"]).reshape(-1, 3, 3), "above", stations, across_))
		for _ in range(2):   # and as far beside them as a crease is read over
			feet = feet | np.pad(feet, ((0, 0), (1, 0)))[:, :-1] | np.pad(feet, ((0, 0), (0, 1)))[:, 1:]
		found = bends(lines(top, "above", stations, across_), 1.5, free & ~feet, jump=None)
		yield result("shape.bend", "LEX's and its fairing's sharpest crease seen from above", 0.0, max((abs(f[3]) for f in found), default=np.inf), 4.0, "deg")
		# the belly from the nose to the inlets, where a traced line's pixel
		# steps would lie as ledges, spread over inches rather than creased
		found = bends(lines(skin, "below", stations, np.arange(0.0, 12.0, 1.5)), 1.5, clear(inlet) & (stations < lip - 8))
		yield result("shape.bend", "belly's sharpest bend between the nose and the inlets", 0.0, max((abs(f[2]) for f in found), default=np.inf), 2.8, "deg")
		# the deck between the fins falls aft with no hump: along its lines outboard
		# of the ridge, the most it rises going aft over FS 520-660 (the user saw a
		# 2.1 in hump at FS 592 behind a dip, the body fitted through the
		# speedbrake's edges; 0.2 in on the old deck)
		run = np.arange(520.0, 661.0, 2.0)
		H = lines(jet.points(["fuselage"]).reshape(-1, 3, 3), "above", run, np.arange(13.0, 24.1, 1.0))
		rise = max((float(np.nanmax(h[i:]) - h[i]) for h in H for i in range(len(h)) if np.isfinite(h[i])), default=np.inf)
		yield result("shape.deck", "deck between the fins: the most it rises going aft, BL 13-24", 0.0, rise, 1.2)
		sb = F["layout"]["speedbrake"]
		# the speedbrake's place: its front, back and side edges
		brake = jet.points(["speedbrake"])
		yield result("layout.speedbrake", "speedbrake's forward edge", sb["front"], brake[:, 0].min(), 0.5, "FS in")
		yield result("layout.speedbrake", "speedbrake's aft edge", sb["back"], brake[:, 0].max(), 0.5, "FS in")
		yield result("layout.speedbrake", "speedbrake's half-width", sb["half"], np.abs(brake[:, 2]).max(), 0.3, "BL in")
		# the canopy's aft end, which the crease checks leave out as an edge: its
		# fairing lifts the canopy's section onto the spine's within inches, but
		# turns no sharper than a fillet would (the fitted 11 deg an inch; 67
		# where the spine stood up to 2 in proud of the canopy within an inch)
		aft = cp["aft"]["station"]
		near = np.arange(aft - 8, aft + 17, 1.0)
		H = lines(jet.points(["fuselage", "canopy"]).reshape(-1, 3, 3), "above", near, np.arange(2.0, 16.01, 2.0))
		turns = np.degrees(np.arctan(H[:, 2:] - H[:, 1:-1]) - np.arctan(H[:, 1:-1] - H[:, :-2]))
		yield result("shape.bend", "skin's sharpest turn across the canopy's aft end seen from above, an inch either side", 0.0,
			float(np.nanmax(np.abs(turns))) if np.isfinite(turns).any() else np.inf, 20.0, "deg")
		# the skin under the canopy's aft end, seen through its last glass, in
		# triangles of even proportions: the most of its triangles' longest
		# sides over their height (split with the glazing, an eighth of a column
		# across, they were slivers 4.5 in long and 0.1-0.2 across, each shaded
		# at its own angle: a streaky patch). And with the canopy open nothing of
		# the fuselage's skin stands over the cockpit: no face of it above the
		# sill between the sills, from the windscreen's arch to the canopy's aft
		# end's reach (it hung there as an arch at the bow, where c15678052, the
		# canopy open, shows sky)
		body = jet.points(["fuselage"]).reshape(-1, 3, 3)
		middle, sill = body.mean(1), np.array(cp["sill"], float)
		above = middle[:, 1] - np.interp(middle[:, 0], sill[:, 0], sill[:, 1])
		inboard = np.interp(middle[:, 0], sill[:, 0], sill[:, 2]) - np.abs(middle[:, 2])
		rear = body[(above > 1.0) & (middle[:, 0] > 316) & (middle[:, 0] < aft)]
		if not len(rear):
			raise KeyError("no skin under the canopy's aft end")
		longest = np.linalg.norm(rear - np.roll(rear, 1, axis=1), axis=2).max(1)
		doubled = np.linalg.norm(np.cross(rear[:, 1] - rear[:, 0], rear[:, 2] - rear[:, 0]), axis=1)
		yield result("shape.bend", "skin under the canopy's aft end: its triangles' longest side over their height, the most", 0.0, float((longest ** 2 / np.maximum(doubled, 1e-9)).max()), 5.0, "")
		over = (above > 1.5) & (inboard > 0.3) & (middle[:, 0] > cp["bow"]["station"] + 0.4) & (middle[:, 0] < 316)
		yield result("shape.bend", "fuselage's skin over the cockpit under the canopy, bow to partition", 0, int(over.sum()), 0, "faces")
		# where each inlet's outer skin hands over to the fuselage: the part of the
		# fuselage's section that the nacelle adds stands nowhere outside the
		# inlet's last ring (its jump from the body to the nacelle, just ahead,
		# would show beside the ring). Added: outside the section 4.5 in ahead,
		# and away from it (the spine narrowing there moves its points inside),
		# and not inside the LEX over it (the body's wall under the LEX goes
		# as hidden faces)
		ring = np.unique(edge[np.abs(edge[:, 0] - join) < 0.02][:, [2, 1]].round(4), axis=0)
		middle = ring.mean(0)
		ring = ring[np.argsort(np.arctan2(ring[:, 1] - middle[1], ring[:, 0] - middle[0]))]
		behind = jet.cut(["fuselage"], [join + 0.1, 100, 0], [1, 0, 0])[:, [2, 1]]
		ahead = jet.cut(["fuselage"], [join - 4.5, 100, 0], [1, 0, 0])[:, [2, 1]].reshape(-1, 2, 2)
		over = jet.cut(["lex_right"], [join + 0.1, 100, 0], [1, 0, 0])[:, [2, 1]].reshape(-1, 2, 2)
		added = [q for q in behind if q[0] > 0 and segment_distance(q, ahead) > 0.5 and not inside_segments(q, ahead) and not inside_segments(q, over)]
		if not added:
			raise KeyError("the fuselage adds no nacelle where the inlet ends")
		outside = [segment_distance(q, np.stack([ring, np.roll(ring, -1, axis=0)], 1)) for q in added if not inside_polygon(q, ring)]
		yield result("shape.joint", "fuselage standing out of an inlet's end where it hands over", 0.0, max(outside, default=0.0), 0.1)
		every = jet.points(sorted(jet.parts())).reshape(-1, 3, 3)
		for first, second in SEAMS:
			for side in ("left", "right"):
				a, b = (jet.points([n if n == "fuselage" else f"{n}_{side}"]).reshape(-1, 3, 3) for n in (first, second))
				mirror = np.array([1.0, 1.0, -1.0 if side == "left" else 1.0])
				worst = max(((seam(a * mirror, b * mirror, every * mirror, view), view) for view in ("above", "below", "outboard")))
				yield result("shape.seam", f"{first}_{side} and {second} crossing back and forth, worst seen from {worst[1]}", 0, worst[0], 3.0, "sq in")
		for drives, pose in (({}, "at rest"), (down, "gear down"), ({"stores": 1}, "every store shown")):
			parts = jet.parts(drives)
			# the side is a segment of the name, last (aileron_left) or not (gear_left_wheel)
			for left in sorted(n for n in parts if "left" in n.split("_") and not n.startswith("nozzle_")):
				right = "_".join("right" if s == "left" else s for s in left.split("_"))
				if right in parts and left not in ONE_SIDED:
					yield result("shape.mirror", f"{left} against {right}, {pose}", 0, mirrored(jet.points([left], drives), jet.points([right, *CLOSED.get(right, ())], drives)), 0.1)
			# a store's station is its side (the contract's Stores): station 2 is
			# station 8's mirror, an "a" side the other "a"
			for left in sorted(n for n in parts if STATION.match(n) and int(STATION.match(n)[2]) < 5):
				base, number, point = STATION.match(left).groups()
				right = f"{base}_{10 - int(number)}{point}"
				if right in parts:
					yield result("shape.mirror", f"{left} against {right}, {pose}", 0, mirrored(jet.points([left], drives), jet.points([right], drives)), 0.1)
			# the centreline rack's pads, across from each other
			for right, left in (("brace_5a", "brace_5b"), ("brace_5c", "brace_5d")):
				if left in parts and right in parts:
					yield result("shape.mirror", f"{left} against {right}, {pose}", 0, mirrored(jet.points([left], drives), jet.points([right], drives)), 0.1)
			# the nozzles whole: their flaps' stepped tabs turn the same way on
			# both engines (one engine, fitted either side: usaf120811FON144293
			# from below shows both staircases running the same way), so a
			# flap is no mirror of its twin, but the ring of them is, but for
			# the tabs' turn
			flaps = {side: sorted(n for n in parts if n.startswith(f"nozzle_{side}_petal_")) for side in ("left", "right")}
			if flaps["left"] and flaps["right"]:
				yield result("shape.mirror", f"left nozzle's flaps against the right's, {pose}", 0, mirrored(jet.points(flaps["left"], drives), jet.points(flaps["right"], drives)), 0.3)
			for name in sorted(n for n in parts if not {"left", "right"} & set(n.split("_")) and n not in ONE_SIDED
					and not (STATION.match(n) and (STATION.match(n)[2] != "5" or STATION.match(n)[3]))):
				p = jet.points([name], drives)
				yield result("shape.mirror", f"{name} about the centreline, {pose}", 0, mirrored(p, p), 0.1)

	yield from guard("shape", "shapes", shapes)

	# The nacelles' skin round the main gear's openings and the cheek station
	# (SMOOTH) shades smooth as exported: no triangle of no area, which a
	# point a cut leaves on an edge of a face it did not reach makes once that
	# face is split into triangles, and whose half turn there bends every
	# normal round the point into spikes; no corner's normal over 30 deg off
	# its triangle's, and no edge shaded smooth turning over 45 deg (the built
	# skin's worst 17 and 29, its real creases shaded sharp)
	def smooth():
		tris, normals = jet.shaded("fuselage")
		middle = FRAME.source(tris.mean(1))
		(f0, f1), (w0, w1), (b0, b1) = SMOOTH
		inside = (middle[:, 0] > f0) & (middle[:, 0] < f1) & (middle[:, 1] > w0) & (middle[:, 1] < w1) & (np.abs(middle[:, 2]) > b0) & (np.abs(middle[:, 2]) < b1)
		if not inside.any():
			raise KeyError("no fuselage skin round the main gear's openings")
		flat, off, worst, turn, where = shading(tris[inside], normals[inside])
		at = lambda k: " (at FS {:.0f}, WL {:.0f}, BL {:.0f})".format(*middle[inside][k]) if k is not None else ""
		yield result("shape.smooth", "nacelles' skin round the main gear's openings and the cheek station: triangles of no area", 0, flat, 0, "triangles")
		yield result("shape.smooth", f"there, a corner's normal off its triangle's, the worst{at(worst)}", 0.0, off, 30.0, "deg")
		yield result("shape.smooth", f"there, an edge shaded smooth turning, the worst{at(where)}", 0.0, turn, 45.0, "deg")

	yield from guard("shape.smooth", "nacelles' shading", smooth)

	# and nowhere on the fuselage's or the canopy's skin does a corner shade
	# as if its face looked away: a cut's point fallen beside a corner folds a
	# sliver over there, whose corner's normal turned inward
	def notched():
		for name in ("fuselage", "canopy"):
			count, where = averted(*jet.shaded(name))
			at = "" if where is None else " (the worst at FS {:.1f}, WL {:.1f}, BL {:.1f})".format(*FRAME.source(where[None])[0])
			yield result("shape.notched", f"{name}'s faces shaded as if they looked away" + at, 0, count, 0, "faces")

	yield from guard("shape.notched", "skin's corners", notched)

	# The nacelles' shoulders aft (SHOULDER), round in every photo from behind,
	# carry no hard line: the loft's columns take them in turns past the angle
	# the skin is shaded sharp at, and slide round them ahead of the tail. The
	# tailpipes inside them, the same mesh's, step where the liner starts
	def shoulder():
		tris, normals = jet.shaded("fuselage")
		middle = FRAME.source(tris.mean(1))
		(f0, f1), low, out = SHOULDER
		inside = (middle[:, 0] > f0) & (middle[:, 0] < f1) & (middle[:, 1] > low) & (np.abs(middle[:, 2]) > out) & (axial(middle)[1] > FACTS["layout"]["petals"]["tailpipe"] + 0.5)
		if not inside.any():
			raise KeyError("no fuselage skin on the nacelles' shoulders")
		length, sharpest, where = hard(tris[inside], normals[inside])
		at = "" if where is None else ", the sharpest {:.0f} deg at FS {:.1f}, WL {:.1f}, BL {:.1f}".format(sharpest, *FRAME.source(where[None])[0])
		yield result("shape.shoulder", "nacelles' shoulders aft: hard lines across the round" + at, 0.0, length / FRAME.unit, 0.5)

	yield from guard("shape.shoulder", "nacelles' shoulders", shoulder)

	# The stores' shapes (layout.stores, stores.lau7, stores.lau115,
	# stores.lau127), every store part shown: a group per store,
	# so one that cannot measure hides none of the others
	def stores():
		S, drives = F["layout"]["stores"], {"stores": 1}

		def section(names, point, normal):
			# The largest loop where a plane across `normal` through `point` cuts
			# the parts, in the plane's own axes (the first level), and its area
			normal = np.asarray(normal, float) / np.linalg.norm(normal)
			across = np.cross(normal, [0.0, 1.0, 0.0])
			across = across / np.linalg.norm(across)
			upward = np.cross(across, normal)
			best = None
			for loop in loops(jet.cut(names, point, normal, drives).reshape(-1, 2, 3)):
				if len(loop) < 4 or not np.allclose(loop[0], loop[-1]):
					continue
				flat = np.stack([(loop - point) @ across, (loop - point) @ upward], -1)
				if best is None or shoelace(flat) > best[1]:
					best = (flat, shoelace(flat))
			if best is None:
				raise ValueError(f"no section of {names} at {np.round(point, 1)}")
			return best

		def channel(names, point, normal, toward):
			# The channel along a launcher's face toward its round, across a plane
			# through `point`: its depth, the face's level less the section's reach
			# at the face's middle, and its width, where the reach falls more than
			# half that depth short
			normal = np.asarray(normal, float) / np.linalg.norm(normal)
			toward = np.asarray(toward, float) - normal * (np.asarray(toward, float) @ normal)
			toward = toward / np.linalg.norm(toward)
			side = np.cross(normal, toward)
			segments = jet.cut(names, point, normal, drives).reshape(-1, 2, 3) - point
			x, y = segments @ side, segments @ toward
			def reach(c):
				lo, hi = x.min(1), x.max(1)
				on = (lo <= c) & (hi >= c) & (hi > lo)
				k = (c - x[on, 0]) / (x[on, 1] - x[on, 0])
				return (y[on, 0] + k * (y[on, 1] - y[on, 0])).max()
			level = y.max()
			flat = x[y >= level - 0.02]
			middle = (flat.min() + flat.max()) / 2
			depth = level - reach(middle)
			if depth < 0.01:
				return depth, 0.0   # no channel
			edges = []
			for step in (-0.005, 0.005):
				c = middle
				while reach(c) < level - depth / 2:
					c += step
				edges.append(c)
			return depth, edges[1] - edges[0]

		def axes(name, station):
			# a launcher's or rack's axes from the round it carries: aft along
			# it, and from it toward the round (against the round's up)
			seat = jet.document["points"]["hardpoints"][station]["rounds"][name]
			ends = FRAME.source(np.array([seat["mount"], np.add(seat["mount"], seat["forward"]), np.add(seat["mount"], seat["up"])]))
			aft, up = ends[0] - ends[1], ends[2] - ends[0]
			return aft / np.linalg.norm(aft), -up / np.linalg.norm(up)

		def square(rounding, w, h):
			# a section's area against its box's, its corners rounded by
			# `rounding` of its smaller half
			r = rounding * min(w, h) / 2
			return 1 - (4 - math.pi) * r * r / (w * h)
		def tip():
			# The wingtip LAU-7: its length tip to tip, its section, its forward
			# cap and aft cone (where its section first and last stands whole), and
			# the channel along its outboard face
			tip = S["rails"]["tip"]
			front, aft = np.array(tip["front"], float), np.array(tip["aft"], float)
			axis = (aft - front) / np.linalg.norm(aft - front)
			p = jet.points(["rail_9"], drives)
			along = (p - front) @ axis
			off = p - front - np.outer(along, axis)
			# the rail's own corners, not its housings or the fairing beside it
			rail = (np.abs(off[:, 1]) <= value(F["stores"]["lau7"]["width"]) / 2 + 0.05) & (np.abs(off[:, 2]) <= value(F["stores"]["lau7"]["height"]) / 2 + 0.05)
			ends = along[rail]
			yield result("stores.lau7.length", "wingtip rail, tip to tip", value(F["stores"]["lau7"]["length"]), ends.max() - ends.min(), 0.3)
			middle = front + axis * 25.0   # clear of the fitting strip (40 to 90 in) and the housings
			flat, _ = section(["rail_9"], middle, axis)
			yield result("stores.lau7.width", "wingtip rail's section, standing", value(F["stores"]["lau7"]["width"]), np.ptp(flat[:, 1]), 0.05)
			yield result("stores.lau7.height", "wingtip rail's section, across", value(F["stores"]["lau7"]["height"]), np.ptp(flat[:, 0]), 0.05)
			depth, width = channel(["rail_9"], middle, axis, axes("rail_9", "9")[1])
			yield result("layout.stores", "wingtip rail's channel, deep", tip["channel"][1], depth, 0.05)
			yield result("layout.stores", "wingtip rail's channel, wide", tip["channel"][0], width, 0.05)
			stations = np.unique(np.round(ends, 2))
			full = np.array([np.ptp(p[rail][np.abs(along[rail] - t) < 0.01][:, 1]) for t in stations])
			whole = stations[full >= 0.995 * np.ptp(flat[:, 1])]   # its section whole, as half way along it
			yield result("layout.stores", "wingtip rail's forward cap, whole behind its tip", tip["nose"]["run"], whole.min() - ends.min(), 0.5)
			yield result("layout.stores", "wingtip rail's aft cone", tip["cone"], ends.max() - whole.max(), 0.5)
			# the ends' profiles (nose, taper): the section's standing height as a
			# share of the whole, between the rings either side
			standing = np.ptp(flat[:, 1])
			# the rail's own rings: a ring's worth of points within its section
			# across, not a stray vertex of the strips or the fairing's last ring
			counts = np.array([np.sum(np.abs(ends - t) < 0.01) for t in stations])
			across = np.array([np.ptp(off[rail][np.abs(ends - t) < 0.01][:, 2]) for t in stations])
			ring = (counts >= 20) & (across <= value(F["stores"]["lau7"]["height"]) + 0.1)
			share = lambda t: float(np.interp(t, stations[ring] - ends.min(), full[ring])) / standing
			nose, taper = tip["nose"], tip["taper"]
			for t in (1.1, 2.0):
				expect = nose["tip"] + (1 - nose["tip"]) * math.sin(math.pi / 2 * min(t / nose["run"], 1.0))
				yield result("layout.stores", f"wingtip rail's cap {t} in behind its tip, its share of the section", round(expect, 3), share(t), 0.03, "share")
			for d in (4.4, 7.7):
				expect = max(0.01, taper["close"] + (1 - taper["close"]) * min(d / tip["cone"], 1.0) ** taper["power"])
				yield result("layout.stores", f"wingtip rail's cone {d} in ahead of its tip, its share of the section", round(expect, 3), share(ends.max() - ends.min() - d), 0.03, "share")
			# the fairing and the formation lights' housings joining it to the tip
			# (layout.stores.rails.tip.adapter): each housing's outline, across it
			# at its middle buttline; the fairing's top at the rail's level out to
			# the step and at the wing's edge beyond it, clear of the housings
			adapter = tip["adapter"]
			most = lambda a: a.max() if len(a) else math.nan
			least = lambda a: a.min() if len(a) else math.nan
			strips, housing = F["layout"]["strips"], adapter["housings"]
			for key, above in (("tip", True), ("undertip", False)):
				(f0, w0, b0), (f1, w1, b1) = sorted(strips[key])
				face = (abs(b0) + abs(b1)) / 2
				cut = jet.cut(["rail_9"], np.array([(f0 + f1) / 2, (w0 + w1) / 2, face - housing["thick"] / 2]), [0.0, 0.0, 1.0], drives).reshape(-1, 3)
				cut = cut[(cut[:, 0] > f0 - 8) & (cut[:, 0] < f1 + 8) & ((cut[:, 1] > w0) if above else (cut[:, 1] < w0))]
				sign = 1 if above else -1
				for word, f, w in (("forward", f0, w0), ("aft", f1, w1)):
					edge = w + sign * (strips["width"] / 2 + housing["rim"])
					near = cut[np.abs(cut[:, 0] - (f + (housing["end"] if word == "aft" else -housing["end"]))) < 0.4]
					yield result("layout.stores", f"{key} strip's housing, its outer edge at its {word} end", edge, (most(near[:, 1]) if above else least(near[:, 1])), 0.05, "WL in")
				line = lambda f: w0 + (f - f0) * (w1 - w0) / (f1 - f0) + sign * (strips["width"] / 2 + housing["rim"])
				outer = cut[np.abs(cut[:, 1] - line(cut[:, 0])) < 0.1]
				yield result("layout.stores", f"{key} strip's housing, its outer edge's length", f1 - f0 + 2 * housing["end"], np.ptp(outer[:, 0]) if len(outer) else math.nan, 0.3)
				# its thickness 0.8 in inside its outer edge at its middle, past its
				# top edges' round and clear of the fairing below and beside it
				middle = (f0 + f1) / 2
				across = jet.cut(["rail_9"], np.array([middle, line(middle) - sign * 0.8, face]), [0.0, 1.0, 0.0], drives).reshape(-1, 3)
				across = across[(across[:, 2] > face - housing["thick"] - 0.6) & (across[:, 2] < face + 0.6) & (np.abs(across[:, 0] - middle) < 1.0)]
				yield result("layout.stores", f"{key} strip's housing, thick", housing["thick"], np.ptp(across[:, 2]) if len(across) else math.nan, 0.05)
			half = value(F["stores"]["lau7"]["width"]) / 2
			inner = adapter["edge"] - 0.3   # where the fairing leaves the tip's surfaces
			def fairing(station):
				# at a station: the rail's top and bottom less the fairing's 0.15 in
				# inset, the rail's inboard face 0.3 in inside it (the fairing's end
				# across), and the waterlines, highest and lowest, where the
				# section's segments cross a buttline
				k = (station - front[0]) / (aft[0] - front[0])
				wl, bl = front[1] + k * (aft[1] - front[1]), front[2] + k * (aft[2] - front[2])
				segments = jet.cut(["rail_9"], np.array([station, wl, 226.0]), [1.0, 0.0, 0.0], drives).reshape(-1, 2, 3)
				def crossing(at):
					spans = segments[(segments[:, 0, 2] - at) * (segments[:, 1, 2] - at) <= 0]
					share = (at - spans[:, 0, 2]) / np.where(spans[:, 1, 2] == spans[:, 0, 2], 1.0, spans[:, 1, 2] - spans[:, 0, 2])
					w = spans[:, 0, 1] + share * (spans[:, 1, 1] - spans[:, 0, 1])
					return most(w), least(w)
				return wl + half - 0.15, wl - half + 0.15, bl - value(F["stores"]["lau7"]["height"]) / 2 + 0.3, crossing
			# its section clear of the housings: an S-curve (a smoothstep across)
			# from the tip's surfaces at their edge to the rail's top and bottom
			# levels at the step, half way there half way across, then level
			top, bottom, face, crossing = fairing(530.0)
			ends = crossing(inner + 0.02)
			quarter, middle, beyond = crossing(inner + (adapter["step"] - inner) / 4), crossing((inner + adapter["step"]) / 2), crossing(adapter["step"] + 0.5)
			for i, word in ((0, "top"), (1, "underside")):
				level = (top, bottom)[i]
				# a quarter of the way the S-curve has gone 0.156 of the way, where a
				# straight slope from the edge to the step would have gone 0.25
				yield result("layout.stores", f"wingtip fairing's {word} at FS 530 a quarter of the way from the tip's edge to the step, on its S-curve", round(ends[i] + (level - ends[i]) * 0.15625, 2), quarter[i], 0.05, "WL in")
				yield result("layout.stores", f"wingtip fairing's {word} at FS 530 half way from the tip's edge to the step, half way to the rail's level", round((ends[i] + level) / 2, 2), middle[i], 0.05, "WL in")
				yield result("layout.stores", f"wingtip fairing's {word} at FS 530 just outboard of the step, level with the rail's", level, beyond[i], 0.05, "WL in")
			# its ends drawn in to a knife edge along the rail (taper): its standing
			# height 0.6 in inboard of the rail's face half its taper inside each
			# end, against the same 2 in past the taper, by the smoothstep half way
			first, last = adapter["chord"][0] + 0.3, adapter["chord"][1] - 0.3
			for word, inside, past in (("forward", first + adapter["taper"] / 2, first + adapter["taper"] + 2.0), ("aft", last - adapter["taper"] / 2, last - adapter["taper"] - 2.0)):
				heights = []
				for station in (inside, past):
					_, _, face, crossing = fairing(station)
					high, low = crossing(face - 0.6)
					heights.append(high - low)
				yield result("layout.stores", f"wingtip fairing's standing height half its taper inside its {word} end, against 2 in past the taper", 0.5, heights[0] / heights[1], 0.05, "share")
			# the lower housing the upper's mirror about the rail: its outer edge
			# as far under the rail's bottom as the upper's stands over its top,
			# less their strips' gaps to the rail, half way along each, and its
			# plate at the upper's buttline
			reach = {}
			for key, above in (("tip", True), ("undertip", False)):
				(f0, w0, b0), (f1, w1, b1) = sorted(strips[key])
				middle = (f0 + f1) / 2
				k = (middle - front[0]) / (aft[0] - front[0])
				axis_wl = front[1] + k * (aft[1] - front[1])
				face = (abs(b0) + abs(b1)) / 2
				cut = jet.cut(["rail_9"], np.array([middle, axis_wl, face - housing["thick"] / 2]), [0.0, 0.0, 1.0], drives).reshape(-1, 3)
				cut = cut[np.abs(cut[:, 0] - middle) < 0.5]
				reach[key] = most(cut[:, 1]) - (axis_wl + half) if above else (axis_wl - half) - least(cut[:, 1])
				across = jet.cut(["rail_9"], np.array([middle, (w0 + w1) / 2 + (1 if above else -1) * strips["width"] / 2, face]), [0.0, 1.0, 0.0], drives).reshape(-1, 3)
				across = across[(across[:, 2] > face - housing["thick"] - 0.6) & (across[:, 2] < face + 0.6) & (across[:, 0] > f0 - 6.0) & (across[:, 0] < f1 + 6.0)]
				reach[key + " face"] = most(across[:, 2])
			gap = strips["gap"]
			yield result("layout.stores", "wingtip lower housing's reach under the rail against the upper's over it, less the strips' gaps", reach["tip"] - gap["tip"], reach["undertip"] - gap["undertip"], 0.15)
			yield result("layout.stores", "wingtip lower housing's outboard face against the upper's", reach["tip face"], reach["undertip face"], 0.05, "BL in")

		def side():
			# a side rail's channel, the same LAU-7's: across station 8's outer
			# rail half way along it
			q = jet.points(["rail_8a"], drives)
			lead, down = axes("rail_8a", "8")
			reach = (q - q.mean(0)) @ lead
			depth, width = channel(["rail_8a"], q.mean(0) + lead * ((reach.min() + reach.max()) / 2 + 3.0), lead, down)
			yield result("layout.stores", "station 8's outer side rail's channel, deep", S["rails"]["tip"]["channel"][1], depth, 0.05)
			yield result("layout.stores", "station 8's outer side rail's channel, wide", S["rails"]["tip"]["channel"][0], width, 0.05)

		def rack():
			# The LAU-115 under station 8's pylon: its length, and its section half
			# way along
			r = jet.points(["rack_8"], drives)
			lead = axes("rack_8", "8")[0]
			reach = (r - r.mean(0)) @ lead
			# its length along its axis at mid-height: its end faces stand upright
			# on its sloping axis, so their corners reach past its middle line's ends
			level = np.array([0.0, 1.0, 0.0]) - lead * lead[1]
			level = level / np.linalg.norm(level)
			height = r @ level
			cut = jet.cut(["rack_8"], r.mean(0) + level * ((height.min() + height.max()) / 2 - r.mean(0) @ level), level, drives).reshape(-1, 3)
			yield result("stores.lau115.length", "station 8's LAU-115, end to end at mid-height", value(F["stores"]["lau115"]["length"]), np.ptp(cut @ lead), 0.3)
			flat, area = section(["rack_8"], r.mean(0) + lead * ((reach.min() + reach.max()) / 2), lead)
			w, h = np.ptp(flat[:, 0]), np.ptp(flat[:, 1])
			yield result("stores.lau115.width", "station 8's LAU-115's section, across", value(F["stores"]["lau115"]["width"]), w, 0.1)
			yield result("stores.lau115.height", "station 8's LAU-115's section, standing", value(F["stores"]["lau115"]["height"]), h, 0.1)
			yield result("layout.stores", "station 8's LAU-115's section against its box", square(S["rack"]["corner"], w, h), area / (w * h), 0.005, "share")
			# its front: upright, a ring in the upright plane across its axis 0.05 in
			# behind the front's middle standing `tip` of its height
			flat_ = np.array([lead[0], 0.0, lead[2]]) / np.linalg.norm([lead[0], lead[2]])
			front = cut[np.argmin(cut @ lead)]
			ring = jet.cut(["rack_8"], front + flat_ * 0.05, flat_, drives).reshape(-1, 3)
			tips = S["rack"]["tip"] if isinstance(S["rack"]["tip"], list) else [S["rack"]["tip"]] * 2
			yield result("layout.stores", "station 8's LAU-115's front, its height 0.05 in behind it", tips[1] * value(F["stores"]["lau115"]["height"]), np.ptp(ring[:, 1]), 0.2)
			yield result("layout.stores", "station 8's LAU-115's front, its width 0.05 in behind it", tips[0] * value(F["stores"]["lau115"]["width"]), np.ptp(ring @ np.cross(flat_, [0.0, 1.0, 0.0])), 0.2)

		def launcher():
			# station 8's outer LAU-127: its length; its section aft of the fitting
			# joining it to the LAU-115, in its own axes; its nose
			body = S["rails"]["launcher"]
			q = jet.points(["launcher_8a"], drives)
			lead, down = axes("launcher_8a", "8")
			reach = (q - q.mean(0)) @ lead
			yield result("stores.lau127.length", "station 8's outer LAU-127, end to end", value(F["stores"]["lau127"]["length"]), np.ptp(reach), 0.3)
			side = np.cross(lead, down)
			at = q.mean(0) + lead * (reach.max() - 10.0)
			cut = jet.cut(["launcher_8a"], at, lead, drives).reshape(-1, 3) - at
			yield result("stores.lau127.width", "station 8's outer LAU-127's section, across", value(F["stores"]["lau127"]["width"]), np.ptp(cut @ side), 0.1)
			yield result("stores.lau127.height", "station 8's outer LAU-127's section, standing", value(F["stores"]["lau127"]["height"]), np.ptp(cut @ down), 0.1)
			flat, area = section(["launcher_8a"], at, lead)
			w, h = np.ptp(cut @ side), np.ptp(cut @ down)
			yield result("layout.stores", "station 8's outer LAU-127's section against its box", square(body["corner"], w, h), area / (w * h), 0.005, "share")
			# its nose: each face (the round's, toward `down`, and the one away
			# from it) against its full line just behind both runs, ahead of the
			# fitting (which starts 3 in behind the LAU-115's front), at its own
			# run's ring and half way along it; the tip's height and where it
			# stands between them
			height = value(F["stores"]["lau127"]["height"])
			face = (q - q.mean(0)) @ down
			plus, minus = body["faces"]["runs"]
			full = (reach > reach.min() + max(plus, minus) + 0.5) & (reach < reach.min() + 15.0)
			toward, away = face[full].max(), face[full].min()
			def ring(run):
				# the ring nearest `run` behind the tip
				d = np.abs(reach - (reach.min() + run))
				return d < d.min() + 0.02
			yield result("layout.stores", f"station 8's outer LAU-127's round's face, {minus} in behind its tip, against its line", 0.0, face[ring(minus)].max() - toward, 0.05)
			yield result("layout.stores", f"station 8's outer LAU-127's far face, {plus} in behind its tip, against its line", 0.0, face[ring(plus)].min() - away, 0.05)
			for run, at_, sign, line, name in ((minus, body["faces"]["at"] - body["tip"] / 2, 1.0, toward, "round's face"), (plus, 1 - body["faces"]["at"] - body["tip"] / 2, -1.0, away, "far face")):
				drop = at_ * height * (1 - math.sin(math.pi / 4))
				reached = face[ring(run / 2)].max() if sign > 0 else face[ring(run / 2)].min()
				yield result("layout.stores", f"station 8's outer LAU-127's {name}, {run / 2} in behind its tip, short of its line", drop, sign * (line - reached), 0.05)
			tip_ = q[np.argmin(reach)]
			cut = jet.cut(["launcher_8a"], tip_ + lead * 0.05, lead, drives).reshape(-1, 3) - q.mean(0)
			yield result("layout.stores", "station 8's outer LAU-127's nose, its height 0.05 in behind its tip", body["tip"] * height, np.ptp(cut @ down), 0.1)
			yield result("layout.stores", "station 8's outer LAU-127's tip, its middle up from its round's face", body["faces"]["at"] * height, toward - ((cut @ down).max() + (cut @ down).min()) / 2, 0.1)

		def ejector():
			# station 6's LAU-116 as the photos show it (layout.stores.lau116): its
			# block and the fairing over it, the airframe's (the cheek station's
			# node, so shown with no stores as on the clean jets' photos: read at
			# rest), its front edge where the photos mark it (the crease where the
			# ramp, drawn in, meets the face's plane, 0.8 in), its face at the
			# marks' buttlines (0.3 in) and its bottom (0.1 in) 2 in behind it, the
			# crest's height (0.1 in) just behind it and its buttline at its own
			# station (the section's top, within its marks' spread); the station's
			# top along the fairing's line at its knots, over the box set in from
			# the box's top corner and ending on its top; the ramp's line at its
			# knots and its front; and at its joint with the box, its face and its
			# bottom running on into the box's: each read 0.5 in either side of the
			# joint
			lau, box = S["lau116"], F["layout"]["nacelle"]["cheek"]
			fairing, ramp = lau["fairing"], lau["fairing"]["ramp"]
			e = jet.points(["fairing_cheek_right"])
			front = (lau["front_top"][0] + lau["front_bottom"][0]) / 2
			line = lambda knots, s: float(np.interp(s, *zip(*knots)))
			section = lambda station: jet.cut(["fairing_cheek_right"], [station, 100, 0], [1, 0, 0])

			def across(station, outer=-math.inf):
				# the section at a station: its lowest and highest waterline and its
				# outboard buttline, of its points outboard of `outer`
				c = section(station).reshape(-1, 3)
				c = c[c[:, 2] > outer]
				return (c[:, 1].min(), c[:, 1].max(), c[:, 2].max()) if len(c) else (math.nan,) * 3

			# its front edge, the foremost corner on the face's plane between its
			# bottom's corner and an inch under the box's top's height, within 8 in
			# of the marks (ahead of it the ramp's sections are drawn in off the
			# plane, by little near the top where the skin flares out to it)
			knee = line(box["top"], box["front"])
			on = e[(np.abs(e[:, 2] - cheek_face(e[:, 0], e[:, 1])) < 0.02) & (e[:, 1] > lau["front_bottom"][1] + 0.3) & (e[:, 1] < knee - 1.0) & (np.abs(e[:, 0] - front) < 8)]
			built = on[:, 0].min() if len(on) else math.nan
			for key, mark in (("front_top", lau["front_top"]), ("front_bottom", lau["front_bottom"])):
				yield result("layout.stores", f"station 6's LAU-116's front edge against {key}'s station", mark[0], built, 0.8, "FS in")
			yield result("layout.stores", "station 6's LAU-116's face against front_top's buttline", lau["front_top"][2], across_at(section(front + 2.0), lau["front_top"][1]), 0.3, "BL in")
			yield result("layout.stores", "station 6's LAU-116's bottom against front_bottom's waterline", lau["front_bottom"][1], across(front + 2.0)[0], 0.1, "WL in")
			yield result("layout.stores", "station 6's LAU-116's face against the hole's buttline", lau["hole"][2], across_at(section(lau["hole"][0]), lau["hole"][1]), 0.3, "BL in")
			yield result("layout.stores", "station 6's LAU-116's front edge's crest, 0.05 in behind it", lau["crest"][1], across(front + 0.05)[1], 0.1, "WL in")
			c = section(lau["crest"][0]).reshape(-1, 3)
			yield result("layout.stores", f"station 6's LAU-116's crest, its buttline (the section's top at FS {lau['crest'][0]:g})", lau["crest"][2], c[np.argmax(c[:, 1]), 2] if len(c) else math.nan, 0.38, "BL in")
			for station, want in fairing["top"][:-1]:
				yield result("layout.stores", f"station 6's LAU-116's fairing's top at FS {station:g}", want, across(station)[1], 0.1, "WL in")
			end = fairing["top"][-1][0]
			risen = e[e[:, 1] > np.interp(e[:, 0], *zip(*box["top"])) + 0.2]
			yield result("layout.stores", "station 6's LAU-116's fairing's aft end on the box's top", end, risen[:, 0].max() if len(risen) else math.nan, 1.0, "FS in")
			middle = (box["front"] + end) / 2
			top = line(box["top"], middle)
			yield result("layout.stores", f"station 6's LAU-116's fairing over the box set in from its top corner, 0.3 in over it at FS {middle:g}",
				fairing["inset"], cheek_face(middle, top) - across_at(section(middle), top + 0.3), 0.1, "BL in")
			for station, want in ramp["top"][1:]:
				yield result("layout.stores", f"station 6's LAU-116's ramp's top at FS {station:g}", want, across(station)[1], 0.1, "WL in")
			yield result("layout.stores", "station 6's LAU-116's ramp's front", ramp["top"][0][0], e[:, 0].min(), 0.05, "FS in")
			# its forward hook, the store's, where the photos put it (hooks
			# forward): the middle of the foot of the hook ahead of the hooks'
			# middle, where it stands on the round
			hooks = jet.points(["ejector_6"], {"stores": 1})
			forward = hooks[hooks[:, 0] < (hooks[:, 0].min() + hooks[:, 0].max()) / 2]
			forward = forward[forward[:, 1] < forward[:, 1].min() + 0.3]
			yield result("layout.stores", "station 6's LAU-116's forward hook's middle", lau["hooks"]["forward"]["station"], (forward[:, 0].min() + forward[:, 0].max()) / 2, 0.1, "FS in")
			ahead, behind = across(box["front"] - 0.5), across(box["front"] + 0.5)
			yield result("layout.stores", "station 6's LAU-116's face 0.5 in ahead of its aft end against the cheek box's 0.5 in behind its front", behind[2], ahead[2], 0.05, "BL in")
			yield result("layout.stores", "station 6's LAU-116's bottom 0.5 in ahead of its aft end against the cheek box's 0.5 in behind its front", behind[0], ahead[0], 0.1, "WL in")

		def pylon():
			# The SUU-62: its bottom flat at its front's lower end, clear of the
			# tank, whose own the brace pads between them are, and its sides
			# flat: its section's area against its box's, as its corners'
			# rounding gives
			line = S["centreline"]
			c = jet.points(["pylon_5"], drives)
			yield result("layout.stores", "SUU-62's bottom, along its whole length", line["bottom"], c[:, 1].min(), 0.05, "WL in")
			hung = jet.points(["tank_5"], drives)
			pads = hung[hung[:, 1] > line["bottom"]]
			yield result("layout.stores", "the centreline tank's brace pads, their station", np.mean(line["braces"]), (pads[:, 0].min() + pads[:, 0].max()) / 2 if len(pads) else math.nan, 0.1, "FS in")
			flat, area = section(["pylon_5"], np.array([(line["front"] + line["back"]) / 2, 80.0, 0.0]), [1.0, 0.0, 0.0])
			w, h = np.ptp(flat[:, 0]), np.ptp(flat[:, 1])
			# its corners' radius from the section's area short of its box
			yield result("layout.stores", "SUU-62's section's corners, their radius", line["corner"] * min(w, h) / 2, math.sqrt(max(0.0, w * h - area) / (4 - math.pi)), 0.1)
			# its sides closing to its leading edge in straight lines: half its
			# width half way along the taper
			lead = (line["front"] + line["top"]) / 2
			flat, _ = section(["pylon_5"], np.array([lead + line["taper"] / 2, 81.0, 0.0]), [1.0, 0.0, 0.0])
			yield result("layout.stores", "SUU-62's width half way along its nose's taper", line["width"] / 2, np.ptp(flat[:, 0]), 0.1)
			# its aft end (dvids_4642578): full width to the upright aft face, and
			# the bottom rising into it round its corner (its first ring aft)
			flat, _ = section(["pylon_5"], np.array([line["back"] - line["round"] - 1.0, 81.0, 0.0]), [1.0, 0.0, 0.0])
			yield result("layout.stores", "SUU-62's width 1 in ahead of its aft corner", line["width"], np.ptp(flat[:, 0]), 0.1)
			r = line["round"]
			at_ = line["back"] - r * math.sin(math.pi / 12)
			ring = c[np.abs(c[:, 0] - at_) < 0.02]
			yield result("layout.stores", "SUU-62's bottom where it rounds into its aft face", line["bottom"] + r - math.sqrt(r * r - (at_ - (line["back"] - r)) ** 2),
				ring[:, 1].min() if len(ring) else math.nan, 0.03, "WL in")
			yield result("layout.stores", "SUU-62's aft face, its station", line["back"], c[:, 0].max(), 0.05, "FS in")
			# the wing pylons' width, square across their middles (the right
			# outboard and inboard)
			for station in (7, 8):
				p = jet.points([f"pylon_{station}"], drives)
				middle = (p[:, 0].min() + p[:, 0].max()) / 2
				flat, _ = section([f"pylon_{station}"], np.array([middle, p[:, 1].min() + 2.0, np.median(p[:, 2])]), [1.0, 0.0, 0.0])
				yield result("layout.stores", f"station {station}'s pylon's width, across its middle", S["pylon"]["width"], np.ptp(flat[:, 0]), 0.1)
				# its trailing edge, upright above its tail and leaning forward
				# to the wing: its top at stations up it, from the tail's own
				# (the inboard's pylon is the outboard's, moved)
				back, tail = np.array(S["pylon"]["back"], float), p[p[:, 0] > p[:, 0].max() - 0.05]
				moved = np.array([tail[:, 0].max(), tail[:, 1].min()]) - np.array(S["pylon"]["tail"][:2], float)
				off = []
				for x, y in back:
					up, _ = section([f"pylon_{station}"], np.array([x + moved[0] - 0.05, 0.0, 0.0]), [1.0, 0.0, 0.0])
					off.append(up[:, 1].max() - (y + moved[1]))
				yield result("layout.stores", f"station {station}'s pylon's trailing edge under its line, the worst of {len(back)}", 0.0, max(off, key=abs), 0.25)
				# its plan: its width at stations along it, each at a height on
				# its nose, its round leading edge or its tail
				plan, front = S["pylon"]["plan"], np.array(S["pylon"]["front"], float)
				lead = lambda w: float(np.interp(w, front[:, 1], front[:, 0]))
				trail = lambda w: float(np.interp(w, back[::-1, 1], back[::-1, 0]))

				def wide(x, w):
					# across the pylon at the outboard's station and waterline
					c = jet.cut([f"pylon_{station}"], [x + moved[0], 0.0, 0.0], [1.0, 0.0, 0.0], drives).reshape(-1, 2, 3) - [0.0, moved[1], 0.0]
					c = c[(c[:, :, 1].min(1) <= w) & (c[:, :, 1].max(1) > w)]
					share = (w - c[:, 0, 1]) / (c[:, 1, 1] - c[:, 0, 1])
					return float(np.ptp(c[:, 0, 2] + share * (c[:, 1, 2] - c[:, 0, 2]))) if len(c) else math.nan
				full = S["pylon"]["width"]
				for w in (86.5, 91.0, 94.0):
					yield result("layout.stores", f"station {station}'s pylon's nose at WL {w:g}, its leading edge's width", plan["edge"], wide(lead(w) + 0.05, w), 0.15)
					yield result("layout.stores", f"station {station}'s pylon's nose at WL {w:g}, half way to its seam", (plan["edge"] + full) / 2, wide((lead(w) + plan["seam"]) / 2, w), 0.15)
					yield result("layout.stores", f"station {station}'s pylon's nose at WL {w:g}, just behind its seam", full, wide(plan["seam"] + 0.5, w), 0.1)
				for w in (101.0, 104.0):
					yield result("layout.stores", f"station {station}'s pylon at WL {w:g}, a third of the way round its leading edge", full * math.sqrt(1 - (2 / 3) ** 2), wide(lead(w) + plan["round"] / 3, w), 0.4)
					yield result("layout.stores", f"station {station}'s pylon at WL {w:g}, behind its round leading edge", full, wide(lead(w) + plan["round"] + 0.5, w), 0.1)
				for w in (92.0, 100.0):
					yield result("layout.stores", f"station {station}'s pylon at WL {w:g}, at its crease", full, wide(plan["crease"], w), 0.1)
					yield result("layout.stores", f"station {station}'s pylon at WL {w:g}, half way from its crease to its trailing edge", (full + plan["trail"]) / 2, wide((plan["crease"] + trail(w)) / 2, w), 0.15)
					yield result("layout.stores", f"station {station}'s pylon at WL {w:g}, its trailing edge's width", plan["trail"], wide(trail(w) - 0.05, w), 0.15)

		def bru32(station):
			# A pylon's BRU-32 below it (layout.stores.ejector,
			# stores.bru32): each point read along the pylon's line from where
			# the rack's middle should stand (aft, inches), across it (to
			# starboard) and down square to it from the pylon's bottom there,
			# which the arms' tops stand on; the centreline's stands deeper in
			# its pylon, its arms lowered (layout.stores.centreline rack)
			E, B, py = S["ejector"], F["stores"]["bru32"], S["pylon"]
			inboard, centre = station in (3, 7), S["centreline"] if station == 5 else None
			drop = centre["rack"]["drop"] if centre else 0.0
			shift = np.subtract(py["inboard"], py["nose"]) if inboard else np.zeros(3)
			sign = -1.0 if station < 5 else 1.0
			nose, tail = np.array(py["nose"], float) + shift, np.array(py["tail"], float) + shift
			if centre:
				nose, tail = np.array([centre["front"], centre["bottom"], 0.0]), np.array([centre["back"], centre["bottom"], 0.0])
			nose[2], tail[2] = nose[2] * sign, tail[2] * sign
			aft = (tail - nose) / np.linalg.norm(tail - nose)
			up = np.array([0.0, 1.0, 0.0]) - aft * aft[1]
			up /= np.linalg.norm(up)
			across = np.cross(aft, up)
			across *= np.sign(across[2])
			tank = S["tank"]
			middle = centre["rack"]["middle"] if centre else (tank["nose"][0] + tank["tail"][0]) / 2 + (0.0 if inboard else np.subtract(py["nose"], py["inboard"])[0])
			k = (middle - nose[0]) / (tail[0] - nose[0])
			line = nose + (tail - nose) * k
			# the pylon's bottom under its line there: where its cut crosses
			# the line, which its flat bottom need have no corner near
			cut = jet.cut([f"pylon_{station}"], line, [1.0, 0.0, 0.0], drives).reshape(-1, 2, 3)
			off = cut[:, :, 2] - line[2]
			cut, off = cut[off.prod(1) <= 0], off[off.prod(1) <= 0]
			share = np.abs(off[:, 0]) / np.maximum(np.abs(off).sum(1), 1e-9)
			origin = np.array([middle, (cut[:, 0, 1] + share * (cut[:, 1, 1] - cut[:, 0, 1])).min(), line[2]])
			frame = lambda p: np.stack([(p - origin) @ aft, (p - origin) @ across, (origin - p) @ up], -1)
			rack = frame(jet.points([f"ejector_{station}"], drives))
			top = E["feet"]["bottom"] + centre["rack"]["store"] - centre["bottom"] if centre else E["arms"]["top"]
			if not centre:
				yield result("stores.bru32.length", f"station {station}'s BRU-32, end to end", value(B["length"]), np.ptp(rack[:, 0]), 0.1)
			# its hooks' jaws (under the body, inside the feet's width) and its
			# ejector feet's ends
			feet = rack[rack[:, 2] > E["feet"]["bottom"] - top - 0.05]
			ends = [feet[np.sign(feet[:, 0]) == s] for s in (-1, 1)]
			centres = [(e[:, 0].min() + e[:, 0].max()) / 2 if len(e) else math.nan for e in ends]
			yield result("stores.bru32.braces", f"station {station}'s BRU-32's ejector feet, apart", value(B["braces"]), centres[1] - centres[0], 0.05)
			yield result("layout.stores", f"station {station}'s BRU-32's middle, where {'the photo' if centre else "the wing tank's middle"} puts it", 0.0, (centres[0] + centres[1]) / 2, 0.1)
			yield result("layout.stores", f"station {station}'s BRU-32's feet's ends under the pylon's bottom", E["feet"]["bottom"] - top, feet[:, 2].max() if len(feet) else math.nan, 0.03)
			yield result("layout.stores", f"station {station}'s BRU-32's feet across", E["feet"]["diameter"], np.ptp(ends[1][:, 1]) if len(ends[1]) else math.nan, 0.05)
			jaws = rack[(rack[:, 2] > E["body"]["bottom"] - top + 0.05) & (np.abs(rack[:, 1]) < E["hooks"]["width"] / 2 + 0.01) & (np.abs(np.abs(rack[:, 0]) - value(B["braces"]) / 2) > E["feet"]["diameter"] / 2 + 0.3)]
			# each jaw's points go to the hook they lie nearest, so a hook moved
			# along is read whole wherever it went
			marks = np.array([s * h / 2 for h in value(B["hooks"]) for s in (-1, 1)])
			nearest = np.abs(jaws[:, :1] - marks).argmin(1)
			for i, spacing in enumerate([] if centre else value(B["hooks"])):
				pair = [jaws[nearest == 2 * i + j] for j in (0, 1)]
				got = [(p[:, 0].min() + p[:, 0].max()) / 2 if len(p) else math.nan for p in pair]
				yield result("stores.bru32.hooks", f"station {station}'s BRU-32's {spacing:g} in hooks, apart", spacing, got[1] - got[0], 0.05)
			# its arms across, at their pair's station
			arms = rack[(np.abs(np.abs(rack[:, 0]) - value(B["braces"]) / 2) < E["arms"]["length"] / 2 + 0.01) & (rack[:, 2] > 0.05) & (rack[:, 2] < E["arms"]["bottom"] + drop - top + 0.01)]
			yield result("stores.bru32.width", f"station {station}'s BRU-32's sway brace arms, end to end across", value(B["width"]), np.ptp(arms[:, 1]) if len(arms) else math.nan, 0.05)
			if centre:
				yield result("layout.stores", f"station {station}'s BRU-32's arms' bottoms under the pylon's", E["arms"]["bottom"] + drop - top, arms[:, 2].max() if len(arms) else math.nan, 0.03)
				hangs = np.array(jet.document["points"]["hardpoints"]["5"]["store"]["top"])
				yield result("layout.stores", "station 5's store's top in the points file", centre["rack"]["store"], FRAME.source(hangs)[1], 0.02, "WL in")
			else:
				yield result("layout.stores", f"station {station}'s BRU-32's body across", E["body"]["width"], np.ptp(rack[(rack[:, 2] > 0.2) & (np.abs(rack[:, 0]) < 4.0), 1]), 0.05)
			# its pads at rest, as the figure draws them: their bottoms the
			# rack's height under its top
			pads = [f"brace_{station}{p}" for p in "abcd"]
			rest = frame(jet.points(pads, drives))
			yield result("stores.bru32.height", f"station {station}'s BRU-32's pads' bottoms under its top, at rest", value(B["height"]) + drop, rest[:, 2].max() + top, 0.05)
			# and on a BLU-111 hung on its feet: each pad's nearest corner on the
			# bomb's skin, none inside it
			radius = value(F["stores"]["blu111"]["diameter"]) / 2
			for pad in pads:
				on = frame(jet.points([pad], {**drives, f"braces.{station}": round(2 * radius * 0.0254, 4)}))
				gap = np.hypot(on[:, 1], E["feet"]["bottom"] - top + radius - on[:, 2]) - radius
				yield result("stores.blu111.diameter", f"{pad} on a BLU-111 under station {station}'s BRU-32, its nearest corner off the bomb's skin", 0.0, gap.min(), 0.02)

		return [("the wingtip LAU-7", tip), ("station 8's outer side rail", side), ("station 8's LAU-115", rack), ("station 8's outer LAU-127", launcher), ("station 6's LAU-116", ejector), ("the pylons", pylon)] + [
			(f"station {n}'s BRU-32", lambda n=n: bru32(n)) for n in (2, 3, 5, 7, 8)]

	for what, fn in stores():
		yield from guard("layout.stores", f"{what}'s shape", fn)

	# The stores' own atlas (layout.stores.paint, finish.py), read through the
	# station 7 tank's UVs: its joint rings darker than the paint beside them
	# all round, and its filler cap in the lid's colour on its right and not on
	# its left
	stores = atlas(jet.path, "stores")

	def stores_paint():
		if stores is None:
			return
		spec, tank = F["layout"]["stores"]["paint"], F["layout"]["stores"]["tank"]
		profile = np.array(tank["profile"], float)
		scale = float(np.linalg.norm(np.subtract(tank["tail"], tank["nose"]))) / profile[-1, 0]
		skins = {}   # tank: its triangles and their UVs

		def read(station, turns, node="tank_7"):
			# the stores' atlas where a wing tank's skin is at a station (inches
			# from its nose) and turns (degrees from its top toward its right);
			# the layout's is the right wing's
			if node not in skins:
				skins[node] = jet.textured(("stores",), [node])
			tris, uvs = skins[node]
			nose, tail = (np.array(tank[end], float) * [1, 1, 1 if node == "tank_7" else -1] for end in ("nose", "tail"))
			axis = (tail - nose) / np.linalg.norm(tail - nose)
			# the tank's right (+BL) and up (+WL), square to its axis (the
			# source frame's FS, WL, BL is left-handed: no cross products)
			right = np.array([0.0, 0.0, 1.0]) - axis * axis[2]
			right /= np.linalg.norm(right)
			up = np.array([0.0, 1.0, 0.0]) - axis * axis[1] - right * right[1]
			up /= np.linalg.norm(up)
			t = np.radians(np.asarray(turns, float))
			out = np.outer(np.cos(t), up) + np.outer(np.sin(t), right)
			radius = np.interp(station / scale, profile[:, 0], profile[:, 1])
			points = nose + axis * station + out * radius
			values = []
			for p, n in zip(points, out):
				k, b = hits(tris, (p + 2.0 * n)[None], -n)
				if k[0] < 0:
					values.append(np.nan)
					continue
				u, v = b[0]
				uv = uvs[k[0], 0] * (1 - u - v) + uvs[k[0], 1] * u + uvs[k[0], 2] * v
				values.append(float(sample(stores, uv[None])[0]))
			return np.array(values)

		turns = np.linspace(-150, 150, 13)
		tone = lambda colour: float(np.array(colour, float) @ [0.299, 0.587, 0.114])
		cap = spec["tank"]["cap"]
		lid, paint = tone(cap["colour"]), tone(F["layout"]["paint"]["lower"])
		from PIL import Image
		for node, nose in spec["tank"]["nose"].items():
			# each wing tank's nose off its own photo (layout.stores.paint tank
			# nose): its black, its cap's bare stuff and the grey each in its
			# colour where its sheet has them, and all of it where the sheet has
			# it, read over a grid of its skin
			sheet = dict(nose["sheet"], image=np.asarray(Image.open(HERE / nose["sheet"]["file"]).convert("RGB"), np.float32))
			long = sheet["image"].shape[1] * sheet["texel"]
			stations, around = np.arange(1.2, long, 0.7), np.arange(-176.0, 180.0, 8.0)
			plain = float(np.nanmedian(read(long + 6, turns, node)))
			got = np.array([read(s, around, node) for s in stations]) / plain
			shares = finishing().unrolled(sheet, *np.meshgrid(stations, around, indexing="ij")) / 2
			black, bare = shares[..., 0], shares[..., 1]
			tones = {"cap": (bare, tone(nose["tip"]) / paint), "grey": (1 - black - bare, 1.0)}
			if "colour" in nose:
				tones["black"] = (black, tone(nose["colour"]) / paint)
			for what, (share, target) in tones.items():
				yield result("paint.stores", f"{node}'s nose where its sheet has its {what}, against the paint aft of it", round(target, 3), float(np.nanmedian(got[share > 0.98])), 0.08, "share")
			wanted, ok = sum(share * target for share, target in tones.values()), np.isfinite(got)
			yield result("paint.stores", f"{node}'s nose against its sheet, their correlation", 1.0, float(np.corrcoef(got[ok], wanted[ok])[0, 1]), 0.2, "share")
		for mark in spec.get("markings", []):
			# a store's own marking (the star on the right tank): the paint
			# over its box on the outboard side against its ink there, and on
			# the inboard side, where there is none
			ink = finishing().star(mark["size"], 10, mark["line"])
			steps = (np.arange(0.2, mark["size"], 0.4) - mark["size"] / 2)
			girth = np.interp(mark["station"] / scale, profile[:, 0], profile[:, 1])
			wanted, got = [], {1: [], -1: []}
			for x in steps:
				rows = np.clip(((mark["size"] / 2 - steps) * 10).astype(int), 0, len(ink) - 1)
				wanted.append(ink[rows, min(int((x + mark["size"] / 2) * 10), len(ink) - 1)])
				for side in got:
					got[side].append(read(mark["station"] + x, side * (mark["turn"] - np.degrees(steps / girth))))
			wanted = np.concatenate(wanted)
			for side, target in ((mark["side"], 1.0), (-mark["side"], 0.0)):
				values = np.concatenate(got[side])
				ok = np.isfinite(values)
				yield result("paint.stores", f"{mark['node']}'s {mark['kind']} on its {'outboard' if target else 'inboard'} side: the paint over its box against its ink, their correlation", target, float(-np.corrcoef(values[ok], wanted[ok])[0, 1]), 0.35, "")
		on, off = read(cap["station"], [cap["turn"]])[0], read(cap["station"], [-cap["turn"]])[0]
		yield result("paint.stores", "tank's filler cap on its right against its left", lid / paint, on / off, 0.15, "share")
		# the wingtip LAU-7s one even tone (layout.stores.paint tip even): along
		# each one's top and bottom, sampled a texel apart down its body, the paint against its own mean over 5 in (the shade's slow
		# change taken out), its spread small. 48 bake samples a texel left
		# blotches of 2% an inch or two across, unlike from one rail to the other
		tip = F["layout"]["stores"]["rails"]["tip"]
		length = float(np.linalg.norm(np.subtract(tip["aft"], tip["front"])))
		for rail, sign in (("rail_9", 1), ("rail_1", -1)):
			tris, uvs = jet.textured(("stores",), [rail])
			front = np.array(tip["front"], float) * [1, 1, sign]
			axis = (np.array(tip["aft"], float) * [1, 1, sign] - front) / length
			for face, offset, direction in (("top", [0, 6.0, 0], [0, -1.0, 0]), ("bottom", [0, -6.0, 0], [0, 1.0, 0])):
				values = []
				for s in np.arange(tip["cap"] + 5, length - tip["cone"] - 5, 0.58):
					k, bary = hits(tris, (front + axis * s + offset)[None], np.array(direction, float))
					if k[0] >= 0:
						u, v = bary[0]
						values.append(sample(stores, (uvs[k[0], 0] * (1 - u - v) + uvs[k[0], 1] * u + uvs[k[0], 2] * v)[None])[0])
				values = np.array(values)
				spread = float(np.std((values - np.convolve(values, np.ones(9) / 9, "same"))[4:-4]) / values.mean()) if len(values) > 20 else math.nan
				yield result("paint.stores", f"wingtip rail's paint along its {face} ({rail}), against its mean over 5 in, its spread", 0.0, spread, 0.012, "share")
			# its outboard face wearing its photo (layout.stores.paint tip face):
			# the paint over a grid down it against the sheet's there, as each
			# pylon's side below, each row down the rail less its own mean: the
			# photo's bands run its whole length, and a foot along they still match
			from PIL import Image
			worn = dict(spec["tip"]["face"])
			worn["image"] = np.asarray(Image.open(HERE / worn["file"]).convert("RGB"), np.float32)
			over = np.array([0.0, 1.0, 0.0]) - axis * axis[1]
			over /= np.linalg.norm(over)
			places, tones = [], []
			for s in np.arange(tip["cap"] + 3, length - tip["cone"] - 3, 0.8):
				for h in np.arange(-1.6, 1.7, 0.4):
					k, bary = hits(tris, (front + axis * s + over * h + [0, 0, 8.0 * sign])[None], np.array([0, 0, -sign], float))
					if k[0] >= 0:
						u, v = bary[0]
						places.append([s, h])
						tones.append(sample(stores, (uvs[k[0], 0] * (1 - u - v) + uvs[k[0], 1] * u + uvs[k[0], 2] * v)[None])[0])
			places, tones = np.array(places), np.array(tones)

			def photo(along):
				d = np.stack([-(places[:, 0] + along), np.zeros(len(places)), places[:, 1]], -1) * 0.0254
				return finishing().lit(np.full((len(d), 3), 0.6), finishing().sheeted(worn, d, np.zeros(3))) @ [0.299, 0.587, 0.114]

			def level(values):
				rows = {h: values[places[:, 1] == h].mean() for h in np.unique(places[:, 1])}
				return values - np.array([rows[h] for h in places[:, 1]])
			here, there = (float(np.corrcoef(level(tones), level(photo(along)))[0, 1]) for along in (0.0, 12.0))
			yield result("paint.stores", f"wingtip rail's outboard face ({rail}) against its photo, their correlation less that a foot along", 0.75, here - there, 0.3, "share")
			# its body dark between its light ends (layout.stores.paint tip
			# body, the stores' grey on the cap and the cone): the outboard
			# face's paint down the body's middle against the cap's and the
			# cone's, the body's colour against the grey in luminance. Painted
			# by the frame's kind alone ("rail"), the body took the grey
			def outboard(stations):
				out = []
				for s in stations:
					k, bary = hits(tris, (front + axis * s + [0, 0, 8.0 * sign])[None], np.array([0, 0, -sign], float))
					if k[0] >= 0:
						u, v = bary[0]
						out.append(sample(stores, (uvs[k[0], 0] * (1 - u - v) + uvs[k[0], 1] * u + uvs[k[0], 2] * v)[None])[0])
				return np.array(out)
			body = outboard(np.linspace(length * 0.35, length * 0.65, 9))
			ends = outboard([tip["cap"] * 0.4, tip["cap"] * 0.6, length - tip["cone"] + 1.5, length - tip["cone"] + 3.0])
			luminance = [0.299, 0.587, 0.114]
			expected = float(np.dot(spec["tip"]["body"], luminance) / np.dot(F["layout"]["paint"]["lower"], luminance))
			ratio = float(np.median(body) / np.median(ends)) if len(body) and len(ends) else math.nan
			yield result("paint.stores", f"wingtip rail's body ({rail}) against its light ends, its paint's share", round(expected, 3), ratio, 0.08, "share")

		# each pylon's side wearing its photo (layout.stores.paint sheet): the
		# built paint's lightness over a grid on it against the sheet's there,
		# their correlation, and against the sheet a foot along, which tells a
		# sheet in its place from one that is not
		from PIL import Image
		tool = finishing()
		for node, kind, nose in [(f"pylon_{n}", "pylon", F["layout"]["stores"]["pylon"]["nose"]) for n in (2, 3, 7, 8)] + [("pylon_5", "centreline", F["layout"]["stores"]["centreline"])]:
			sheet = dict(spec[kind]["sheet"])
			sheet["image"] = np.asarray(Image.open(HERE / sheet["file"]).convert("RGB"), np.float32)
			tris, uvs = jet.textured(("stores",), [node])
			corners = tris.reshape(-1, 3)
			side = 1.0 if node in ("pylon_5", "pylon_7", "pylon_8") else -1.0
			start = np.array([nose["front"], nose["bottom"]]) if kind == "centreline" else np.array([corners[:, 0].min(), corners[corners[:, 0] < corners[:, 0].min() + 1.0][:, 1].min()])
			lows, highs = corners.min(0), corners.max(0)
			places, tones = [], []
			for x in np.arange(lows[0] + 4, highs[0] - 4, 0.8):
				for y in np.arange(lows[1] + 0.8, highs[1], 0.8):
					k, bary = hits(tris, np.array([[x, y, corners[:, 2].mean() + 12.0 * side]]), np.array([0.0, 0.0, -side]))
					if k[0] >= 0:
						u, v = bary[0]
						places.append([x, y])
						tones.append(sample(stores, (uvs[k[0], 0] * (1 - u - v) + uvs[k[0], 1] * u + uvs[k[0], 2] * v)[None])[0])
			places, tones = np.array(places), np.array(tones)
			def shown(along):
				d = places - start + [along, 0.0]
				return tool.lit(np.full((len(d), 3), 0.6), tool.sheeted(sheet, np.stack([-d[:, 0], np.zeros(len(d)), d[:, 1]], -1) * 0.0254, np.zeros(3))) @ [0.299, 0.587, 0.114]
			here, there = (float(np.corrcoef(tones, shown(along))[0, 1]) for along in (0.0, 12.0))
			yield result("paint.stores", f"{node}'s paint against its photo, their correlation less that a foot along", 0.75, here - there, 0.3, "share")
		# and each wing tank's outboard side, but for the stations of the star
		# and the filler cap, which are painted over it
		sheet = dict(spec["tank"]["sheet"])
		sheet["image"] = np.asarray(Image.open(HERE / sheet["file"]).convert("RGB"), np.float32)
		stations = np.concatenate([np.arange(40.0, 66.0, 1.3), np.arange(90.0, 176.0, 1.3)])
		for node, side in (("tank_3", -1), ("tank_7", 1)):
			around = side * np.arange(40.0, 140.0, 6.0)
			tones = np.array([read(x, around, node) for x in stations])
			x, turn = np.meshgrid(stations, around, indexing="ij")
			shown = lambda along: tool.lit(np.full(x.shape + (3,), 0.6), tool.unrolled(sheet, x + along, turn)) @ [0.299, 0.587, 0.114]
			ok = np.isfinite(tones)
			here, there = (float(np.corrcoef(tones[ok], shown(along)[ok])[0, 1]) for along in (0.0, 12.0))
			yield result("paint.stores", f"{node}'s paint against its photos, their correlation less that a foot along", 0.75, here - there, 0.3, "share")
		# and its tail cone's joint: the paint down the tank past it, the mean round its outboard side
		stations, around = np.arange(177.0, 185.0, 0.25), np.arange(40.0, 140.0, 6.0)
		tones = np.array([np.nanmean(read(x, around)) for x in stations])
		shown = np.array([(tool.lit(np.full((len(around), 3), 0.6), tool.unrolled(sheet, np.full(len(around), x), around)) @ [0.299, 0.587, 0.114]).mean() for x in stations])
		yield result("paint.stores", "the tail cone's joint against its photo, their correlation down the tank", 1.0, float(np.corrcoef(tones, shown)[0, 1]), 0.3, "share")

	yield from guard("paint", "stores' paint", stores_paint)

	# The landing gear's finishes (layout.paint gear): its legs, braces and
	# fittings white or chrome, its tyres rubber, its hubs white or the main's
	# hub finish, its doors' outer faces the paint and the rest of them white,
	# its bays white
	def gear_finishes():
		finishes = {}   # node: {material: triangles}
		for n in jet.model.nodes:
			name = n["name"]
			if n["mesh"] is None or not (name.startswith(("gear_", "well_")) or name == "launch_bar"):
				continue
			for tris, material in jet.model.meshes[n["mesh"]]:
				finishes.setdefault(name, {})
				finishes[name][material] = finishes[name].get(material, 0) + len(tris)
		legs = [n for n in finishes if n.startswith("gear_") and "door" not in n and "wheel" not in n] + ["launch_bar"]
		if len(legs) < 20:
			raise KeyError(f"gear: only {len(legs)} legs' parts built")
		yield result("shape.gear", "legs' faces in neither white nor chrome", 0, sum(c for n in legs for m, c in finishes.get(n, {}).items() if m not in LEG_FINISHES.get(re.sub("_(left|right)", "", n), ("white", "chrome"))), 0, "faces")
		# the main shock absorbers' red label (layout.gear legs main castings
		# shock label), on each shock's cap and nowhere else on the legs
		for leg in ("left", "right"):
			yield result("shape.gear", f"{leg} main shock's red label faces", 1, int(finishes.get(f"gear_{leg}_shock", {}).get("red", 0) > 0), 0, "present")
		# the launch bar's black band (layout.gear legs nose bar band): its
		# faces black, along the bar where the band lies
		band = jet.model.parts(verify.pose(jet.joints, {"gear": 1}), materials=("rubber",)).get("launch_bar")
		if band is None:
			raise KeyError("no launch bar band")
		b = F["layout"]["gear"]["legs"]["nose"]["bar"]
		tip, pivot = np.array(b["tip"], float), np.array(b["pivot"], float)
		back = np.linalg.norm(FRAME.source(band.reshape(-1, 3))[:, :2] - tip, axis=1)
		yield result("shape.gear", "launch bar's black band's far end back from the tip", b["band"][0], float(back.min()), 0.3)
		yield result("shape.gear", "launch bar's black band's near end back from the tip", b["band"][1], float(back.max()), 0.3)
		for name, hub in (("gear_right_wheel", "hub"), ("gear_left_wheel", "hub"), ("gear_nose_wheel", "white")):
			f = finishes.get(name, {})
			# rubber, the hub's finish, its caps' own (layout.gear tyres face
			# cap) and its slip mark's
			face_ = FACTS["layout"]["gear"]["tyres"]["nose" if "nose" in name else "main"]["face"]
			caps = {c[2] for c in face_["cap"] if c[2]} | ({"slip"} if "slip" in face_ else set())
			yield result("shape.gear", f"{name}'s faces in neither rubber nor {hub} nor its caps' {' or '.join(sorted(caps))}", 0, sum(c for m, c in f.items() if m not in caps | {"rubber", hub}), 0, "faces")
			yield result("shape.gear", f"{name}'s hub faces", 1, int(f.get(hub, 0) > 0), 0, "present")
		for name, below in FLUSH:
			if not name.startswith("gear_"):
				continue
			# its outer face, and its edges' band proud of the skin, in the
			# paint, but for a sliver smaller than a texel of it; the rest
			# white, but the edged doors' edges red or dark (EDGED, shape.flush,
			# paint.gear)
			painted = {tuple(np.round(t, 6).ravel()) for t in jet.model.parts(verify.pose(jet.joints, {}), materials=("paint",)).get(name, [])}
			f = finishes.get(name, {})
			yield result("shape.gear", f"{name}'s outer face, faces not in the paint", 0, sum(tuple(np.round(t, 6).ravel()) not in painted for t in jet.faces(name) if np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) / 2 > SLIVER), 0, "faces")
			kept = ("paint", "white", edged(name)) if name in EDGED else ("paint", "white", "edge", "hub") if name == TRAY else ("paint", "white")
			yield result("shape.gear", f"{name}'s other faces in neither the paint nor white{f' nor the {SHADE[edged(name)]} edge' if name in EDGED else ' nor its rim or floor' if name == TRAY else ''}", 0, sum(c for m, c in f.items() if m not in kept), 0, "faces")
			if name in EDGED:
				yield result("shape.gear", f"{name}'s {SHADE[edged(name)]} edge faces", 1, int(f.get(edged(name), 0) > 0), 0, "present")
		skin = FRAME.source(jet.tris(["fuselage"]).reshape(-1, 3)).reshape(-1, 3, 3)
		# under the LAU-116's ramp, block and fairing and the cheek box the
		# hidden faces' cull took the skin away (layout.stores.lau116 fairing,
		# layout.nacelle.cheek): a main bay's wall meets nothing there, its band
		# hidden behind them
		lau, box = F["layout"]["stores"]["lau116"]["fairing"], F["layout"]["nacelle"]["cheek"]
		stations = (lau["ramp"]["top"][0][0], box["edge"])
		waterlines = (min(w for _, w in box["bottom"]), max(w for _, w in lau["top"]))

		def covered(c):
			return (c[:, 0] >= stations[0]) & (c[:, 0] <= stations[1]) & (c[:, 1] >= waterlines[0]) & (c[:, 1] <= waterlines[1]) & (np.abs(c[:, 2]) >= box["face"]["buttline"] - 6)

		for name, want in (("well_main_left", "white"), ("well_main_right", "white"), ("well_nose", "white"), ("well_speedbrake", "paint"), ("well_probe", "paint")):
			f = finishes.get(name, {})
			# but the band along the skin, from the walls' feet to UNDER inside
			# it, in the paint (build.py wells())
			band = 0
			painted = jet.model.parts(verify.pose(jet.joints, {}), materials=("paint",)).get(name)
			if want != "paint" and painted is not None:
				corners = FRAME.source(painted.reshape(-1, 3))
				near = skin[((skin.max(1) >= corners.min(0) - 1) & (skin.min(1) <= corners.max(0) + 1)).all(1)]
				on = (closest(corners, near) <= UNDER + 0.02) | covered(corners)
				if name == "well_nose":
					# and the skin turned up either side of the drag brace's door, ahead of its bend
					brace = F["layout"]["gear"]["legs"]["nose"]["actuator"]["door"]
					on |= (corners[:, 0] > brace["front"][0] - 0.05) & (corners[:, 0] < brace["bend"] + 0.05)
				band = int(on.reshape(-1, 3).all(1).sum())
			yield result("shape.gear", f"{name}'s faces not in {want}, but its band along the skin", 0, sum(f.values()) - f.get(want, 0) - band if f else 1, 0, "faces")

	yield from guard("shape", "gear's finishes", gear_finishes)

	# no face of no area, in any part: its normal is undefined, and smoothing
	# folds it into its neighbours' corners, which shade as if on a crease
	def degenerate():
		least = (0.001 * FRAME.unit) ** 2
		parts = jet.model.parts(verify.pose(jet.joints, {}))
		flat = {name: int((np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2 < least).sum()) for name, t in parts.items()}
		worst = sorted((n, name) for name, n in flat.items() if n)[::-1][:3]
		yield result("shape.faces", "faces of no area in any part" + (f" (most in {', '.join(f'{name} {n}' for n, name in worst)})" if worst else ""), 0, sum(flat.values()), 0, "faces")

	yield from guard("shape", "faces of no area", degenerate)

	def doubled():
		# every part at rest, the gear's but folded: a part's faces lying on
		# others of it, the worst part named. The simple cockpit's glareshield's
		# skirt runs down through the walls beside it nearly along them, 0.5 sq
		# in of it within the tolerance, facing out where no eye is
		most, where = max((layered(FRAME.source(np.asarray(tris).reshape(-1, 3, 3))), name) for name, tris in jet.model.parts(verify.pose(jet.joints, {})).items())
		yield result("shape", f"a part's faces lying on each other, the worst ({where})", 0, most, 1.0, "sq in")
	yield from guard("shape", "faces lying on each other", doubled)

	# no closed part turned inward: the bake casts each face's light along its
	# normal, so an inward part reads its own inside and paints dark (the right
	# LEX painted at half the left's light when the build's turn guessed wrong)
	def facing():
		parts = jet.model.parts(verify.pose(jet.joints, {}))
		turned = {name: len(inverted(t)) for name, t in parts.items()}
		worst = sorted(name for name, n in turned.items() if n)
		yield result("shape.faces", "closed islands turned inward in any part" + (f" ({', '.join(worst)})" if worst else ""), 0, sum(turned.values()), 0, "islands")

	yield from guard("shape", "closed parts turned inward", facing)

	# each LEX closed at its square end (layout.lex aft, FS 452): with its
	# bottom 0.06 in under its landed top, the last section's faces folded
	# through each other and the mesh came out with two open loops there.
	# Edges used by one face alone, aft of FS 448, the corners welded at a
	# ten-thousandth of an inch
	def ended():
		parts = jet.model.parts(verify.pose(jet.joints, {}))
		for side in ("left", "right"):
			t = FRAME.source(parts[f"lex_{side}"].reshape(-1, 3))
			_, index = np.unique(np.round(t, 4), axis=0, return_inverse=True)
			index = index.reshape(-1, 3)
			edges = np.sort(np.concatenate([index[:, [0, 1]], index[:, [1, 2]], index[:, [2, 0]]]), axis=1)
			middles = np.concatenate([(t.reshape(-1, 3, 3)[:, a] + t.reshape(-1, 3, 3)[:, b]) / 2 for a, b in ((0, 1), (1, 2), (2, 0))])
			_, first, counts = np.unique(edges, axis=0, return_index=True, return_counts=True)
			open_ = first[counts == 1]
			yield result("shape.faces", f"{side} LEX's open edges aft of FS 448, at its square end", 0, int((middles[open_, 0] > 448.0).sum()), 0, "edges")

	yield from guard("shape", "the LEXes closed at their square ends", ended)

	# with the atlas, each leg lit as it stands gear down, not in the dark of
	# the bay it is stowed in: over the faces it shows, outside the bay gear
	# down and not enclosed by the leg itself (a cylinder's end inside the
	# casting it meets, which no light reaches), each face by its area, read
	# at points spread over it. Five views through the photos' cameras read
	# the faces they see at 0.93-0.96 of white; by triangle, the fittings'
	# small faces in the castings' corners outnumber the large ones
	barycentres = np.array([(i, j) for i in range(6) for j in range(6 - i)], float)
	barycentres = (barycentres + 1 / 3) / 6
	barycentres = np.c_[1 - barycentres.sum(1), barycentres]

	def gear_paint():
		image = atlas(jet.path, "white")
		if image is None:
			return
		white = float(np.mean(F["layout"]["paint"]["gear"]["white"])) / 255
		down = {"gear": 1}
		hull = jet.points(HULL, down).reshape(-1, 3, 3)
		for name in ("gear_right_strut", "gear_left_strut", "gear_nose_strut"):
			_, uvs = jet.textured(("white",), [name])
			tris, _ = jet.textured(("white",), [name], down)
			own = jet.points([name], down).reshape(-1, 3, 3)
			normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
			area = np.linalg.norm(normal, axis=1) / 2
			normal = normal / (2 * area[:, None] + 1e-12)
			centre = tris.mean(1)
			shown = ~enclosed(centre, hull) & ~(enclosed(centre + 0.05 * normal, own) & enclosed(centre - 0.05 * normal, own))
			lit = 0.0
			if shown.any():
				value = sample(image, np.einsum("pk,tkc->tpc", barycentres, uvs[shown]).reshape(-1, 2)) / white
				weight = np.repeat(area[shown], len(barycentres))
				order = np.argsort(value)
				lit = float(value[order][np.searchsorted(np.cumsum(weight[order]) / weight.sum(), 0.5)])
			yield result("paint.gear", f"{name}'s paint, of white at its median by area over the faces it shows, its shading baked gear down", 1.0, lit, 0.3, "share")

	yield from guard("paint", "gear's paint", gear_paint)

	# a door or the speedbrake, closed, painted as the skin round it: the
	# median of its outer faces' paint against the skin's within 6 in of
	# them and turned the same way, read at points spread over each face,
	# each by its area. Shaded where it stands open, with the open pose's
	# short reach, it reads lighter than the skin it closes into. Within 6%:
	# shaded closed, each reads 1.00-1.04. Not within 1.5 in of any door's
	# outline, where the paint draws its seam (build.py rims(): the seam's
	# texel and the next one's blend, a texel being about 0.7 in): the skin
	# round the forward nose doors, a strip between several doors, is mostly
	# seam, and its median read 10% darker than the skin's own shading
	def closure_paint():
		image = atlas(jet.path, "paint")
		if image is None:
			return
		skin, skin_uvs = jet.textured(("paint",), ["fuselage"])
		seams = np.concatenate([FRAME.source(outline(jet, d)) for d, _ in FLUSH])
		whole = FRAME.source(np.concatenate(list(jet.model.parts(verify.pose(jet.joints, {})).values())).reshape(-1, 3)).reshape(-1, 3, 3)

		def unit(tris):
			# the faces' outward normals: the stations run against the model's
			# x, so a cross product in this frame points in
			n = -np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
			return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]

		def painted(tris, uvs):
			# the paint at points spread over each face, each by its area
			area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2
			value = sample(image, np.einsum("pk,tkc->tpc", barycentres, uvs).reshape(-1, 2))
			return value, np.repeat(area, len(barycentres)), np.einsum("pk,tkc->tpc", barycentres, tris).reshape(-1, 3)

		def median(tris, uvs):
			# over the panels' tones laid there (laid()): a door is a panel,
			# its tone its own, stepping up or down across its seam; and over
			# the grey its face takes, the skin beside a door under the nose
			# turning up into the darker one
			value, weight, points = painted(tris, uvs)
			facing = np.repeat(unit(tris), len(barycentres), 0)
			value = value / laid(jet, points, facing) / grey(facing)
			near = seams[((seams >= points.min(0) - 1.5) & (seams <= points.max(0) + 1.5)).all(1)]
			off = np.full(len(points), np.inf)
			for start in range(0, len(points), 4096):
				if len(near):
					off[start : start + 4096] = np.linalg.norm(points[start : start + 4096, None] - near[None], axis=-1).min(1)
			value, weight = value[off > 1.5], weight[off > 1.5]
			order = np.argsort(value)
			return float(value[order][np.searchsorted(np.cumsum(weight[order]) / weight.sum(), 0.5)]) if weight.sum() > 0 else math.nan

		for name, below in FLUSH:
			tris, uvs = jet.textured(("paint",), [name])
			outward = np.array([0.0, -1.0 if below else 1.0, 0.0])
			outer = unit(tris) @ outward > 0.3 if len(tris) else np.zeros(0, bool)
			if not outer.any():
				yield result("paint.closures", f"{name}'s paint closed, of the skin's beside it", 1.0, math.nan, 0.06, "share")
				continue
			low, high = tris[outer].reshape(-1, 3).min(0) - 6, tris[outer].reshape(-1, 3).max(0) + 6
			centre = skin.mean(1)
			beside = (centre >= low).all(1) & (centre <= high).all(1) & (unit(skin) @ outward > 0.3)
			door = median(tris[outer], uvs[outer])
			yield result("paint.closures", f"{name}'s paint closed, of the skin's beside it", 1.0, door / median(skin[beside], skin_uvs[beside]), 0.06, "share")
			# a flush door's edges, closed, stand in a gap of no width against
			# the hole's rim and show only through the crack the two rims
			# leave at a glancing view: shaded at rest, no lighter than the
			# seam drawn along them (layout.panels shade); shaded open,
			# unshaded, they lit there as a dashed light line round the door.
			# An edge stands square to the outer face nearest it: the forward
			# nose doors wrap round the bay's sides, their outer faces turning
			# past 60 deg from the vertical, and read against the vertical
			# alone those passed for edges. One lying flush with the skin
			# beside it, a face of the skin turned its way (within 25 deg)
			# passing within a quarter inch of its middle, is no edge in a
			# crack but part of the jet's outside: an inner main door's
			# outboard edge fills the skin's corner under the nacelle's side,
			# the side's skin standing on in its plane 0.16 in away, and lit
			# as the side is
			normals, middles = unit(tris), tris.mean(1)
			nearest = np.flatnonzero(outer)[np.argmin(np.linalg.norm(middles[:, None] - middles[outer][None], axis=-1), axis=1)]
			edges = ~outer & (np.abs((normals * normals[nearest]).sum(1)) < 0.5)
			around = skin[(skin.min(1) <= high).all(1) & (skin.max(1) >= low).all(1)]
			facing = unit(around)
			for k in np.flatnonzero(edges):
				along = np.abs(facing @ normals[k]) > 0.9
				if along.any() and closest(middles[k][None], around[along])[0] < 0.25:
					edges[k] = False
			if not PROUD.get(name, 0.0):
				if not edges.any():
					raise ValueError(f"{name} has no edges")
				# only an edge some view from outside meets counts: one shut in
				# between the doors is lit as its bay and shows to no one
				value, weight, _ = painted(tris[edges], uvs[edges])
				light = (value > F["layout"]["panels"]["shade"] * door).reshape(-1, len(barycentres))
				some = np.flatnonzero(light.any(1))
				light[some] &= open_to(whole, middles[edges][some], normals[edges][some])[:, None]
				yield result("paint.closures", f"{name}'s edges' share lighter than its seam where a view from outside meets them", 0.0, float(weight[light.reshape(-1)].sum() / weight.sum()), 0.05, "share")

	yield from guard("paint", "closures' paint", closure_paint)

	# The mechanisms' strokes (layout.motion): each joint's last key against its
	# fact, what the points file hands the engine, and the poses no key states
	# outright measured off the posed model
	def motion():
		m = {k: v["value"] for k, v in F["layout"]["motion"].items() if isinstance(v, dict)}
		J = jet.joints
		last = lambda name: J[name]["keys"][-1][1]
		yield result("layout.motion", "canopy's opening", m["canopy"]["open"], math.degrees(last("canopy")), 0.05, "deg")
		# the slide along the sill (NATOPS 2.15.1): aft, and rising as it goes
		slide = np.asarray(J["canopy_slide"]["axis"], float) / np.linalg.norm(J["canopy_slide"]["axis"]) * last("canopy_slide") / 0.0254
		yield result("layout.motion", "canopy's slide aft", m["canopy"]["slide"], -slide[0], 0.01)
		yield result("layout.motion", "canopy's rise over its slide", m["canopy"]["rise"], slide[1], 0.01)
		yield result("layout.motion", "canopy's slide's share of the stroke", m["canopy"]["unlatch"], J["canopy"]["keys"][1][0], 0.001, "share")
		# its hinge at its aft top
		for i, unit in ((0, "FS"), (1, "WL")):
			yield result("layout.motion", f"canopy's hinge's {unit}", m["canopy"]["hinge"][i], jet.hinge("canopy")[i], 0.05, f"{unit} in")
		# its actuator's eye (layout.panel actuator) in the lugs under its shelf
		# all the way up, the tube and the canopy each carrying the point from
		# where it stands shut; the tolerance the keys' straight runs between
		# their steps
		eye, off = np.append(FRAME.model(np.array(F["layout"]["panel"]["actuator"]["eye"], float)), 1.0), 0.0
		for drive in np.linspace(0, 1, 41):
			worlds = jet.model.worlds(verify.pose(J, {"canopy": drive}))
			tube, lug = (worlds[jet.model.index[n]] @ np.linalg.inv(jet.model.rest[jet.model.index[n]]) @ eye for n in ("canopy_actuator_tube", "canopy"))
			off = max(off, float(np.linalg.norm(tube[:3] - lug[:3])) / FRAME.unit)
		yield result("layout.motion", "canopy's actuator's eye off the canopy's lugs through the stroke, its most", 0.0, off, 0.12)
		# its shell a seal's step proud of the skin it meets: each corner of its
		# edge (a side of one face only) off the fuselage, or at the bow off the
		# windscreen's arch; its most, along the frames it carries (layout.panel
		# canopy frame and sides), off those where they stand nearer, which
		# close the slit from inside there and have no skin under them
		edge = boundary(jet.points(["canopy"]).reshape(-1, 3, 3))
		if not len(edge):
			raise KeyError("no edge on the canopy")
		skin = jet.points(["fuselage", "windscreen"]).reshape(-1, 3, 3)
		lo, hi = edge.min(0) - 1.0, edge.max(0) + 1.0
		skin = skin[((skin.max(1) >= lo) & (skin.min(1) <= hi)).all(1)]
		off = closest(edge, skin)
		yield result("layout.motion", "canopy's edge off the skin under it, its least", m["canopy"]["seal"], float(off.min()), 0.02)
		framed = edge[:, 0] < F["layout"]["panel"]["canopy"]["sides"]["to"]
		off[framed] = np.minimum(off[framed], closest(edge[framed], jet.points(["cockpit_canopy"]).reshape(-1, 3, 3)))
		yield result("layout.motion", "canopy's edge off the skin under it, its most", m["canopy"]["seal"], float(off.max()), 0.02)
		# the probe out: its nozzle where the photos put it (layout.motion probe
		# nozzle and tip), read off the posed mesh: the nozzle's own axis from
		# the ball through the tip, the middle of its section at the ball's
		# station, and the furthest ring's ahead along it
		out = jet.points(["probe"], {"probe": 1})
		middle = lambda p: (p.min(0) + p.max(0)) / 2 if len(p) else np.full(3, np.inf)
		nozzle, point = np.array(m["probe"]["nozzle"]), np.array(m["probe"]["tip"])
		ahead = (point - nozzle) / np.linalg.norm(point - nozzle)
		along = (out - nozzle) @ ahead
		yield result("layout.motion", "probe out: its nozzle's ball centre off the photos'", 0.0, float(np.linalg.norm(middle(jet.cut(["probe"], nozzle, ahead, {"probe": 1})) - nozzle)), 0.3)
		yield result("layout.motion", "probe out: its nozzle's tip off the photos'", 0.0, float(np.linalg.norm(middle(out[along >= along.max() - 0.05]) - point)), 0.3)
		# its arm, stowed: a tube bent at the brace's lug, its skin a radius
		# off the line between its marks (layout.probe arm), and the nozzle's
		# rings round their own axis, out
		arm, brace = F["layout"]["probe"]["arm"], F["layout"]["probe"]["brace"]
		places = {t: jet.model.worlds(verify.pose(J, {"probe": t})) for t in np.linspace(0, 1, 21)}
		def carried(name, p, a, b):
			# a point, inches, riding a node, from where it stands at a of the stroke to where it stands at b
			i = jet.model.index[name]
			local = np.linalg.inv(places[a][i]) @ np.append(FRAME.model(np.array(p, float)[None])[0], 1.0)
			return FRAME.source((places[b][i] @ local)[None, :3])[0]
		bend, root = np.array(arm["bend"]), np.array(m["probe"]["root"])
		front = carried("probe", nozzle - ahead * arm["nozzle"]["flange"][-1][0], 1.0, 0.0)
		for s, a, b in ((147.0, front, bend), (158.0, front, bend), (171.0, bend, root)):
			u = (b - a) / np.linalg.norm(b - a)
			c = a + u * (s - a[0]) / u[0]
			off = np.linalg.norm(jet.cut(["probe"], c, u) - c, axis=1)
			yield result("layout.probe", f"probe's arm between its bands at FS {s:g}, its skin off its line", arm["radius"], float(off.max()) if len(off) else math.nan, 0.08)
			yield result("layout.probe", f"probe's arm between its bands at FS {s:g}, its flats off its line", arm["radius"], float(off.min()) if len(off) else math.nan, 0.12)
		for piece, k in (("nose", 3), ("collar", 5), ("flange", 2)):
			back, radius = arm["nozzle"][piece][k]
			c = nozzle - ahead * back
			off = np.linalg.norm(jet.cut(["probe"], c, ahead, {"probe": 1}) - c, axis=1)
			yield result("layout.probe", f"probe's nozzle's {piece} {back:g} in back from its ball, its radius", radius, float(off.max()) if len(off) else math.nan, 0.08)
		# each band's web reaching the door it carries
		under = jet.points(["probe_door"]).reshape(-1, 3, 3)
		for s in arm["bands"]["at"]:
			a, b = (front, bend) if s < bend[0] else (bend, root)
			u = (b - a) / np.linalg.norm(b - a)
			web = jet.cut(["probe"], a + u * (s - a[0]) / u[0], u)
			yield result("layout.probe", f"probe's band at FS {s:g}, its web off the door", 0.0, float(closest(web, under).min()) if len(web) else math.nan, 0.12)
		# the brace, out: its pins and the joint between its links where the
		# photos put them, each link reaching that joint, and the two meeting
		# there through the stroke
		for name, mark in (("probe_brace_upper", "pin"), ("probe_brace_lower", "base")):
			at_ = FRAME.source(places[1.0][jet.model.index[name]][:3, 3][None])[0]
			yield result("layout.probe", f"probe out: its brace's {mark} off the photos'", 0.0, float(np.linalg.norm(at_ - np.array(brace[mark]))), 0.1)
			yield result("layout.probe", f"probe out: {name} off its joint", 0.0, float(closest(np.array(brace["knee"], float)[None], jet.points([name], {"probe": 1}).reshape(-1, 3, 3))[0]), 1.0)
		apart = [float(np.linalg.norm(carried("probe_brace_upper", brace["knee"], 1.0, t) - carried("probe_brace_lower", brace["knee"], 1.0, t))) for t in places]
		yield result("layout.probe", "probe's brace's links apart at their joint, their most through the stroke", 0.0, max(apart), 0.15)
		# its light in the lower link's dish, on its front
		k = brace["lamp"]
		line = np.array(brace["base"], float) - np.array(brace["knee"], float)
		lit = middle(jet.points(["lamp_probe"], {"probe": 1}))
		yield result("layout.probe", "probe's light down its brace from the joint", k["below"], float((lit - np.array(brace["knee"])) @ line / np.linalg.norm(line)), 0.2)
		yield result("layout.probe", "probe's light ahead of its brace's line", True, bool(lit[0] < brace["knee"][0] - 0.5), 0)
		# what each is finished in: the arm, the brace and the door's inside
		# red, the nose dark, the collar white
		def finished(name, material, pose=1.0):
			return jet.model.parts(verify.pose(J, {"probe": pose}), materials=(material,)).get(name, np.zeros((0, 3, 3)))
		def area(t):
			return float(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2) / FRAME.unit ** 2
		for name in ("probe", "probe_brace_upper", "probe_brace_lower"):
			whole = area(jet.model.parts(verify.pose(J, {"probe": 1.0}))[name])
			yield result("layout.probe", f"{name}'s share in the arm's red", 0.8, area(finished(name, "red")) / whole, 0.2, "share")
		for material, piece in (("steel", "nose"), ("white", "collar")):
			t = FRAME.source(finished("probe", material).reshape(-1, 3))
			back = (nozzle - t) @ ahead if len(t) else np.array([math.nan])
			ends = [p[0] for p in arm["nozzle"][piece]]
			yield result("layout.probe", f"probe's nozzle's {material} from its {piece}'s front", min(ends), float(back.min()), 0.15)
			yield result("layout.probe", f"probe's nozzle's {material} to its {piece}'s back", max(ends), float(back.max()), 0.15)
		both = [area(finished("probe_door", material)) for material in ("red", "paint")]
		yield result("layout.probe", "probe door's inside in the arm's red, against its outside", 1.0, both[0] / both[1], 0.25, "share")
		# its door rides it, with no joint of its own; the forward door ahead of
		# it, on its own, closed at rest and with the probe out (layout.motion
		# probe forward)
		yield result("layout.motion", "probe door on a joint of its own", 0, int("probe_door" in J), 0, "joints")
		shut = jet.points(["probe_door_forward"])
		for end in (0, 1):
			moved = float(np.linalg.norm(jet.points(["probe_door_forward"], {"probe": end}) - shut, axis=1).max())
			yield result("layout.motion", f"probe's forward door off closed with the probe at {end}", 0.0, moved, 0.01)
		# it opens over the stroke's first share, the probe waiting as long
		door = J.get("probe_door_forward", {}).get("keys", [[1, 0]])
		widest = max(abs(k[1]) for k in door)
		yield result("layout.motion", "probe's forward door open by its share of the stroke", m["probe"]["forward"],
			min(k[0] for k in door if abs(k[1]) >= widest - 1e-6) if widest > 0 else 1.0, 0.01, "share")
		yield result("layout.motion", "probe waiting as long", m["probe"]["forward"], max(k[0] for k in J["probe"]["keys"] if abs(k[1]) < 1e-6), 0.01, "share")
		# the gear's mechanisms each on its own drive (the points file's motion
		# gear: each one's share of the stroke's time each way): every door on
		# the doors', the nose leg and the launch bar on the nose's, the rest
		# on the mains'; each door open by its stroke's end, which the
		# retraction's timeline gives the last of its time (layout.motion
		# doors), the legs' parts of it from the sequence, and the extension's
		# timeline the footage's (layout.motion extension)
		told = jet.document["motion"]
		line = told["gear"]
		gear = {n: j for n, j in J.items() if (j.get("drive") or "").startswith("gear.") and j["motion"] in ("rotate", "slide")}
		if len(gear) < 30:
			raise KeyError(f"only {len(gear)} gear joints")
		owned = sum(1 for n, j in gear.items() if j["drive"] != ("gear.doors" if "door" in n else "gear.nose" if n.startswith(("gear_nose", "launch_bar")) else "gear.main"))
		yield result("layout.motion", "gear joints on another mechanism's drive", 0, owned, 0, "joints")
		yield result("layout.motion", "joints on the plain gear drive", 0, sum(1 for j in J.values() if j.get("drive") == "gear"), 0, "joints")
		doors = [n for n in J if n.startswith("gear_door_")]
		if not doors:
			raise KeyError("no gear doors")
		closing = line["up"]["doors"]
		for n in doors:
			opened = min(k[0] for k in J[n]["keys"] if abs(k[1] - J[n]["keys"][-1][1]) < 1e-6)
			yield result("layout.motion", f"{n}'s share of the gear's travel to open", m["doors"]["open"], (1 - closing[0]) * opened if closing[1] == 1.0 else 0.0, 0.001, "share")
		legs = 1 - m["doors"]["open"]
		for leg in ("nose", "main"):
			order = m["sequence"][leg]
			for end, want, got in (("start", legs * (1 - order[1]), line["up"][leg][0]), ("end", legs * (1 - order[0]), line["up"][leg][1])):
				yield result("layout.motion", f"{leg} leg's retraction's {end}, its share of the time in the points file", want, got, 0.001, "share")
		for part in ("doors", "nose", "main"):
			for i, end in enumerate(("start", "end")):
				yield result("layout.motion", f"{part}' extension's {end}, its share of the time in the points file", m["extension"][part][i], line["down"][part][i], 0.001, "share")
		# each mechanism moves only its own parts: the nose leg alone down (the
		# doors open) puts the nose wheel where the gear down does and leaves
		# the main wheels stowed, and the mains alone the other way round
		wheels = {leg: [f"gear_{leg}_wheel"] for leg in ("nose", "left", "right")}
		centre = lambda leg, drives: jet.points(wheels[leg], drives).reshape(-1, 3).mean(0)
		for alone, moved in (("nose", ("nose",)), ("main", ("left", "right"))):
			drives = {"gear.doors": 1.0, f"gear.{alone}": 1.0}
			for leg in ("nose", "left", "right"):
				want = {"gear": 1.0} if leg in moved else {}
				yield result("layout.motion", f"{leg} wheel off where it stands {'down' if leg in moved else 'stowed'}, the {alone} leg{'s' if alone == 'main' else ''} alone down", 0.0,
					float(np.linalg.norm(centre(leg, drives) - centre(leg, want))), 0.01)
		# the gear's sequence and pace: no part but a door moving before the
		# doors are open, either way (retracting, the legs stowed before the
		# doors start to close; extending, the doors open before a leg starts);
		# every gear joint starting and stopping gently, its rate over its first
		# and last keys' span a small share of its fastest (a joint driven at a
		# steady rate jerks to speed and stops dead); and no sampled schedule
		# turning more than a half turn between neighbouring keys (a turn read
		# past a half turn wraps, and the part spins the wrong way round
		# between them)
		share = m["doors"]["open"]
		early = 0.0
		for f in (0.25, 0.5, 0.75, 1.0):
			posed = verify.pose(J, {"gear": share * f})
			early = max([early] + [abs(posed[n][2] - j["keys"][0][1]) for n, j in gear.items() if "door" not in n])
		yield result("layout.motion", "gear's largest move of a part but a door before the doors are open, retracting", 0.0, early, 1e-6, "rad or m")
		yield result("layout.motion", "gear's earliest leg's start before the doors are open, extending", 0.0, max(0.0, line["down"]["doors"][1] - min(line["down"]["nose"][0], line["down"]["main"][0])), 0.0, "share")
		abrupt = []
		for n, j in gear.items():
			xs, ys = [k[0] for k in j["keys"]], [k[1] for k in j["keys"]]
			rates = [abs((ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i])) for i in range(len(xs) - 1) if xs[i + 1] > xs[i]]
			moving = [i for i, r in enumerate(rates) if r > 1e-9]
			if moving:
				abrupt.append(max(rates[moving[0]], rates[moving[-1]]) / max(rates))
		yield result("layout.motion", "gear joints' rate at their stroke's ends, of their fastest, the most", 0.0, max(abrupt), 0.15, "share")
		# each main leg strokes as an actuator does (layout.motion stroke):
		# steady between short ramps, so the last fifth of its swing, where its
		# wheel rises straight into the bay, takes no more of the stroke's time
		# than the ramps and the steady speed give it
		ramp = m["stroke"]["ramp"]
		speed = 1 / (1 - ramp)

		def stroked(f):
			# as build.py's: speed rising and falling as smoothsteps over the ramps
			gathered = lambda x: x ** 3 - x ** 4 / 2
			if f <= ramp:
				return speed * ramp * gathered(f / ramp)
			if f >= 1 - ramp:
				return 1 - speed * ramp * gathered((1 - f) / ramp)
			return speed * (ramp / 2 + f - ramp)
		grid = np.linspace(0, 1, 2001)
		fifth = 1 - float(np.interp(0.8, [stroked(f) for f in grid], grid))
		for leg in ("left", "right"):
			keys = J[f"gear_{leg}_strut"]["keys"]
			xs, ys = np.array([k[0] for k in keys]), np.array([k[1] for k in keys])
			moving = np.nonzero(np.abs(np.diff(ys)) > 1e-9)[0]
			a, b = xs[moving[0]], xs[moving[-1] + 1]
			swing = ys[moving[-1] + 1] - ys[moving[0]]
			reach = ys[moving[0]] + 0.8 * swing
			at = float(np.interp(reach, ys[moving[0]:moving[-1] + 2], xs[moving[0]:moving[-1] + 2])) if swing > 0 else a
			yield result("layout.motion", f"{leg} main leg's last fifth of its swing, its share of the stroke's time", fifth, (b - at) / (b - a), 0.02, "share")
		wraps = sum(1 for j in J.values() if j["motion"] == "rotate" and len(j.get("keys", [])) > 2 and isinstance(j["keys"][0][1], (int, float))
			for a, b in zip(j["keys"], j["keys"][1:]) if abs(b[1] - a[1]) > math.pi)
		yield result("layout.motion", "sampled schedules' turns of over a half turn between neighbouring keys", 0, wraps, 0, "keys")
		for leg in ("left", "right"):
			yield result("layout.motion", f"{leg} main axle's turn, stowed", m["stowed"]["main"]["schedule"]["wheel"][-1][1], math.degrees(last(f"gear_{leg}_axle")), 0.05, "deg")
		for k in ("canopy", "probe", "bar", "fold", "hook", "scoop", "cabin", "swing"):
			yield result("layout.motion", f"{k}'s stroke time in the points file", m[k]["seconds"], told["seconds"][k], 0.001, "s")
		for k in ("unlatch", "fall", "lock"):
			yield result("layout.motion", f"canopy's closing {k} in the points file", m["canopy"][k], told["canopy"][k], 0.001, "s" if k != "unlatch" else "share")
		yield result("layout.motion", "scoop's travel", m["scoop"]["travel"], math.degrees(last("scoop")), 0.05, "deg")
		# the FCS ram air scoop (layout.scoop): its cap where the photos put it,
		# its can inside the skin stowed; deployed, the can fore and aft with
		# its mouth forward, standing out of the skin. Its ends: each the middle
		# of the points at the end of its own axis, the cap the outboard one at
		# rest, carried by index into the deployed pose
		sc, hull = F["layout"]["scoop"], jet.points(HULL).reshape(-1, 3, 3)
		rest, out = jet.points(["scoop"]).reshape(-1, 3), jet.points(["scoop"], {"scoop": 1}).reshape(-1, 3)
		if not len(rest):
			raise KeyError("no scoop")
		axis = np.linalg.svd(rest - rest.mean(0), full_matrices=False)[2][0]
		along = (rest - rest.mean(0)) @ axis
		ends = [along <= along.min() + 0.05, along >= along.max() - 0.05]
		if rest[ends[0]][:, 2].mean() > rest[ends[1]][:, 2].mean():
			ends.reverse()
		mouth, cap = ends
		centre = rest[cap].mean(0)
		for unit, i in (("FS", 0), ("WL", 1), ("BL", 2)):
			yield result("layout.scoop", "scoop's cap", sc["cap"][i], centre[i], 0.5, f"{unit} in")
		yield result("layout.scoop", "scoop's diameter", sc["diameter"], 2 * np.linalg.norm((rest - rest.mean(0)) - np.outer(along, axis), axis=1).max(), 0.1)
		yield result("layout.scoop", "scoop's length", sc["length"], along.max() - along.min(), 0.1)
		yield result("layout.scoop", "stowed scoop's mouth outside the airframe", 0, (~enclosed(np.unique(rest[mouth], axis=0), hull)).sum(), 0, "corners")
		line = out[mouth].mean(0) - out[cap].mean(0)
		yield result("layout.motion", "deployed scoop's mouth off straight ahead", 0.0, math.degrees(math.acos(min(1.0, -line[0] / np.linalg.norm(line)))), 5.0, "deg")
		yield result("layout.motion", "deployed scoop's points inside the airframe", 0, enclosed(np.unique(out, axis=0), hull).sum(), 0, "corners")
		# the cabin ram air scoop (layout.cabin): its door shut on the panel line
		# the photos place, its red inside and sides within the skin; open, its
		# front edge dropped below the skin as far as the photos see it
		# its outline on its painted face, not the red sides that swing up from
		# its edges
		door = jet.model.parts(verify.pose(jet.joints, {}), materials=("paint",)).get("scoop_cabin")
		if door is None:
			raise KeyError("no cabin scoop")
		door = FRAME.source(door.reshape(-1, 3))
		edges = F["layout"]["cabin"]["door"]
		for label, got, want in (("front", door[:, 0].min(), edges["front"]), ("aft end", door[:, 0].max(), edges["aft"]),
				("inboard side", -door[:, 2].max(), edges["inner"]), ("outboard side", -door[:, 2].min(), edges["outer"])):
			yield result("layout.cabin", f"shut cabin scoop's {label}", want, got, 0.1, "in")
		# its seam painted round it: a panel line whose corners are the door's
		box = lambda pts: (pts[:, 0].min(), pts[:, 0].max(), -pts[:, 2].max(), -pts[:, 2].min())
		want = (edges["front"], edges["aft"], edges["inner"], edges["outer"])
		seams = [np.abs(np.subtract(box(np.array(line, float)), want)).max() for line in F["layout"]["panels"]["lines"]]
		yield result("layout.cabin", "cabin scoop's door against the nearest panel line round it, its furthest edge", 0.0, float(min(seams)), 0.1, "in")
		# the vent across from it (layout.vent): its slot's edges, its roof as
		# far up as told, black, and the skin open under it
		v = F["layout"]["vent"]
		inside = jet.model.parts(verify.pose(jet.joints, {}), materials=("rubber",)).get("vent_belly")
		if inside is None:
			raise KeyError("no belly vent")
		inside = FRAME.source(inside.reshape(-1, 3))
		outline = np.array(v["outline"], float)
		for k, what in ((0, "FS"), (2, "BL")):
			for label, end in (("least", np.min), ("greatest", np.max)):
				yield result("layout.vent", f"belly vent's {label} {what}", float(end(outline[:, k // 2])), float(end(inside[:, k])), 0.1, "in")
		# the height of each of its walls, corner over corner (the belly slopes across it)
		_, corner = np.unique(inside[:, [0, 2]].round(2), axis=0, return_inverse=True)
		tall = [np.ptp(inside[corner.ravel() == k, 1]) for k in range(corner.max() + 1)]
		yield result("layout.vent", "belly vent's roof over its edge", v["depth"], float(np.median(tall)), 0.05, "in")
		middle = outline.mean(0)
		skin = jet.parts()["fuselage"].reshape(-1, 3, 3)
		over = hits(skin[(skin[..., 1] < (v["depth"] + 90 - 105) * 0.0254).any(1)], FRAME.model(np.array([[middle[0], 80.0, middle[1]]])), np.array([0.0, 1.0, 0.0]))[0]
		yield result("layout.vent", "skin left across the belly vent", 0, int((over >= 0).sum()), 0, "hits")
		red = jet.model.parts(verify.pose(jet.joints, {}), materials=("red",)).get("scoop_cabin")
		if red is None:
			raise KeyError("no red inside the cabin scoop")
		# (one an axis ray finds outside, out through the open vent across from
		# it, is judged again along oblique rays)
		red = np.unique(FRAME.source(red.reshape(-1, 3)), axis=0)
		red = [p for p in red[~enclosed(red, hull)] if not crossed(p, hull)]
		yield result("layout.cabin", "shut cabin scoop's red points outside the airframe", 0, len(red), 0, "points")
		yield result("layout.motion", "cabin scoop's travel", m["cabin"]["travel"], math.degrees(last("scoop_cabin")), 0.05, "deg")
		opened = FRAME.source(jet.model.parts(verify.pose(jet.joints, {"cabin": 1}), materials=("paint",))["scoop_cabin"].reshape(-1, 3))
		lip = door[:, 0] < door[:, 0].min() + 0.05
		yield result("layout.cabin", "open cabin scoop's front edge below the skin", F["layout"]["cabin"]["open"], float(door[lip, 1].mean() - opened[lip, 1].mean()), 0.15, "in")
		yield result("layout.motion", "rudders' toe-in in the points file", m["toe"], told["toe"], 0.001, "deg")
		yield result("layout.motion", "hook's sideways travel in the points file", m["swing"]["travel"], told["swing"], 0.001, "deg")

		def stowed(name, post):
			# the post's axis as the facts give it gear down (layout.gear legs),
			# carried by the rigid turn that takes the built part from its
			# gear-down pose to its rest
			down, rest = jet.points([name], {"gear": 1}), jet.points([name])
			u, _, vt = np.linalg.svd((rest - rest.mean(0)).T @ (down - down.mean(0)))
			return (u @ vt) @ (post / np.linalg.norm(post))
		g = F["layout"]["gear"]["legs"]
		post = stowed("gear_nose_strut", np.array([0.0, -1.0, 0.0]))
		yield result("layout.motion", "nose leg's rise above forward, stowed", m["stowed"]["nose"], math.degrees(math.asin(post[1])), 0.1, "deg")
		yield result("layout.motion", "nose leg stowed forward", math.cos(math.radians(m["stowed"]["nose"])), -post[0], 0.002, "share")
		def carried(name):
			# the rigid turn that takes a built part from its gear-down pose to
			# its rest, and the offset: (rotation, down's centre, rest's centre)
			down, rest = jet.points([name], {"gear": 1}), jet.points([name])
			u, _, vt = np.linalg.svd((rest - rest.mean(0)).T @ (down - down.mean(0)))
			return u @ vt, down.mean(0), rest.mean(0)

		main = m["stowed"]["main"]
		for leg, side in (("left", -1), ("right", 1)):
			# the leg turns about the trunnion's axis (the right's the mirror of
			# the left's) by the swing, never about its post
			want = np.array(main["axis"], float) * ([1, 1, 1] if side < 0 else [-1, -1, 1])
			want /= np.linalg.norm(want)
			R, _, _ = carried(f"gear_{leg}_strut")
			angle = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(R) - 1) / 2))))
			axis = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
			axis /= np.linalg.norm(axis)
			yield result("layout.motion", f"{leg} main leg's swing about its trunnion, stowed", main["swing"], angle, 0.1, "deg")
			yield result("layout.motion", f"{leg} main leg's trunnion axis off the facts'", 0.0, math.degrees(math.acos(min(1.0, abs(float(axis @ want))))), 0.2, "deg")
			# the shock absorber's stroke: the distance from the lug on the post
			# to the eye on the arm, the leg hanging in flight, standing as the
			# photos show it, and stowed, each end carried by its own part from
			# where the photos put it standing; out in flight by the stroke over
			# standing
			lug, eye = (np.array(p, float) * [1, 1, side] for p in g["main"]["shock"]["ends"])
			hidden = g["main"]["shock"]["hidden"]   # the upper cylinder's top, up its line from the pin
			def length(drives):
				ends = []
				for name_, p in ((f"gear_{leg}_strut", lug), (f"gear_{leg}_oleo", eye)):
					i = jet.model.index[name_]
					w0, w1 = jet.model.worlds(verify.pose(jet.joints, down))[i], jet.model.worlds(verify.pose(jet.joints, drives))[i]
					ends.append(FRAME.source((w1 @ np.linalg.inv(w0) @ np.append(FRAME.model(p[None])[0], 1.0))[:3][None])[0])
				return float(np.linalg.norm(ends[1] - ends[0])), ends[1]
			standing, flying = length(down), length({"gear": 1})
			yield result("layout.motion", f"{leg} main shock absorber's stroke, out in flight over standing", main["shrink"], flying[0] - standing[0], 0.1, "in")
			# the arm's turn up from hanging and the wheel's about the arm, by the
			# leg's swing (layout.motion stowed schedule)
			def turned(child, parent, gear):
				i, j = jet.model.index[child], jet.model.index[parent]
				w0, w1 = (jet.model.worlds(verify.pose(jet.joints, {own: g_})) for g_ in (1, gear))
				R = (np.linalg.inv(w1[j]) @ w1[i])[:3, :3] @ (np.linalg.inv(w0[j]) @ w0[i])[:3, :3].T
				return math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(R) - 1) / 2))))
			for what, part, child, parent in (("arm drawn up from hanging", "arm", "oleo", "strut"), ("wheel turned about the arm", "wheel", "axle", "oleo")):
				# at the gear's drive that has the leg that share of its swing up
				keys, own = (jet.joints[f"gear_{leg}_strut"][k] for k in ("keys", "drive"))
				rows = main["schedule"][part]
				for up, want in rows[1:]:
					gear = float(np.interp((1 - up) * keys[-1][1], [k[1] for k in keys], [k[0] for k in keys]))
					yield result("layout.motion", f"{leg} main {what}, {up:.2f} of the way up", want, turned(f"gear_{leg}_{child}", f"gear_{leg}_{parent}", gear), round(0.2 + paced(rows, up, main["swing"]), 2), "deg")
			# the drawn shock absorber holds together through both drives (the
			# gear's, flying, and the oleo's from hanging to the points file's
			# full): the can's closed end on the arm's eye and both pieces on the
			# line from the lug to it; the piston between them, its top never out
			# of the upper cylinder's end nor through its top, where it stops,
			# its foot never out of the can's top nor through its end; and its
			# chrome still showing with the leg fully in, by as much less than
			# standing as the shock is shorter, which is the facts' reserve
			full = jet.document["points"]["gear"][leg]["full"]
			shock_ = g["main"]["shock"]
			mc_ = g["main"]["castings"]
			radii = [mc_["shock"]["cap"][0] / 2, shock_["diameters"][1] / 2]   # the upper cylinder's, the can's
			ends_off, aim_off, gaps, feet, shown = 0.0, 0.0, [], [], []
			poses = [{"gear": k / 20} for k in range(21)] + [{"gear": 1, f"oleo.{leg}": full * k / 10} for k in range(1, 11)]
			for drives in poses:
				distance, eye_ = length(drives)
				parts = jet.model.parts(verify.pose(jet.joints, drives))
				i = jet.model.index[f"gear_{leg}_strut"]
				w0, w1 = jet.model.worlds(verify.pose(jet.joints, down))[i], jet.model.worlds(verify.pose(jet.joints, drives))[i]
				top_ = FRAME.source((w1 @ np.linalg.inv(w0) @ np.append(FRAME.model(lug[None])[0], 1.0))[:3][None])[0]
				along = (eye_ - top_) / distance
				reach_ = {}
				for piece, radius in (("shock", radii[0]), ("shock_can", radii[1]), ("shock_piston", shock_["diameters"][0] / 2)):
					q = FRAME.source(parts[f"gear_{leg}_{piece}"].reshape(-1, 3)) - top_
					t = q @ along
					aim_off = max(aim_off, float(np.linalg.norm(q - np.outer(t, along), axis=1).max()) - radius)
					reach_[piece] = (float(t.min()), float(t.max()))
				# the can ends in its foot's boss round the eye (castings fittings foot)
				ends_off = max(ends_off, abs(reach_["shock_can"][1] - distance - mc_["fittings"]["foot"] / 2))
				# the piston's top inside the upper cylinder (in past its end), and
				# short of half an inch under the cylinder's top
				gaps.append((reach_["shock"][1] - reach_["shock_piston"][0], reach_["shock_piston"][0] + hidden - 0.5))
				feet.append((reach_["shock_piston"][1] - reach_["shock_can"][0], reach_["shock_can"][1] - reach_["shock_piston"][1]))
				shown.append(reach_["shock_can"][0] - reach_["shock"][1])
			drawn_in = standing[0] - length({"gear": 1, f"oleo.{leg}": full})[0]
			yield result("layout.motion", f"{leg} main shock absorber fully in, shorter than standing", shock_["reserve"], drawn_in, 0.1, "in")
			# the can's top is its ribbed collar's, 0.2 in over the can's own
			parts = jet.model.parts(verify.pose(jet.joints, down))
			cap_, collar_ = (FRAME.source(parts[f"gear_{leg}_{p}"].reshape(-1, 3)) - lug for p in ("shock", "shock_can"))
			chrome = float((collar_ @ ((eye - lug) / standing[0])).min() - (cap_ @ ((eye - lug) / standing[0])).max())
			yield result("layout.motion", f"{leg} main shock's chrome showing, fully in", chrome - shock_["reserve"], shown[-1], 0.2, "in")
			yield result("layout.motion", f"{leg} main shock piston's foot out of the can's top through both drives, its most", 0.0, max(0.0, -min(a for a, _ in feet)), 0.05, "in")
			yield result("layout.motion", f"{leg} main shock piston's foot past the can's end through both drives, its most", 0.0, max(0.0, -min(b for _, b in feet)), 0.05, "in")
			yield result("layout.motion", f"{leg} main shock can's end off the arm's eye through both drives, its most", 0.0, ends_off, 0.1, "in")
			yield result("layout.motion", f"{leg} main shock absorber off its line from the lug to the eye through both drives, its most", 0.0, max(0.0, aim_off), 0.5, "in")
			yield result("layout.motion", f"{leg} main shock piston's top inside the upper cylinder through both drives, its least", 1.0, min(a for a, _ in gaps), 0.1, "in")
			yield result("layout.motion", f"{leg} main shock piston's top past half an inch under the upper cylinder's top through both drives, its most", 0.0, max(0.0, -min(b for _, b in gaps)), 0.05, "in")
			yield result("layout.motion", f"{leg} main shock piston's top off half an inch under the upper cylinder's top, fully in", 0.0, gaps[-1][1], 0.1, "in")
			# the trailing arm's droop in flight, as the approach photos show it:
			# the arm from its pivot to the eye, standing against flying
			pivot_ = np.array(g["main"]["pivot"], float) * [1, 1, side]
			a_, b_ = standing[1] - pivot_, flying[1] - pivot_
			yield result("layout.gear", f"{leg} main trailing arm's droop in flight", g["main"]["droop"], math.degrees(math.acos(float(a_ @ b_) / float(np.linalg.norm(a_) * np.linalg.norm(b_)))), 6.0, "deg")
		# the lowered launch bar's lowest point, its cross-head's or its
		# tongue's, over the ground under the nose tyres
		bar = jet.points(["launch_bar"], {**down, "bar": 1})
		nose = jet.points(["gear_nose_wheel"], down)
		yield result("layout.motion", "lowered launch bar's lowest point over the ground", m["bar"]["deck"], bar[:, 1].min() - nose[:, 1].min(), 0.2)

		def ends(name, drives):
			# a tube's two end rings' middles, each the mean of the points at
			# the end of its own axis
			p = np.unique(jet.points([name], drives), axis=0)
			axis = np.linalg.svd(p - p.mean(0), full_matrices=False)[2][0]
			along = (p - p.mean(0)) @ axis
			return p[along <= along.min() + 0.05].mean(0), p[along >= along.max() - 0.05].mean(0)
		# the nose drag brace holds together through the stroke (layout.gear
		# legs nose actuator): the rod's eye on the web's pin, carried by the
		# post as a rigid body from gear down; the rod's inner end in the
		# cylinder by the overlap (layout.motion braces) and 3 in or more short
		# of the cylinder's pin; the cylinder's pin fixed
		act = F["layout"]["gear"]["legs"]["nose"]["actuator"]
		web = np.array(F["layout"]["gear"]["legs"]["nose"]["brace"][:2] + [0.0])
		index = jet.model.index
		def frames(d):
			w = jet.model.worlds(verify.pose(jet.joints, {"gear": d}))
			return {k: w[index[k]] for k in ("gear_nose_strut", "gear_nose_brace", "gear_nose_brace_rod")}
		down_ = frames(1.0)
		lug = np.linalg.inv(down_["gear_nose_strut"]) @ np.append(FRAME.model(web), 1.0)
		off, moved, overlap, short = 0.0, 0.0, math.inf, math.inf
		for d in np.linspace(0, 1, 81):
			w = frames(d)
			pin_d = FRAME.source((w["gear_nose_strut"] @ lug)[:3][None])[0]
			cylinder_pin, eye = (FRAME.source(w[k][:3, 3][None])[0] for k in ("gear_nose_brace", "gear_nose_brace_rod"))
			off = max(off, float(np.linalg.norm(eye - pin_d)))
			moved = max(moved, float(np.linalg.norm(cylinder_pin - np.array(act["pin"] + [0.0]))))
			u = (eye - cylinder_pin) / np.linalg.norm(eye - cylinder_pin)
			rod = jet.model.parts(verify.pose(jet.joints, {"gear": d}), materials=("chrome",)).get("gear_nose_brace_rod")
			if rod is None:
				raise KeyError("no chrome nose drag brace rod")
			inner = float(((FRAME.source(rod.reshape(-1, 3)) - cylinder_pin) @ u).min())
			overlap = min(overlap, act["cylinder"] - inner)
			short = min(short, inner)
		yield result("layout.motion", "nose drag brace's rod eye off the web's pin, its most", 0.0, off, 0.05)
		yield result("layout.motion", "nose drag brace's cylinder pin moving, its most", 0.0, moved, 0.05)
		yield result("layout.motion", "nose drag brace's rod in its cylinder at full stretch", m["braces"]["overlap"], overlap, 0.25)
		yield result("layout.motion", "nose drag brace's rod's inner end short of 3 in from the cylinder's pin, its most", 0.0, max(0.0, 3.0 - short), 0.0)
		# each main leg's side brace keeps its foot on the bolt, and its
		# connecting link its end on the bell crank's pin, through the stroke:
		# each pin where it lies gear down (the facts' bolt, and the link's
		# line at the crank's waterline, layout.motion braces connecting),
		# carried by the node of each member that shares it, at steps fine
		# enough to see the keys' spans (the side brace breaking from straight
		# turns fastest just after the gear starts up)
		legs_ = F["layout"]["gear"]["legs"]["main"]
		connecting = F["layout"]["motion"]["braces"]["value"]["connecting"]
		for side, sign in (("left", -1), ("right", 1)):
			bolt = np.array(legs_["brace"][1], float) * [1, 1, sign]
			through_, direction_ = (np.array(legs_["link"][k], float) * [1, 1, sign] for k in ("through", "direction"))
			crank_pin = through_ + direction_ * ((connecting["crank"] - through_[1]) / direction_[1])
			members = {"foot": (f"gear_{side}_strut", f"gear_{side}_brace_fittings", bolt), "end": (f"gear_{side}_crank", f"gear_{side}_link", crank_pin)}
			down_w = jet.model.worlds(verify.pose(jet.joints, {"gear": 1.0}))
			homes = {k: [np.linalg.inv(down_w[index[a]]) @ np.append(FRAME.model(q[None])[0], 1.0) for a in (a, b)] for k, (a, b, q) in members.items()}
			off_ = {"foot": 0.0, "end": 0.0}
			for d in np.linspace(0, 1, 81):
				w = jet.model.worlds(verify.pose(jet.joints, {"gear": float(d)}))
				for k, (a, b, _) in members.items():
					pa, pb = (FRAME.source((w[index[n]] @ h)[:3][None])[0] for n, h in zip((a, b), homes[k]))
					off_[k] = max(off_[k], float(np.linalg.norm(pa - pb)))
			foot_off, end_off = off_["foot"], off_["end"]
			yield result("layout.motion", f"{side} main side brace's foot off its bolt through the stroke, its most", 0.0, foot_off, 0.05, "in")
			# its fittings (layout.motion braces side fitting), gear down, about
			# the fork's pin, which the universal joint at the foot holds square
			# to the brace and to the foot's bolt (layout.motion braces side
			# foot): the fork's eye round the pin, its reach up the brace to the
			# tube, and a cheek's thickness
			fit_ = F["layout"]["motion"]["braces"]["value"]["side"]["fitting"]
			# the lower half's axis from its knee, the node's own origin, to
			# the bolt its tube ends on: its mesh's ends would carry the knee's
			# boss, which tilts a fitted axis
			foot, knee = bolt, FRAME.source(down_w[index[f"gear_{side}_brace"]][:3, 3])
			q = jet.points([f"gear_{side}_brace_fittings"], {"gear": 1})
			footbolt = np.array(F["layout"]["motion"]["braces"]["value"]["side"]["foot"]["bolt"], float) * [1, 1, sign]
			footbolt /= np.linalg.norm(footbolt)
			turn = np.cross(footbolt, knee - foot)
			turn /= np.linalg.norm(turn)
			up = (knee - foot) - turn * ((knee - foot) @ turn)
			up /= np.linalg.norm(up)
			rel = q - foot
			x, z = rel @ up, rel @ turn
			plane = np.linalg.norm(rel - np.outer(z, turn), axis=1)
			near = np.linalg.norm(rel, axis=1) < 8.0
			beyond = near & (x < -0.2)
			yield result("layout.motion", f"{side} main side brace's fork's eye round its bolt", fit_["eye"], 2 * float(plane[beyond].max()) if beyond.any() else 0.0, 0.1)
			cheek = near & (plane > fit_["eye"] / 2 - 0.15) & (x < fit_["length"] - 1.1) & (z > 0.6)
			# up the brace to where its yoke, as wide as the cheeks, begins to
			# narrow into the tube
			wide = near & (np.abs(z) > 0.9 * z[cheek].max()) if cheek.any() else near & False
			yield result("layout.motion", f"{side} main side brace's fork up the brace from its bolt", fit_["length"], float(x[wide].max()) if wide.any() else 0.0, 0.15)
			yield result("layout.motion", f"{side} main side brace's fork's cheek", fit_["cheek"], float(z[cheek].max() - z[cheek].min()) if cheek.any() else 0.0, 0.05)
			# and through the stroke: the pin's hollow end's bore, a disc square to
			# the pin, against the foot's bolt as the post carries it
			worst = 0.0
			worlds_down = jet.model.worlds(verify.pose(jet.joints, {"gear": 1}))[jet.model.index[f"gear_{side}_strut"]][:3, :3]
			for g in (1.0, 0.75, 0.5, 0.25, 0.0):
				bore = jet.model.parts(verify.pose(jet.joints, {"gear": g}), materials=("hub",)).get(f"gear_{side}_brace_fittings")
				if bore is None:
					raise KeyError(f"no bore in the {side} side brace's fork's pin")
				disc = FRAME.source(bore.reshape(-1, 3))
				axis_ = np.linalg.svd(disc - disc.mean(0), full_matrices=False)[2][2]
				turned_ = jet.model.worlds(verify.pose(jet.joints, {"gear": g}))[jet.model.index[f"gear_{side}_strut"]][:3, :3] @ worlds_down.T
				zero = FRAME.model(np.zeros((1, 3)))[0]
				carried = FRAME.source(np.array([zero + turned_ @ (FRAME.model(np.array([footbolt]))[0] - zero)]))[0] - FRAME.source(np.array([zero]))[0]
				carried /= np.linalg.norm(carried)
				worst = max(worst, abs(90.0 - math.degrees(math.acos(min(1.0, abs(float(axis_ @ carried)))))))
			yield result("layout.motion", f"{side} main side brace's fork's pin off square to the foot's bolt through the stroke, its most", 0.0, worst, 1.0, "deg")
			# the foot's clevis under the fork (layout.motion braces side foot):
			# the casting's metal down the bolt through the fork's middle, by how
			# far down it and how far off it, past the bolt's boss between the
			# cheeks (within 1.8 in of the fork's middle): each lug a plate wider
			# than the spool, the spool between them, the nut past the bolt's
			# thread under the lower lug, and the bolt's end beyond the nut
			ft = F["layout"]["motion"]["braces"]["value"]["side"]["foot"]
			down_ = np.array(ft["bolt"], float) * [1, 1, sign]
			down_ /= np.linalg.norm(down_)
			metal_ = np.unique(jet.points([f"gear_{side}_casting"], {"gear": 1}), axis=0) - bolt
			t = metal_ @ down_
			r = np.linalg.norm(metal_ - np.outer(t, down_), axis=1)
			past = np.linalg.norm(metal_, axis=1) > 1.8
			spool_ = ft["spool"] / 2
			(l0, l1), (m0, m1) = ft["lugs"]
			across, n0, n1 = ft["nut"]
			for label, (top_, bottom_), low, high in (("upper", ft["lugs"][0], 0.9, (l1 + m0) / 2), ("lower", ft["lugs"][1], (l1 + m0) / 2, n0 - 0.05)):
				plate = past & (r > spool_ + 0.05) & (r < spool_ + 0.35) & (t > low) & (t < high)
				yield result("layout.motion", f"{side} main side brace's foot's {label} lug's top down the bolt", top_, float(t[plate].min()) if plate.any() else 0.0, 0.1)
				yield result("layout.motion", f"{side} main side brace's foot's {label} lug's bottom down the bolt", bottom_, float(t[plate].max()) if plate.any() else 0.0, 0.1)
			spool_q = np.unique(jet.points([f"gear_{side}_spool"], {"gear": 1}), axis=0) - bolt
			ts, rs = spool_q @ down_, np.linalg.norm(spool_q - np.outer(spool_q @ down_, down_), axis=1)
			between = (ts > l0 - 0.05) & (ts < m0 + 0.05) & (rs > spool_ - 0.3) & (rs < spool_ + 0.1)
			yield result("layout.motion", f"{side} main side brace's foot's spool across", ft["spool"], 2 * float(rs[between].max()) if between.any() else 0.0, 0.1)
			yield result("layout.motion", f"{side} main side brace's foot's spool down to the lower lug", m0, float(ts.max()), 0.1)
			nut_ = (t > n0 - 0.05) & (t < n1 + 0.05) & (r > spool_ - 0.4 + 0.05) & (r < 3.0)
			yield result("layout.motion", f"{side} main side brace's foot's nut across its flats", across, 2 * float(r[nut_].max()) * math.cos(math.pi / 12) if nut_.any() else 0.0, 0.1)
			yield result("layout.motion", f"{side} main side brace's foot's nut's top down the bolt", n0, float(t[nut_].min()) if nut_.any() else 0.0, 0.1)
			yield result("layout.motion", f"{side} main side brace's foot's nut's bottom down the bolt", n1, float(t[nut_].max()) if nut_.any() else 0.0, 0.1)
			tail = (t > n1 + 0.05) & (r < 3.0)
			yield result("layout.motion", f"{side} main side brace's foot's end down the bolt", ft["end"][1], float(t[tail].max()) if tail.any() else 0.0, 0.1)
			yield result("layout.motion", f"{side} main side brace's foot's end across", ft["end"][0], 2 * float(r[tail].max()) if tail.any() else 0.0, 0.1)
			# the bolt and the bell crank's boss each on the post's own metal,
			# gear down: the nearest vertex of the post or its casting to each,
			# within the radius of the arm's pivot boss (2 in) and a half inch
			# the crank's boss is at its own hinge
			boss = FRAME.source(jet.model.worlds(verify.pose(jet.joints, {"gear": 1}))[jet.model.index[f"gear_{side}_crank"]][:3, 3][None])[0]
			metal = jet.points([f"gear_{side}_strut", f"gear_{side}_casting"], {"gear": 1})
			# and the metal unbroken from each back to the post: the post's
			# axis through its sections, the pivot boss's along BL through the
			# arm's pivot; cuts square to the way back, at steps along it, each
			# crossing metal within 2 in of the way
			rings = [jet.cut([f"gear_{side}_strut"], [0, w, 0], [0, 1, 0], {"gear": 1}) for w in (64.0, 72.0)]
			a, u = rings[0].mean(0), rings[1].mean(0) - rings[0].mean(0)
			u = u / np.linalg.norm(u)
			pivot = np.array(legs_["pivot"], float) * [1, 1, sign]
			for label, q, home in (("side brace's bolt", bolt, a + u * ((bolt - a) @ u)),
					("bell crank's boss", boss, np.array([pivot[0], pivot[1], boss[2]]))):
				gap = float(np.min(np.linalg.norm(metal - q, axis=1)))
				yield result("layout.motion", f"{side} main {label} off the post's metal, gear down", 0.0, gap, 2.5, "in")
				way = (q - home) / np.linalg.norm(q - home)
				broken = 0
				for f in np.linspace(0.15, 0.85, 8):
					at_ = home + (q - home) * f
					cross = jet.cut([f"gear_{side}_strut", f"gear_{side}_casting"], at_, way, {"gear": 1})
					broken += not len(cross) or float(np.min(np.linalg.norm(cross - at_, axis=1))) > 2.0
				yield result("layout.motion", f"{side} main {label}'s way back to the post, its steps crossing no metal", 0.0, broken, 0, "steps")
			yield result("layout.motion", f"{side} main connecting link's end off the bell crank's pin through the stroke, its most", 0.0, end_off, 0.05, "in")

	yield from guard("layout.motion", "mechanisms' strokes", motion)

	# The speedbrake open (layout.speedbrake open): where the photos put it
	def speedbrake_open():
		sb = F["layout"]["speedbrake"]
		brake = jet.points(["speedbrake"])
		# its aft corners where the photos put them (layout.speedbrake open):
		# each the outer face's corner at rest, carried by the panel
		i = jet.model.index["speedbrake"]
		carry = jet.model.worlds(verify.pose(jet.joints, {"speedbrake": 1}))[i] @ np.linalg.inv(jet.model.rest[i])
		for side, sign in (("left", -1), ("right", 1)):
			mine = brake[np.sign(brake[:, 2]) == sign]
			corner = mine[np.argmax(mine[:, 0] + sign * mine[:, 2] + 0.01 * mine[:, 1])]
			out = FRAME.source((carry @ np.append(FRAME.model(corner[None])[0], 1.0))[:3][None])[0]
			yield result("layout.speedbrake", f"speedbrake open: its {side} aft corner off the photos'", 0.0, float(np.linalg.norm(out - np.array(sb["open"]["aft"]) * [1, 1, sign])), 1.0)
		# its actuator open standing where the photos put the narrow member under
		# it: its axis's station at the photos' two waterlines, and its width
		i = jet.model.index["speedbrake_actuator"]
		w = jet.model.worlds(verify.pose(jet.joints, {"speedbrake": 1}))[i]
		foot = FRAME.source(w[:3, 3][None])[0]
		tube = jet.points(["speedbrake_actuator"], {"speedbrake": 1})
		ahead = np.linalg.svd(tube - tube.mean(0), full_matrices=False)[2][0]
		ahead = ahead * np.sign(ahead[1])
		for station, waterline in sb["open"]["strut"]:
			yield result("layout.speedbrake", f"speedbrake open: its actuator's axis at WL {waterline:g}", station, foot[0] + (waterline - foot[1]) * ahead[0] / ahead[1], 1.5, "FS in")
		across = np.linalg.norm((tube - foot) - np.outer((tube - foot) @ ahead, ahead), axis=1)
		yield result("layout.speedbrake", "speedbrake's actuator across", sb["mechanism"]["actuator"]["diameters"][0], 2 * float(np.median(across[across > 1.5])), 0.1)

	yield from guard("layout.speedbrake", "speedbrake open", speedbrake_open)

	# The speedbrake's actuator holds together through the stroke (layout.speedbrake
	# mechanism): its eye on the lug's pin under the panel, the pin where the
	# facts put it at rest (its station, the depth under the panel's inner face,
	# a tenth under the closed skin), carried by the lug's node and by the
	# actuator's last stage at steps finer than their keys; and each stage
	# still in the one below it by the overlap at full stretch
	def speedbrake():
		act = F["layout"]["speedbrake"]["mechanism"]["actuator"]
		index = jet.model.index
		station, depth = act["lug"]
		skin = first_hit(jet.points(["fuselage"]).reshape(-1, 3, 3), np.array([station, 300.0, 0.0]), np.array([0.0, -1.0, 0.0]))
		if skin is None:
			raise KeyError("no skin over the speedbrake's lug")
		pin = FRAME.model(np.array([[station, 300.0 - skin - 0.1 - depth, 0.0]]))[0]
		# the stages in the order each rides the one before
		stages, parent = [], index["speedbrake_actuator"]
		while True:
			child = [c for c in jet.model.nodes[parent]["children"] if jet.model.nodes[c]["name"].startswith("speedbrake_actuator_")]
			if not child:
				break
			parent = child[0]
			stages.append(jet.model.nodes[parent]["name"])
		if len(stages) != act["stages"]:
			raise KeyError(f"{len(stages)} speedbrake actuator stages")
		off = pinned(jet, pin, ["speedbrake_lug", stages[-1]], lambda d: {"speedbrake": d})
		yield result("layout.motion", "speedbrake actuator's eye off its lug's pin through the stroke, its most", 0.0, off, 0.05)
		w = jet.model.worlds(verify.pose(jet.joints, {"speedbrake": 1}))
		foot = FRAME.source(w[index["speedbrake_actuator"]][:3, 3][None])[0]
		ends = {}
		for n in ["speedbrake_actuator"] + stages:
			tube = jet.model.parts(verify.pose(jet.joints, {"speedbrake": 1}))[n]
			ends[n] = FRAME.source(tube.reshape(-1, 3))
		ahead = np.linalg.svd(ends["speedbrake_actuator"] - ends["speedbrake_actuator"].mean(0), full_matrices=False)[2][0]
		ahead = ahead * np.sign(ahead[1])
		for outer, inner in zip(["speedbrake_actuator"] + stages, stages):
			overlap = float(((ends[outer] - foot) @ ahead).max() - ((ends[inner] - foot) @ ahead).min())
			yield result("layout.motion", f"{inner} in {outer} at full stretch, short of the overlap", 0.0, max(0.0, act["overlap"] - overlap), 0.0)

	yield from guard("layout.motion", "speedbrake's actuator", speedbrake)

	# Wells (layout.wells): under each closed door the skin is open, and the
	# well behind the opening, closed by its doors and the skin round it,
	# holds its parts at rest, stands inside the airframe, and holds no other
	# part
	def wells():
		opened = jet.opened()
		# (the gap behind the long nose door, which nothing closes, as closed)
		hull = np.concatenate([jet.points(HULL), FRAME.source(lid(jet).reshape(-1, 3))]).reshape(-1, 3, 3)
		rest = jet.parts()
		for well, (doors, members) in WELLS.items():
			box = jet.tris([f"well_{well}"])
			plug = jet.plugs(doors)
			if not len(plug):
				raise KeyError(f"no closed face on {doors}")
			if well == "nose":
				# and the gap its doors leave, as if closed: no skin left in it
				# either, and what stands over it is inside the well
				plug = np.concatenate([plug, lid(jet)])
			# no skin left where the doors close: points on the skin the doors
			# were cut from, more than 0.15 in in from any door's outline (where
			# the cut's slivers lie), with the skin as built on them
			edge = FRAME.source(np.concatenate([outline(jet, d) for d in doors]))
			middle = FRAME.source(plug.mean(1))
			middle = middle[np.array([np.linalg.norm(edge - m, axis=1).min() for m in middle]) > 0.15]
			lo, hi = plug.reshape(-1, 3).min(0) - 0.02, plug.reshape(-1, 3).max(0) + 0.02
			near = FRAME.source(opened[((opened.max(1) >= lo) & (opened.min(1) <= hi)).all(1)].reshape(-1, 3)).reshape(-1, 3, 3)
			left = int((closest(middle, near) < 0.01).sum()) if len(near) and len(middle) else 0
			yield result("layout.wells", f"{well}'s closed face with skin on it, points more than 0.15 in from its outline", 0, left, 0, "points")
			# no door closing on another (two cut from one band of skin)
			yield result("layout.wells", f"{well}'s doors closing on one another, points more than 0.15 in from their outlines", 0, stacked(jet, doors), 0, "points")
			# its faces turned into the well: those square to the opening facing
			# out through it, as its doors' outer faces do (the bake shades a face
			# from the side it faces: turned away, the well bakes black); but the
			# ledge the probe's runs in under the skin beside its opening
			# (layout.wells inboard), which the opening does not lie over and
			# another of its faces lies under, faces in, away from it
			out = sum(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]).sum(0) for t in (jet.faces(d) for d in doors))
			out = out / np.linalg.norm(out)
			n = np.cross(box[:, 1] - box[:, 0], box[:, 2] - box[:, 0])
			area = np.linalg.norm(n, axis=1)
			facing = (n / np.maximum(area, 1e-12)[:, None]) @ out
			square = np.abs(facing) > 0.5
			middles = box.mean(1)
			roofed = (hits(plug, middles, out)[0] < 0) & (hits(box, middles - out * (0.05 * FRAME.unit), -out)[0] >= 0) & ("inboard" in F["layout"]["wells"].get(well, {}))
			turned = float(area[square & ((facing < 0) != roofed)].sum() / area[square].sum()) if square.any() else 1.0
			yield result("layout.wells", f"well_{well}'s faces square to its opening turned away from it, of their area", 0, round(turned, 3), 0, "share")
			# the space the well, its closed doors and the skin round its opening
			# close: every skin face reaching into the well's bounds (one whose
			# middle lies just outside them, where a wall's foot meets the skin,
			# would leave a gap under the wall)
			lo, hi = box.reshape(-1, 3).min(0) - 0.3 * FRAME.unit, box.reshape(-1, 3).max(0) + 0.3 * FRAME.unit
			# and the parts standing on that skin within 3 in of the well, where
			# the hidden faces under them are gone (HULL's: the cheek box and
			# the LAU-116's fairing over the main bays)
			reach = 3.0 * FRAME.unit
			cover = jet.tris([n for n in HULL[HULL.index("fairings_left"):] if n in jet.parts()])
			cover = cover[((cover.max(1) >= lo - reach) & (cover.min(1) <= hi + reach)).all(1)]
			cavity = FRAME.source(np.concatenate([box, plug, opened[((opened.max(1) >= lo) & (opened.min(1) <= hi)).all(1)], cover]).reshape(-1, 3)).reshape(-1, 3, 3)
			for m in members:
				corners = np.unique(jet.points([m]), axis=0)
				corners = corners[escaped(corners, cavity)]
				# the main legs stand up through their bay's roof into the
				# inlet duct (layout.inlet duct over), out of sight: a corner
				# that the most they may stands inside once lowered is counted
				# there, by the depth
				if well.startswith("main") and len(corners):
					for down in np.arange(0.5, F["layout"]["inlet"]["duct"]["over"] + 3.01, 0.5):
						corners = corners[escaped(corners - np.array([0.0, down, 0.0]), cavity)]
						if not len(corners):
							break
				yield result("layout.wells", f"{m}'s corners outside the {well} well at rest", 0, len(corners), 0, "corners")
			# four points over each face, its middle and halfway from it to each
			# corner, a few hundredths off it so that none lies on the plane of
			# an opening's edge; one an axis ray finds outside is judged again by
			# its crossings along oblique rays, since an axis ray can run down a
			# seam where an opening's rim meets its closed face, and passed if it
			# lies on the skin, where a well's rim stands
			t = FRAME.source(box.reshape(-1, 3)).reshape(-1, 3, 3)
			middle = t.mean(1)
			spots = np.concatenate([middle[:, None, :], (middle[:, None, :] + t) / 2], 1) + np.array([0.013, 0.007, 0.011])
			flat = spots.reshape(-1, 3)
			out = np.zeros(len(flat), bool)
			out[~enclosed(flat, hull)] = True
			out[out] = [not crossed(p, hull) for p in flat[out]]
			if out.any():
				skin = FRAME.source(jet.tris(["fuselage"]).reshape(-1, 3)).reshape(-1, 3, 3)
				out[out] = closest(flat[out], skin) > 0.02
			yield result("layout.wells", f"well_{well}'s faces reaching outside the airframe", 0, int(out.reshape(-1, 4).any(1).sum()), 0, "faces")
			# its white UNDER inside the skin, the band from its feet on the
			# skin to there in the paint: white laid on the skin, a foot's
			# straight run between stations passed in and out of the skin's
			# facets, and showed through in dashes
			white = jet.model.parts(verify.pose(jet.joints, {}), materials=("white",)).get(f"well_{well}")
			if white is not None:
				corners = np.unique(FRAME.source(white.reshape(-1, 3)), axis=0)
				skin = FRAME.source(jet.tris(["fuselage"]).reshape(-1, 3)).reshape(-1, 3, 3)
				skin = skin[((skin.max(1) >= corners.min(0) - 1) & (skin.min(1) <= corners.max(0) + 1)).all(1)]
				yield result("layout.wells", f"well_{well}'s white corners' nearest to the skin", UNDER, float(closest(corners, skin).min()), 0.03, "in")
			# its feet UNDER/2 inside the skin, as a door's edge band is split:
			# feet on the skin, their runs between stations level with it or
			# standing out of the tunnel's hollow between the nacelles, drew
			# through it in dots. Read as how far its nearest corner falls
			# short of that: in the hollow a foot laid along one face's normal
			# comes nearer the next face (0.04 in), and the probe's well stands
			# deeper (0.08)
			corners = np.unique(jet.points([f"well_{well}"]), axis=0)
			skin = FRAME.source(jet.tris(["fuselage"]).reshape(-1, 3)).reshape(-1, 3, 3)
			skin = skin[((skin.max(1) >= corners.min(0) - 1) & (skin.min(1) <= corners.max(0) + 1)).all(1)]
			yield result("layout.wells", f"well_{well}'s nearest corner to the skin, short of half the inner depth", 0.0, max(0.0, UNDER / 2 - float(closest(corners, skin).min())), 0.015, "in")
			# no other part inside it: each part near it at rest, but its own,
			# what its doors carry (the aerial on the nose door's outside, whose
			# hook reaches in), the skin's and the launch bar (a fault of its own)
			own = set(members) | set(doors) | carried(jet.model, doors) | set(HULL) | {f"well_{well}", "launch_bar"}
			blo, bhi = FRAME.source(lo), FRAME.source(hi)
			blo, bhi = np.minimum(blo, bhi), np.maximum(blo, bhi)
			inside = []
			for name, tris in rest.items():
				if name in own or name.startswith("well_"):
					continue
				p = np.unique(FRAME.source(tris.reshape(-1, 3)), axis=0)
				p = p[((p >= blo) & (p <= bhi)).all(1)]
				if len(p) and enclosed(p, cavity).any():
					inside.append(name)
			yield result("layout.wells", f"other parts inside the {well} well at rest{': ' + ', '.join(sorted(inside)) if inside else ''}", 0, len(inside), 0, "parts")

	yield from guard("layout.wells", "wells", wells)
	yield from guard("layout.lights", "lenses", lambda: lenses(jet))
	yield from guard("layout.glass", "glass", lambda: glass(jet))
	yield from guard("layout.glass", "lining", lambda: lining(jet))

	def tail():
		missed, looked = tailed(jet)
		yield result("layout.glass", f"sights through the tail of the canopy's glass past everything it carries, of {looked}", 0, missed, 0, "sights")
	yield from guard("layout.glass", "the canopy's tail", tail)

	for drive, steps in SWEPT.items():
		for variant in HELD.get(drive, [("", {})]):
			yield from guard("layout.motion", f"clearance through the {drive}'s stroke{variant[0]}", lambda drive=drive, steps=steps, variant=variant: clearance(jet, drive, steps, variant))
	for leg in TRAP:
		yield from guard("layout.gear", f"{leg} leg pushed in past standing", lambda leg=leg: pressed(jet, leg))

	# The paint, on a painted build (a draft carries no atlas: main() says so)
	image = atlas(jet.path)
	if image is None:
		return
	# every material the jet's faces wear takes its base colour from a
	# texture, but the special ones (the user, 2026-11-20, #83: a part
	# without one reads as plastic): glass, the lights, the burner and the
	# displays
	for name, textured in materials_textured(jet.path):
		if name not in UNTEXTURED:
			yield result("paint.textured", f"{name}'s base colour from a texture", 1, int(textured), 0, "")

	def paint():
		tris, uvs = jet.textured()
		size = image.shape[0]
		# no texel lies under two painted faces: islands laid over each other
		# let the bake write one over the other (the LEX's root over the warning
		# box's corner, while its island took in faces turned away from it; 225
		# texels where smart_project folded faces over others)
		count = coverage(uvs, size)
		yield result("paint.overlap", "atlas texels two painted faces both lie on", 0, int((count >= 2).sum()), 0, "texels")
		# the LEX top beside each fence as light as the LEX a few inches off:
		# the bake's occlusion took it to 0.84 of the skin beyond at a fence's
		# foot, fading over 8 in (build.py unshade()), where the photos show
		# the paint even right up to the fence (dvids7487368). Read from above
		# along the fence's middle, 1.5 in inboard of its foot and 1.5 in
		# outboard of its leaning top, against the LEX 4 in further out (both
		# within build.py's THIN_NEAR, where a fitting's share is taken off
		# wholly: further off, the LEX darkens toward the fuselage's side by
		# its own occlusion). No row holds the easing out to THIN_REACH: lifted
		# wholly to a fixed reach, the LEX stepped about 2% once soften() had
		# spread it, two levels of the 8-bit atlas, which neither a first nor
		# a second difference told from the fuselage's own gradient. Each read
		# less the wear the photos put there (laid())
		fence, top = FACTS["lex"]["fence"]["value"], FACTS["layout"]["lex"]["fence"]
		lex, lex_uvs = jet.textured(names=["lex_left", "lex_right"])
		stations = np.arange(fence["leading"] + 6, fence["trailing"] - 6, 1.0)
		outer = max(abs(top["front"][2]), abs(top["aft"][2]))

		def lex_paint(buttline):
			points = np.c_[stations, np.full(len(stations), 200.0), np.full(len(stations), buttline)]
			values, faces, at = paint_at(lex, lex_uvs, image, points, np.array([0.0, -1.0, 0.0]), np.ones(len(lex), bool))
			met = faces >= 0
			if met.mean() < 0.5:
				raise ValueError(f"the LEX's paint: rays at BL {buttline:g} missed the LEX")
			facing = np.cross(lex[faces[met], 1] - lex[faces[met], 0], lex[faces[met], 2] - lex[faces[met], 0])
			facing *= (np.sign(facing[:, 1]) / np.linalg.norm(facing, axis=1))[:, None]
			return float(np.median(values[met] / laid(jet, at[met], facing)))
		for sign, name in ((-1, "left"), (1, "right")):
			for label, near, far in (("1.5 in inboard of its foot", fence["buttline"] - 1.5, fence["buttline"] - 5.5),
					("1.5 in outboard of its top", outer + 1.5, outer + 5.5)):
				yield result("paint.fittings", f"{name} LEX fence: the LEX {label} against it 4 in further out", 1.0,
					lex_paint(sign * near) / lex_paint(sign * far), 0.03, "ratio")
		normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
		area = np.linalg.norm(normals, axis=1)
		normals = normals / np.maximum(area, 1e-12)[:, None]
		facing = outward(tris)
		e1, e2 = uvs[:, 1] - uvs[:, 0], uvs[:, 2] - uvs[:, 0]
		texel = np.sqrt(area / 2 / np.maximum(np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) / 2 * size * size, 1e-12))
		centres = tris.mean(1)

		def read(points, normal, near):
			# the atlas's brightness where each point, moved out along the normal
			# and cast back, meets the near triangles; NaN for a miss
			k, bary = hits(tris[near], points + 2.0 * normal, -normal)
			out = np.full(len(points), np.nan)
			hit = k >= 0
			if hit.any():
				i = np.where(near)[0][k[hit]]
				u, v = bary[hit].T
				uv = uvs[i, 0] * (1 - u - v)[:, None] + uvs[i, 1] * u[:, None] + uvs[i, 2] * v[:, None]
				out[hit] = sample(image, uv)
			return out

		# each stencil drawn on skin dense enough for its lettering (each
		# stencil's own island), and whole: its ink just inside its edges dark
		# against the paint beside it (a plane leaning off the skin left the
		# warning box's top and bottom undrawn)
		for key, spec in F["layout"]["stencils"].items():
			if not isinstance(spec, dict):
				continue
			(fs, wl), (length, height) = spec["at"], spec["size"]
			for side in (1, -1):
				name = "right" if side > 0 else "left"
				box = (np.abs(centres[:, 0] - fs) < length / 2) & (np.abs(centres[:, 1] - wl) < height / 2) & (centres[:, 2] * side > 0)
				if not box.any():
					raise KeyError(f"no painted skin under the {key} stencil, {name}")
				outer = box & (centres[:, 2] * side > (centres[box, 2] * side).max() - 2.0)
				yield result("layout.stencils", f"{key} stencil's skin, {name}: its coarsest texel", 0.0, float(texel[outer].max()), 0.15)
				k, bary = hits(tris, np.array([[fs, wl, side * 80.0]]), np.array([0.0, 0.0, -side]))
				if k[0] < 0:
					raise KeyError(f"no skin at the {key} stencil's middle, {name}")
				centre = tris[k[0], 0] + (tris[k[0], 1] - tris[k[0], 0]) * bary[0, 0] + (tris[k[0], 2] - tris[k[0], 0]) * bary[0, 1]
				normal = normals[k[0]] * np.sign(normals[k[0], 2] * side)
				up = np.array([0.0, 1.0, 0.0]) - normal * normal[1]
				up /= np.linalg.norm(up)
				across = np.cross(normal, up)   # source axes are left-handed: it reads left to right seen from outside
				drawn = finishing().traced(spec["outlines"], spec["words"], lambda p: p, MARKING, margin=0.0)
				ring = np.array(spec["outlines"][0][0], float)
				inset = 0.2
				inner, outside = [], []
				for a, b in zip(ring, np.roll(ring, -1, 0)):
					inward = ring.mean(0) - (a + b) / 2
					inward -= (b - a) * (inward @ (b - a)) / ((b - a) @ (b - a))
					inward /= np.linalg.norm(inward)
					for f in np.linspace(0.05, 0.95, 24):
						q = a + (b - a) * f
						# clear of the lettering that runs along the triangle's edges
						x, y = int((q + inward * inset)[0] * MARKING + drawn.shape[1] / 2), int(drawn.shape[0] / 2 - (q + inward * inset)[1] * MARKING)
						if drawn[max(0, y - 4):y + 5, max(0, x - 4):x + 5].min() > 0.99:
							inner.append(q + inward * inset)
						outside.append(q - inward * 1.0)
				near = (np.abs(centres - centre) < max(length, height)).all(1)
				place = lambda qs: centre + np.array(qs)[:, :1] * across + np.array(qs)[:, 1:] * up
				ink, paint_ = read(place(inner), normal, near), read(place(outside), normal, near)
				ok = np.isfinite(ink)
				if not ok.any() or not np.isfinite(paint_).any():
					raise ValueError(f"the {key} stencil's edges are off the painted skin, {name}")
				dark = float(np.mean(ink[ok] < 0.75 * np.nanmedian(paint_)))
				yield result("layout.stencils", f"{key} stencil's edges inked, {name}: their share", 1.0, dark, 0.05, "share")
				# and its words: the paint across it against its ink drawn there,
				# blurred by about a texel
				# (and no fastener's head over them: a placard is a decal on the
				# skin, its lettering once read as rows of heads)
				heads = np.concatenate([np.array(row["points"], float) for row in F["layout"].get("fasteners", {}).get("rows", [])] or [np.zeros((0, 3))])
				over = (np.abs((heads - centre) @ across) < length / 2) & (np.abs((heads - centre) @ up) < height / 2) & (heads[:, 2] * side > 0)
				yield result("layout.stencils", f"{key} stencil's fasteners drawn over it, {name}", 0, int(over.sum()), 0, "")
				from PIL import Image, ImageFilter
				soft = np.asarray(Image.fromarray((drawn * 255).round().astype(np.uint8)).filter(ImageFilter.GaussianBlur(BLUR * MARKING)), float) / 255
				gx, gy = (v.ravel() for v in np.meshgrid(np.arange(0.1 - length / 2, length / 2, 0.15), np.arange(0.1 - height / 2, height / 2, 0.15)))
				values, inked = read(place(np.c_[gx, gy]), normal, near), sample(soft, np.c_[gx / length + 0.5, 0.5 - gy / height])
				met = np.isfinite(values)
				yield result("layout.stencils", f"{key} stencil's paint against its ink drawn there, {name} ({met.sum()} points): their correlation", 1.0, -float(np.corrcoef(values[met], inked[met])[0, 1]), 0.3, "share")

		# the panel lines read along their whole length: each half inch of a line
		# darker than the skin an inch either side (a line narrower than two
		# texels, each texel wholly on it or off it by its centre, broke into dots)
		p = F["layout"]["panels"]
		every_line = [np.array(l, float) for l in p["lines"] + p["mirrored"]] + [np.array(l, float) * [1, 1, -1] for l in p["mirrored"]] + [np.array(l, float) for l in p.get("joints", [])]
		for station in p.get("rings", []):
			segments = verify.cut(tris, [station, 100, 0], [1, 0, 0])
			if not len(segments):
				raise KeyError(f"no painted skin at the ring at FS {station}")
			every_line += [s for s in segments]
		# the lines cast by hand and the rings, then those marked in the photos
		# (layout.panels cast) and their mirror images, each set on its own
		marked = [np.array(c["points"], float) for c in p.get("cast", [])] + [np.array(c["points"], float) * [1, 1, -1] for c in p.get("cast", []) if c.get("mirror")]
		decals = [marking_laid(key, spec, place, tris, normals) for key, spec in F["layout"]["markings"].items() if isinstance(spec, dict) and "places" in spec for place in spec["places"]]
		for kind, chosen_lines in (("cast by hand", every_line), ("marked in the photos", marked)):
			if not chosen_lines:
				continue
			gaps, total, hidden = 0, 0, []
			for line in chosen_lines:
				points = np.concatenate([np.linspace(q, r, max(2, int(np.ceil(np.linalg.norm(r - q) / 0.5)) + 1))[:-1] for q, r in zip(line, line[1:])] + [line[-1:]])
				if len(points) < 3:
					continue
				low, high = points.min(0) - 3, points.max(0) + 3
				near = ((tris.min(1) <= high) & (tris.max(1) >= low)).all(1)
				if not near.any():
					raise KeyError("no painted skin near a panel line")
				seen, contrast = np.zeros(len(points) - 2), np.full(len(points) - 2, np.nan)
				for i in range(1, len(points) - 1):
					q = points[i]
					j = face(q, tris, near)
					n = normals[j]
					along = points[i + 1] - points[i - 1]
					beside = np.cross(n, along)
					if np.linalg.norm(beside) < 1e-9:
						continue
					beside /= np.linalg.norm(beside)
					# read from outside, where the line is seen (read from inside,
					# the fin root's fillet line along the fairing's foot was read
					# on the skin under the fairing, which only the bake's buried
					# texels darkened)
					seen[i - 1] = photographed(q[None], facing[j][None])[1][0]
					if seen[i - 1] > 0.05:
						continue   # the photos' own lines are laid here in place of the traced (build.py grained())
					line_, left, right = read(np.array([q, q + 1.0 * beside, q - 1.0 * beside]), facing[j], near)
					reference = np.nanmax([left, right]) if np.isfinite([left, right]).any() else np.nan
					if np.isfinite(line_) and np.isfinite(reference):
						total += 1
						gaps += line_ > 0.95 * reference
						contrast[i - 1] = line_ / reference
				hidden += dashes(seen, contrast, 0.5, beneath(points[1:-1], decals))
			if not total:
				raise ValueError(f"no panel line {kind} read off the paint")
			yield result("layout.panels", f"panel lines {kind}: their share of their length no darker than the skin beside them", 0.0, gaps / total, 0.05, "share")
			yield result("layout.panels", f"panel lines {kind}: the darkest stretch drawn where a marking hides the photos' own line, against the skin beside it ({len(hidden)} stretches)", 1.0, min(hidden, default=1.0), 0.25, "share")

		# each closed door's outline painted as a seam, the panel lines' way
		# (build.py panels(), rims()): a door lies flush in its opening, so
		# the paint alone draws its edge; read a quarter inch at a time,
		# square to the door's outer face there (the triangle nearest an
		# outline point is most often the edge's wall, a sliver standing on
		# it: read along its normal, the reads ran sideways into the slivers,
		# whose texels lie elsewhere on the jet). The seam is the darker of
		# the paint a tenth of an inch either side of the outline, against the
		# door and the skin an inch either side: on the outline itself a read
		# lands on the islands' edge, the wall's white sliver or the bake's
		# margin, and a seam is one dark line whichever side of the edge its
		# texels lie
		for name, _ in FLUSH:
			line, ups = outline(jet, name, normals=True)
			line = FRAME.source(line)
			low, high = line.min(0) - 3, line.max(0) + 3
			near = ((tris.min(1) <= high) & (tris.max(1) >= low)).all(1)
			if not near.any():
				raise KeyError(f"no painted skin near {name}")
			gaps, total = 0, 0
			open_ = beside_gap(line)   # nothing meets the door there for a seam to be drawn against
			for q, up in zip(line[~open_], ups[~open_]):
				# its run here: the outline's points within half an inch of it
				close = line[np.linalg.norm(line - q, axis=1) < 0.5]
				if len(close) < 3:
					continue
				along = np.linalg.svd(close - close.mean(0))[2][0]
				beside = np.cross(up, along)
				if np.linalg.norm(beside) < 1e-9:
					continue
				beside /= np.linalg.norm(beside)
				inner, outer, left, right = read(np.array([q + 0.1 * beside, q - 0.1 * beside, q + 1.0 * beside, q - 1.0 * beside]), up, near)
				seam = np.nanmin([inner, outer]) if np.isfinite([inner, outer]).any() else np.nan
				reference = np.nanmax([left, right]) if np.isfinite([left, right]).any() else np.nan
				if np.isfinite(seam) and np.isfinite(reference):
					total += 1
					gaps += seam > 0.95 * reference
			if not total:
				raise ValueError(f"{name}'s outline read nowhere off the paint")
			yield result("layout.panels", f"{name}'s outline's share no darker than the door and skin beside it", 0.0, gaps / total, 0.05, "share")

		# each hinged surface's seam painted the doors' way (build.py hinges()):
		# a surface lies flush against the panel it was cut from, so the paint
		# alone draws its edge (the flaps' and ailerons' read 0.99-1.00 of the
		# skin beside them before it did, the body's lines 0.76). Read a
		# quarter inch at a time along each edge, square to it on its open
		# face: the darker of the paint a tenth of an inch either side against
		# the brighter an inch either side
		for name, (segments_, ups) in hinged(jet).items():
			low, high = segments_.reshape(-1, 3).min(0) - 3, segments_.reshape(-1, 3).max(0) + 3
			near = ((tris.min(1) <= high) & (tris.max(1) >= low)).all(1)
			if not near.any():
				raise KeyError(f"no painted skin near {name}")
			gaps, total = 0, 0
			for (a, b), up in zip(segments_, ups):
				length = float(np.linalg.norm(b - a))
				along = (b - a) / max(length, 1e-9)
				beside = np.cross(up, along)
				if length < 0.25 or np.linalg.norm(beside) < 1e-9:
					continue
				beside /= np.linalg.norm(beside)
				for f in np.arange(0.125, length, 0.25) / length:
					q = a + (b - a) * f
					inner, outer, left, right = read(np.array([q + 0.1 * beside, q - 0.1 * beside, q + 1.0 * beside, q - 1.0 * beside]), up, near)
					seam = np.nanmin([inner, outer]) if np.isfinite([inner, outer]).any() else np.nan
					reference = np.nanmax([left, right]) if np.isfinite([left, right]).any() else np.nan
					if np.isfinite(seam) and np.isfinite(reference):
						total += 1
						gaps += seam > 0.95 * reference
			if not total:
				raise ValueError(f"{name}'s seam read nowhere off the paint")
			yield result("layout.panels", f"{name}'s seam's share no darker than the surface and skin beside it", 0.0, gaps / total, 0.05, "share")

		# the LEX's root slot, cut through the LEX: its outboard wall an inch
		# below its rim dark along its length against the LEX's top 4 in
		# outboard of it (layout.lex slot)
		slot = F["layout"]["lex"]["slot"]
		for side, name in ((1, "right"), (-1, "left")):
			ends = np.array([slot["front"], slot["aft"]], float) * [1, 1, side]
			low, high = ends.min(0) - 6, ends.max(0) + 6
			near = ((tris.min(1) <= high) & (tris.max(1) >= low)).all(1)
			if not near.any():
				raise KeyError(f"no painted skin near the {name} LEX's slot")
			ratios = []
			for t in np.linspace(0.1, 0.9, 9):
				q = ends[0] + (ends[1] - ends[0]) * t
				inside = read(np.array([q + [0, -1.0, side * slot["width"] / 2]]), np.array([0.0, 0.0, -side]), near)[0]
				outside = read(np.array([q + [0, 0, 4.0 * side]]), np.array([0.0, 1.0, 0.0]), near)[0]
				if np.isfinite(inside) and np.isfinite(outside):
					ratios.append(inside / outside)
			if not ratios:
				raise ValueError(f"the {name} LEX's slot's wall is off the painted skin: no slot cut there")
			yield result("layout.lex", f"{name} LEX's slot's wall against the LEX's top beside it, the lightest", slot["shade"], max(ratios), 0.2, "share")
			# what shows through it from above, down its middle: the first skin a
			# ray meets from an inch under its rim, as dark against the LEX's top
			# beside it as the walls (the slot's shade, read through the paint's
			# occlusion as the walls are). A face narrower in the atlas
			# than a texel (the splitter's top edge) holds no texel of its own to
			# paint, so a ray meeting one reads nothing, nor does one meeting the
			# inlet's lip past the dark's reach (slot floor), light in the photos
			deep = ((tris.min(1) <= high) & (tris.max(1) >= ends.min(0) - [6, 30, 6])).all(1)
			pixels = uvs * size
			longest = np.max([np.linalg.norm(pixels[:, i] - pixels[:, (i + 1) % 3], axis=1) for i in range(3)], axis=0)
			u, v = pixels[:, 1] - pixels[:, 0], pixels[:, 2] - pixels[:, 0]
			spanned = np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]) / np.maximum(longest, 1e-9) >= 1.0
			ratios = []
			for t in np.linspace(0.1, 0.9, 9):
				q = ends[0] + (ends[1] - ends[0]) * t
				k, at_ = hits(tris[deep], (q + [0, -1.0, 0])[None], np.array([0.0, -1.0, 0.0]))
				if k[0] < 0 or not spanned[np.flatnonzero(deep)[k[0]]]:
					continue
				met = tris[deep][k[0]]
				if q[1] - (met[0] + at_[0] @ (met[1:] - met[0]))[1] > slot["floor"]:
					continue
				floor = read(np.array([q + [0, -3.0, 0]]), np.array([0.0, 1.0, 0.0]), deep)[0]
				outside = read(np.array([q + [0, 0, 4.0 * side]]), np.array([0.0, 1.0, 0.0]), near)[0]
				if np.isfinite(floor) and np.isfinite(outside):
					ratios.append(floor / outside)
			if not ratios:
				raise ValueError(f"nothing painted shows through the {name} LEX's slot")
			yield result("layout.lex", f"{name} LEX's slot: what shows through it from above against the LEX's top beside it, the lightest", slot["shade"], max(ratios), 0.2, "share")

	yield from guard("paint", "paint", paint)
	if image is not None:
		yield from guard("layout.markings", "markings", lambda: markings_drawn(jet, image, lambda: atlas(jet.path, colour=True)))
		yield from guard("layout.weathering", "weathering", lambda: weathered(jet, image))
		yield from guard("layout.fasteners", "fasteners", lambda: fasteners_drawn(jet, image))
		yield from guard("layout.paint", "the photos' detail", lambda: detailed_paint(jet, image))
		yield from guard("paint.gear", "the doors' red and dark edges", lambda: edges_red(jet))
		yield from guard("paint.gear", "the landing gear's own colours", lambda: greyed(jet))
		yield from guard("paint", "the paint along the glass's edge", lambda: bordering(jet, image, atlas(jet.path, "paint", True, "metallicRoughnessTexture")[..., 0]))
		yield from guard("paint.cap", "the radome's tip cap", lambda: capped(jet))
		yield from guard("paint.parts", "the parts with colours of their own", lambda: own_colours(jet))

	# The inlet ducts' walls in view keep the airframe's greys, shaded by the
	# occlusion alone, never darker than the paint keeps at the back of the
	# deepest opening (finish.depth(); the engine face's own colour aside): rays from
	# dvids8025511's eye and from 80 in ahead of the left mouth, across it,
	# meeting the left duct's walls first, the darkest twentieth of them
	def ducts():
		place = F["layout"]["inlet"]
		lip = place["lip"]
		measured = np.array([lip[k] for k in ("top", "bottom", "outer", "corner_top", "corner_bottom")], float)
		plane = np.linalg.lstsq(np.c_[np.ones(len(measured)), measured[:, 1], measured[:, 2]], measured[:, 0], rcond=None)[0]
		face = lip["top"][0] + place["duct"]["face"] * value(F["engine"]["inlet"])
		upper = float(np.array(F["layout"]["paint"]["upper"]) @ [0.299, 0.587, 0.114]) / 255
		centre = np.array([(lip["top"][0] + lip["bottom"][0]) / 2, (lip["top"][1] + lip["bottom"][1]) / 2, -(lip["outer"][2] + lip["corner_bottom"][2]) / 2])
		eyes = [np.array(place["duct"]["sight"]["eye"], float), centre - np.array([80.0, 0.0, 0.0])]
		aims = [centre + np.array([0.0, w, b]) for w in np.linspace(-12, 12, 13) for b in np.linspace(-11, 11, 12)]
		depth = lambda p: p[..., 0] - (plane[0] + plane[1] * p[..., 1] + plane[2] * np.abs(p[..., 2]))
		values, points = shades(jet, image, "inlet_left", eyes, aims, lambda p: depth(p) >= 3 and p[0] <= face - place["duct"]["hub"][1] - 1)
		if len(values) < 20:
			raise ValueError(f"only {len(values)} rays meet the left duct's walls")
		dark, floor = float(np.percentile(values / upper, 5)), float(finishing().depth(0.0))
		reach = depth(points)
		yield result("layout.inlet", f"left duct's walls in view, {len(values)} rays {reach.min():.0f}-{reach.max():.0f} in past the lip, their darkest twentieth below what the paint keeps at the deepest ({floor:.2f} of the upper grey), of the grey", 0.0, max(0.0, floor - dark), 0.02, "share")
		# and light near the lip, darkening with depth: their median within 10
		# in of the lip at least 0.08 of the grey over theirs past 40 in (all at
		# the floor, as when the inlet's faces turned away from the duct and
		# the bake shaded them from outside, they do not darken)
		near, far = values[reach <= 10] / upper, values[reach >= 40] / upper
		if not len(near) or not len(far):
			raise ValueError("no rays meet the left duct's walls near the lip or past 40 in")
		yield result("layout.inlet", f"left duct's walls in view darkening with depth: their median within 10 in of the lip ({len(near)} rays) short of 0.08 of the upper grey over theirs past 40 in ({len(far)})", 0.0, max(0.0, 0.08 - float(np.median(near) - np.median(far))), 0.0, "share")
		# the fan at its end stands out from them (layout.inlet fan colour, light):
		# the lighter quarter of what shows of it from ahead, its bullet and its
		# vanes, at least half as light again as the walls round it
		disc = [np.array([face, F["layout"]["nozzle"]["waterline"] + r * math.sin(t), -(value(F["engine"]["buttline"]) * 12 - (face - value(F["reference"]["station"])) * math.tan(math.radians(value(F["engine"]["angle"])))) + r * math.cos(t)])
			for r in (2, 5, 8, 11, 13) for t in np.arange(24) * math.pi / 12]
		lit, _ = shades(jet, image, "fan_left", [eyes[1]], disc, lambda p: True)
		if len(lit) < 20:
			raise ValueError(f"only {len(lit)} of {len(disc)} rays from ahead meet the left fan")
		yield result("layout.inlet", f"left fan's bullet and vanes from ahead, the lighter quarter of {len(lit)} rays, short of 1.5 times the walls' median past 40 in", 0.0, max(0.0, 1.5 - float(np.percentile(lit, 75) / upper / np.median(far))), 0.0, "times")
		spread, station = speckle(*jet.textured(names=["inlet_left"]), image)
		yield result("layout.inlet", f"left duct's walls behind FS 470, their paint's spread round the duct, 5th to 95th in a hundred in any 8 in of it, the widest at FS {station}, of the upper grey", 0.0, spread / upper, 0.2, "share")

	yield from guard("paint", "inlet ducts' paint", ducts)

	# The atlas's UV islands too narrow to hold a texel centre of their own
	# (build.py lend()): each shows the shade the texels beside it were lent,
	# the ambient occlusion cast at points across it (across(), as lend()
	# casts it; unoccluded()), read off the surface map's occlusion: a strip in the crack between two nozzle flaps
	# sees none of the sky its flap's face a half inch off sees all of, and a
	# fairing's strip sees the sky beside a face buried under the fin.
	# Unlent, they drew an unbaked texel's paint, unshaded and unlined: 0.32
	# off at the median. Judged against the nearest island beside each, by
	# the two's occlusion, the measure was the neighbours' bake: 0.09 lighter
	# than the cast at the median where the strips' own shade stood within
	# 0.01 of it. The nozzles' parts, tinted by which way each face turns from
	# the engine's axis, and those the bake shades open (build.py exposed())
	# or the closed doors' edges it casts against the skin uncut, are left out
	def narrow():
		light = atlas(jet.path, "paint", True, "metallicRoughnessTexture")
		if light is None:
			return
		light = light[..., 0]
		size = light.shape[0]
		open_ = lambda n: n.startswith(("gear_", "well_", "speedbrake")) or n in ("launch_bar", "probe", "probe_door", "probe_door_forward", "probe_brace_upper", "probe_brace_lower", "lamp_probe")
		materials = {m for mesh in jet.model.meshes for _, m in mesh} - {"stores"}
		around = FRAME.source(np.concatenate(list(jet.model.parts(verify.pose(jet.joints, {}), materials).values())).reshape(-1, 3)).reshape(-1, 3, 3)
		values, places, facing = [], [], []
		for name in [n["name"] for n in jet.model.nodes if n["mesh"] is not None]:
			if name.startswith("nozzle_") or open_(name):
				continue
			try:
				tris, uvs = jet.textured(("paint", "team"), [name])
			except KeyError:
				continue
			island = islands(uvs * size)
			area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
			normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]) / np.maximum(area, 1e-12)[:, None]
			for i in sorted(set(island.tolist())):
				mine = np.flatnonzero(island == i)
				if any(holds(t) for t in uvs[mine] * size):
					continue
				k = mine[np.argmax(area[mine])]
				values.append(sample(light, uvs[k].mean(0)[None])[0])
				places.append(across(tris[k]))
				facing.append(-normal[k])
		if not values:
			raise ValueError("no UV island too narrow to hold a texel centre")
		lit = unoccluded(around, np.concatenate(places), np.repeat(np.array(facing), len(places[0]), axis=0)).reshape(len(values), -1).mean(1)
		off = np.abs(np.array(values) - lit)
		yield result("paint.narrow", f"UV islands too narrow to hold a texel centre ({len(off)}), the shade their occlusion shows against the light cast across them, the median off", 0.0, float(np.median(off)), 0.05, "shade")

	yield from guard("paint", "narrow islands' paint", narrow)


def main():
	only = [g for k, a in enumerate(sys.argv) if a == "--only" and k + 1 < len(sys.argv) for g in sys.argv[k + 1].split(",") if g]
	if "--only" in sys.argv and not only:
		sys.exit("--only names no group")
	jet = Jet(sys.argv[1], sys.argv[2])
	seen = set()
	results = list(checks(jet, only, seen))
	unknown = [o for o in only if o not in seen]
	if unknown:
		sys.exit(f"--only {', '.join(unknown)}: no group of that name; the groups are {', '.join(sorted(seen))}")
	covered = {r["fact"] for r in results}
	# a draft's paint is unbaked: what only the paint shows goes unchecked, and says so
	if atlas(sys.argv[1]) is None:
		covered |= PAINTED
	# a run of some groups answers for no fact outside them
	unaccounted = [] if only else [e for e in entries(FACTS) if e not in covered and e not in EXEMPT]
	stale = [] if only else [e for e in EXEMPT if e not in entries(FACTS)]
	failures = [r for r in results if failed(r)]
	if "--json" in sys.argv:
		print(json.dumps({"results": results, "unaccounted": unaccounted, "stale": stale, "exempt": EXEMPT, "only": only}, indent="\t"))
	else:
		for r in results:
			if "missing" in r:
				print(f"MISSING  {r['fact']:28s} {r['what']}: {r['missing']}")
				continue
			miss = r["measured"] - r["expected"]
			flag = "FAIL" if failed(r) else "ok"
			print(f"{flag:8s} {r['fact']:28s} {r['what']:58s} {r['expected']:9.2f} {r['measured']:9.2f} {miss:+8.2f} (±{r['tolerance']}) {r['unit']}")
		for e in unaccounted:
			print(f"UNCHECKED {e}: facts.json entry with no check and no exemption")
		for e in stale:
			print(f"STALE    {e}: exempted but no longer in facts.json")
		if atlas(sys.argv[1]) is None and chosen("paint", only):
			print("PAINT    unchecked: the model carries no atlas (a draft)")
		if only:
			print(f"{len(results)} measurements in {', '.join(only)} only, {len(failures)} outside tolerance")
		else:
			print(f"{len(results)} measurements, {len(failures)} outside tolerance; {len(EXEMPT)} entries exempt; {len(unaccounted)} unaccounted")
	sys.exit(1 if failures or unaccounted or stale else 0)


if __name__ == "__main__":
	main()
