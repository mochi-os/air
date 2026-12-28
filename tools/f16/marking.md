# Marking the F-16's reference photos

The names and rules for marking points and edges on the reference photos (procedure in `../verify/README.md`, step 4,
its Pitfalls first). Accuracy matters more than coverage: a wrong mark is worse than a missing one. Aim for 2 px at
full resolution, and leave out what cannot be placed to 4. Say what the photo shows, never what it ought to show.

Read pixels with the grid crop, coarse to find a feature, fine to read it, and again with the candidate drawn on
before recording it:

    python3 -I ../verify/crop.py references/photos/FILE x0 y0 x1 y1 STEP OUT.jpg [WIDTH] [x,y:label ...]

## Sides

`_left` is the aircraft's own port side, `_right` its starboard (the pilot's left and right), not the photo's. Seen
from ahead, the aircraft's right is on the photo's left; seen from below with the nose up the page, its right is on
the photo's left too. Two things tell the sides apart: the gun's port, a slot with a trough ahead of it, is on the
**left** above the strake, behind the canopy; the targeting pod hangs on the **right** of the intake, the HARM pod on
its **left**. A far-side feature keeps its own side's name.

## Body, on the middle line

- `probe_tip`: the tip of the thin nose probe. `radome_tip`: where the probe's foot meets the radome's cone.
- `radome_top`, `radome_bottom`: where the radome's joint meets the outline above and below, only near side-on.
- `canopy_foot`: the clear canopy's foremost point, where glass meets the nose.
- `canopy_crown`: the highest point of the canopy, only near side-on.
- `bow_top`: the top of the dark arch between the clear canopy and the fixed glass behind it, at the arch's front edge.
- `glass_aft`: the aft point of the fixed glass behind the arch.
- `receptacle_fore`, `receptacle_aft`: the front and rear ends of the refuelling receptacle's door on the spine.
- `finbase_fore`: the front tip of the long fairing the fin stands on, where it leaves the spine.
- `fin_foot_leading`: where the fin's straight swept leading edge meets that fairing.
- `fin_tip_leading`, `fin_tip_trailing`: the fin tip's upper corners. `cap_trailing_low`: the lower aft corner of the
  slightly wider cap at the tip.
- `rudder_top_hinge`, `rudder_top_trailing`, `rudder_foot_hinge`, `rudder_foot_trailing`: the rudder's corners.
- `finbase_aft_top`, `finbase_aft_bottom`: the corners of the blunt aft end of the fairing under the rudder.
- `lip_bottom`: the lowest point of the intake's lip on the middle line, only from the side or from ahead.
- `splitter_top`: the front corner of the plate at the top of the intake's mouth, under the fuselage.
- `hook_point`: the tip of the stowed or lowered hook.

## Body, by side (append `_left` or `_right`)

- `radome_side`: where the radome's joint is widest, only from above, below, ahead.
- `vane`: the foot of the small cone-shaped angle of attack probe on the nose's side.
- `sill_fore`: where the canopy's lower frame starts behind `canopy_foot`; `bow_foot`: where the dark arch meets the sill.
- `gunport_fore_left`, `gunport_aft_left`: the front and rear ends of the gun's dark slot.
- `strake_fore`: where the strake's sharp edge first leaves the nose's side. `strake_wing`: where the strake's edge meets the
  wing's leading edge.
- `lip_corner`: the widest point of the intake's lip. `lip_top`: the lip's upper corner nearest the fuselage.
- `intake_light`: the red or green light on the intake's side, the lens's middle.
- `shelf_aft_out`, `shelf_aft_in`: the outer and inner aft corners of the flat shelf outboard of the nozzle, which carries the
  speedbrakes. `shelf_wing`: where the wing's trailing edge meets the shelf's side.
- `nozzle_ring_top`, `nozzle_ring_bottom`, `nozzle_ring_outer`: the front of the dark moving flaps, where they leave the fixed metal ring.
- `nozzle_end_top`, `nozzle_end_bottom`, `nozzle_end_outer`: the flaps' aft ends. Seen from the side mark top and bottom (no side
  suffix), from above or below the outer ones.
- `ventral_fore_root`, `ventral_fore_tip`, `ventral_aft_tip`, `ventral_aft_root`: the ventral fin's four corners.

## Wing (append `_left` or `_right`)

- `slat_root_leading`: the inboard end of the leading edge flap at the leading edge. `slat_root_hinge`: its aft corner.
- `slat_tip_leading`, `slat_tip_hinge`: the same at its outboard end.
- `wingtip_leading`, `wingtip_trailing`: where the wing's leading and trailing edges meet the tip launcher.
- `flaperon_root_hinge`, `flaperon_root_trailing`, `flaperon_tip_hinge`, `flaperon_tip_trailing`: the flaperon's corners.
- `launcher_nose`, `launcher_tail`: the tip launcher's ends (the rail, never the missile on it).
- `horn`: the front tip of the small dark rod on the leading edge near the tip.

## Tail (append `_left` or `_right`)

- `tailplane_root_leading`, `tailplane_root_trailing`: the tailplane's inboard corners. `tailplane_tip_leading`: where the leading edge
  meets the clipped tip. `tailplane_clip_fore`, `tailplane_tip_trailing`: the two ends of the slanted cut at the tip's aft corner.
- `speedbrake_aft_out_upper`, `speedbrake_aft_out_lower`: the outer aft corners of an open speedbrake's petals.

## Conformal tanks and the parachute housing (Block 52+; append `_left` or `_right` to the tanks')

The tanks are the two long bodies lying on the wing roots either side of the spine. Each has a row of rounded blank panels along its
side, a dark cross-shaped plate between two of them, and a strip along its foot.

- `tank_nose`: the foremost point, where the tank's front runs out on the body. `tank_tail`: the aftmost point of its tail.
- `tank_plate_fore_top`, `tank_plate_aft_top`, `tank_plate_aft_low`, `tank_plate_fore_low`: the dark plate's outermost corners.
- `tank_panel_1` ... `tank_panel_8`: the middles of the rounded blank panels, counted from the front, the plate not counted.
- `tank_step`: on the starboard tank only, the foremost point of the raised box beside the spine, `tank_step_aft` its open aft end's middle.
- `chute_top_aft`, `chute_bottom_aft`: the parachute housing's aft corners under the rudder; `chute_fore`: where its lower edge leaves the
  fin's base ahead. `chute_fairing_fore`, `chute_fairing_aft` (by side): the ends of the small fairing on the housing's side.
- Edges: `tank_foot_*` where the tank meets the strake and wing, front to back; `tank_seam_*` where its top meets the spine;
  `tank_outline_*` where the tank's own curve stands against the sky or against something behind it (say in the note what lies behind).

## Gear, on the ground or down

- `axle_nose`, `axle_main_left`, `axle_main_right`: the wheel hub's middle. `contact_nose`, `contact_main_*`: the tyre's lowest point.
- `nose_door_fore`, `nose_door_aft`: the lower corners of the open nose gear door.
- `main_door_fore_*`, `main_door_aft_*`: the lower corners of the open main gear doors.

Not to mark: anything on a tank, missile, bomb, rack or pod carried by the aircraft; blade aerials and static wicks; reflections.

## Edges

Where they stand against sky or a plain background, 8 to 20 points each, on the edge itself, running aft or outward:
`radome_upper`, `radome_lower`, `nose_upper` (radome's joint to the canopy), `chin` (radome's joint to the intake), `canopy_top`
(`canopy_foot` to `glass_aft`), `spine` (`glass_aft` to `finbase_fore`), `finbase_top`, `fin_leading`, `fin_trailing`, `keel` (the intake's
lip to the nozzle), `strake_edge_*`, `wing_leading_*`, `wing_trailing_*`, `shelf_side_*`, `tailplane_leading_*`, `tailplane_trailing_*`,
`ventral_leading_*`. From ahead or behind also `body_side_*` (the fuselage's outline above the wing) and `lip` (the intake's whole mouth, all round).

## What to write

    {"<photo id>": {"marks": {"<name>": [x, y], ...}, "edges": {"<name>": [[x, y], ...]}, "note": "..."}}

`note` says how the leading edge flaps, flaperons, tailplanes, rudder, speedbrakes, nozzle, canopy and gear stand, what is carried on
each station, what hides what, and any mark you are less sure of. A feature that is clearly the same small sharp thing in two or more of
your photos, but has no name here (a vent's corner, a drain, a panel's corner), may be added under a new name starting `new_`, described
in `note` well enough for someone else to find it. Spread these over the whole aircraft, the underside and the far end included: they tie
the photos together.
