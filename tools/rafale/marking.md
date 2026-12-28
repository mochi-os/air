# Marking the Rafale's reference photos

The names and rules for marking points and edges on the reference photos (procedure in `../verify/README.md`, step 4).
Accuracy matters more than coverage: a wrong mark is worse than a missing one. Aim for 2 px at full resolution, and leave
out what cannot be placed to 4. Say what the photo shows, never what it ought to show.

Read pixels with the grid crop, coarse to find a feature, fine to read it, and again with the candidate drawn on before
recording it:

    python3 -I ../verify/crop.py references/photos/FILE x0 y0 x1 y1 STEP OUT.jpg [WIDTH] [x,y:label ...]

## Sides

`_left` is the aircraft's own port side, `_right` its starboard (the pilot's left and right), not the photo's. Seen from
ahead, the aircraft's right is on the photo's left; seen from below with the nose up the page, its right is on the photo's
left too. Work the side out from what differs: the refuelling probe stands on the **right**, ahead of the windscreen; the
gun's two bulged fairings are on the side of the **right** intake duct only. A far-side feature keeps its own side's name.

## One seat or two

On a single-seater the yellow RESCUE (SAUVETAGE) arrow is beside the canopy's rear pane; on a two-seater it is on the forward
fuselage, under the yellow strip light. Say which in `note`. Names marked (1) are for single-seaters only.

## Body, on the middle line

- `nose`: the radome's tip.
- `radome_top`, `radome_bottom`: where the radome's joint (the first ring, where the grey changes) meets the outline, only in a view near side-on.
- `windscreen_foot`: the glass's foremost point.
- `arch_top`: the top of the arch between the windscreen and the canopy, at the seam.
- `frame_top` (1): the top of the canopy's middle frame, at its fore edge.
- `canopy_aft` (1): the canopy glass's aftmost point.
- `spine_blade_tip` (1): the tip of the swept blade aerial standing on the spine behind the canopy. `spine_blade_foot` (1): the foot of its leading edge.
- `belly_blade`: the lowest fore corner of the larger blade aerial under the forward fuselage. `belly_small`: the tip of the small one ahead of it.
- `fin_foot`: where the fin's straight leading edge starts to curve into the spine.
- `fin_tip`: the highest point of the rounded fairing on top of the fin, only near side-on.
- `rudder_foot_trailing`, `rudder_foot_hinge`: the rudder's lower corners. `rudder_top_trailing`: its upper aft corner, under the block.
- `tail_end`: the aftmost point of the long box under the rudder. `hook_tip`: the aft tip of the slim hook between the engines, from below.

## Body, by side (append `_left` or `_right`)

- `radome_side_*`: where the radome's joint is widest, only from above, below or ahead.
- `probe_tip_right`: the refuelling probe's tip. `probe_bend_right`: the outside of its bend. `probe_foot_right`: where its front edge meets the skin.
- `strip_fore_*`, `strip_aft_*`: the ends, at mid height, of the pale yellow strip light on the forward fuselage.
- `triangle_*`: the lower point of the ejection seat's red triangle under the windscreen arch (on a two-seater the front seat's).
- `arch_foot_*`: where the arch between windscreen and canopy meets the sill.
- `plate_*`: the fore lower corner of the black aerial plate at the canard's root.
- `canard_root_leading_*`, `canard_root_trailing_*`, `canard_tip_leading_*` (where the leading edge starts to round into the tip),
  `canard_tip_trailing_*`: the canard's corners. It moves: say in `note` how it stands.
- `intake_top_*`, `intake_bottom_*`: the outer lip's highest and lowest points where the lip's edge turns. `intake_outer_*`: its outermost, from ahead or below.
- `box_fore_*`, `box_aft_*`: the front edge's middle and the pointed aft end of the small fairing low on the intake duct's side, with a black or green plate on its front.
- `gun_fore_right`, `gun_aft_right`: the ends of the lower gun fairing.
- `roundel_side_*`: the middle of the roundel on the body.
- `cap_*`: the middle of the round mouth of the exhaust at the fin's foot.
- `block_fore_top_*`, `block_fore_bottom_*`, `block_aft_top_*`, `block_aft_bottom_*`: the corners of the long square block across the fin's top, on the face of that side.
- `nozzle_base_top_*`, `nozzle_base_bottom_*`, `nozzle_base_outer_*`: the front of the dark moving petals. `nozzle_end_top_*`, `nozzle_end_bottom_*`,
  `nozzle_end_outer_*`, `nozzle_end_inner_*`: their aft end. From the side mark top and bottom only, from above or below outer and inner only.
  From astern, `nozzle_centre_*`: the exit's middle, fitted to its rim as a circle.

## Wing (append `_left` or `_right`)

- `wing_root_leading_*`: where the wing's straight leading edge meets the body. `wing_tip_leading_*`: where it meets the wingtip rail.
- `slat_inner_*`: the slat's inboard end at the leading edge. `slat_split_*`: the gap between the two slats, at the leading edge.
- `elevon_root_trailing_*`, `elevon_split_trailing_*`, `elevon_tip_trailing_*`: the trailing edge at the inner elevon's inboard end, at the gap
  between the two, and at the rail. `elevon_root_hinge_*`, `elevon_split_hinge_*`: the same places on the hinge line.
- `rail_fore_*`, `rail_aft_*`: the wingtip launch rail's ends, not the missile's on it.
- `blister_inner_fore_*`, `blister_inner_aft_*`, `blister_outer_fore_*`, `blister_outer_aft_*`: the ends of the two pointed fairings under each wing, counted from the body.
- `roundel_wing_*`: the middle of the wing's roundel; say in `note` whether it is the upper or the lower face.

## Gear, on the ground or down

- `axle_nose`: the middle between the two nose wheels, or the near wheel's hub with `note`. `axle_main_left`, `axle_main_right`: the wheel hub's middle.
- `contact_nose`, `contact_main_left`, `contact_main_right`: the tyre's lowest point, on the ground only.

Not to mark: anything on a tank, missile, bomb or pod, painted codes and badges, reflections, and shadows.

## Edges

Where they stand against sky or a plain background, 8 to 20 points each, on the edge itself, running aft or outward:
`spine` (1) (canopy's aft end to the fin's foot), `canopy_top` (1) (windscreen's foot to the glass's end), `radome_upper`, `radome_lower`, `keel`
(radome's joint to the intakes), `fin_leading`, `fin_trailing`, `wing_leading_*`, `wing_trailing_*`, `canard_leading_*`, `canard_trailing_*`, `rail_*`.

## What to write

    {"<photo id>": {"marks": {"<name>": [x, y], ...}, "edges": {"<name>": [[x, y], ...]}, "unsure": {"<name>": "why"}, "note": "..."}}

`note` says one seat or two, how the canards, slats, elevons, rudder, nozzles, canopy and gear stand, the stores carried, and what hides what.
A feature that is clearly the same small sharp thing in two or more photos, but has no name here, may be added under a new name starting
`new_`, described in `note` well enough for someone else to find it.
