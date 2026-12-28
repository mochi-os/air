# Marking the Typhoon's reference photos

The names and rules for marking points and edges on the reference photos (procedure in `../verify/README.md`, step 4).
Accuracy matters more than coverage: a wrong mark is worse than a missing one. Aim for 2 px at full resolution, and leave
out what cannot be placed to 4. No drawing or model stands behind these names that can be trusted aft of the cockpit, so
say what the photo shows, never what it ought to show.

Read pixels with the grid crop, coarse to find a feature, fine to read it, and again with the candidate drawn on before
recording it:

    python3 -I ../verify/crop.py references/photos/FILE x0 y0 x1 y1 STEP OUT.jpg [WIDTH] [x,y:label ...]

## Sides

`_left` is the aircraft's own port side, `_right` its starboard (the pilot's left and right), not the photo's. Seen from
ahead, the aircraft's right is on the photo's left; seen from below with the nose up the page, its right is on the photo's
left too. Work the side out from what differs: the infrared sensor's ball (PIRATE) stands on the **left** of the nose top,
the refuelling probe's long fairing on the **right**, below the windscreen; the left wingtip pod is pointed at both ends,
the right one is flat behind. A far-side feature keeps its own side's name.

## Body, on the middle line

- `nose`: the radome's tip.
- `radome_top`, `radome_bottom`: where the radome's joint meets the outline above and below, only in a view near side-on.
- `windscreen_foot`: the glass's foremost point.
- `arch_top`: the windscreen arch's top, at the seam between arch and canopy.
- `canopy_aft`: the canopy's aft end, where its seam crosses the middle line.
- `airbrake_fore`, `airbrake_aft`: where the airbrake panel's front and rear seams cross the middle line (views from above only).
- `fin_scoop_top`: the top of the round intake's mouth ahead of the fin's foot. `fin_foot_leading`: where the fin's straight
  leading edge meets the fairing beneath it.
- `cap_leading`, `cap_trailing`: where the lower edge of the darker cap at the fin's top meets the leading and the trailing edge.
- `fin_tip_trailing`: the cap's aftmost corner.
- `rudder_top_hinge`, `rudder_top_trailing`: the rudder's top fore and aft corners. `rudder_foot_hinge`, `rudder_foot_trailing`: its bottom ones.
- `chute_end`: the aft end of the parachute housing under the rudder, at its upper corner. `tube_end`: the tip of the short tube that
  sticks out aft beside it.

## Body, by side (append `_left` or `_right`)

- `radome_side`: where the radome's joint is widest, only in views from above, below, ahead.
- `arch_foot_*`: the lower corner where the canopy's front edge turns aft along the sill, not the arch's seam higher up.
- `infrared_ball_left`: the middle of the infrared sensor's window. `infrared_aft_left`: the pointed aft end of its fairing.
- `probe_aft_right`: the aft end of the refuelling probe's fairing. `probe_fore_right`: its front end.
- `canard_pivot_*`: the middle of the round boss on the body the canard turns about.
- `canard_root_leading_*`, `canard_root_trailing_*`, `canard_tip_leading_*` (where the leading edge starts to round into the tip),
  `canard_tip_trailing_*`: the canard's corners. It moves: say in `note` how it stands.
- `strip_fore_*`, `strip_aft_*`: the ends, at mid height, of the pale yellow formation strip on the side below the canopy.
- `strake_fore_*`, `strake_aft_*`: the tips of the small horizontal strake under that strip.
- `outlet_left`: the middle of the dark oval outlet above the left wing's root.
- `roundel_side_*`: the middle of the roundel on the body.
- `slot_top_*`, `slot_bottom_*`: the tall slot's top and bottom on the fin's foot.
- `cowl_top_*`, `cowl_bottom_*`: the intake's fixed side wall's front edge, where it meets the body above and at its lower corner.
- `nozzle_ring_top_*`, `nozzle_ring_bottom_*`, `nozzle_ring_outer_*`: the front of the moving petals (where they leave the smooth metal
  ring), at its top, bottom and outermost. `nozzle_end_top_*`, `nozzle_end_bottom_*`, `nozzle_end_outer_*`, `nozzle_end_inner_*`: the petals' aft ends likewise.
  Seen from the side mark top and bottom only, seen from above or below outer and inner only.

## Wing (append `_left` or `_right`)

- `wing_root_leading_*`: where the wing's leading edge meets the body. `wing_tip_leading_*`: where it meets the wingtip pod.
- `slat_inner_*`: the inboard end of the slat at the leading edge. `slat_split_*`: the gap between the two slats, at the leading edge.
- `flaperon_root_trailing_*`, `flaperon_split_trailing_*`, `flaperon_tip_trailing_*`: the trailing edge at the inner flaperon's inboard end,
  at the gap between the two, and at the pod.
- `flaperon_split_hinge_*`, `flaperon_root_hinge_*`: the same gap's and end's forward corners on the hinge line.
- `pod_nose_*`, `pod_tail_*`: the wingtip pod's ends. `pod_light_*`: the middle of the whole teardrop-shaped light fitting on its
  outer side, not of the lens at its front.
- `roundel_wing_*`: the middle of the wing's roundel (above on the left wing, below on the right).

## Below (append `_left` or `_right` where paired)

- `station_fore_*`, `station_aft_*`: the pointed front ends of the four recessed missile stations, where empty and clearly seen.
- `actuator_inner_fore_*`, `actuator_inner_aft_*`, `actuator_outer_fore_*`, `actuator_outer_aft_*`: the ends of the two long fairings under each
  wing's trailing edge, counted from the body out.
- `pylon_tank_fore_*`: where the tank pylon's front meets the wing. `hook_point`: the tip of the folded hook.

## Gear, on the ground or down

- `axle_nose`, `axle_main_left`, `axle_main_right`: the wheel hub's middle. `contact_nose`, `contact_main_left`, `contact_main_right`: the
  tyre's lowest point, on the ground only.

Not to mark: anything on a tank, missile, bomb or pod carried by the aircraft, and reflections.

## Edges

Where they stand against sky or a plain background, 8 to 20 points each, on the edge itself, running aft or outward:
`crown` (canopy's end to the fin's scoop), `canopy_top` (windscreen's foot to canopy's end), `radome_upper`, `radome_lower`, `keel`,
`fin_leading`, `fin_trailing`, `wing_leading_*`, `wing_trailing_*`, `canard_leading_*`, `canard_trailing_*`.

## What to write

    {"<photo id>": {"marks": {"<name>": [x, y], ...}, "edges": {"<name>": [[x, y], ...]}, "note": "..."}}

`note` says how the canards, slats, flaperons, rudder, nozzles, intake lip and gear stand, what hides what, and any mark you are less sure of.
A feature that is clearly the same small sharp thing in two or more of your photos, but has no name here, may be added under a new name starting
`new_`, described in `note` well enough for someone else to find it.
