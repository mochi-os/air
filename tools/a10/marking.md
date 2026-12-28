# Marking the A-10's reference photos

The names and rules for marking points and edges on the reference photos (procedure in `../verify/README.md`, step 4, its
Pitfalls first). Accuracy matters more than coverage: a wrong mark is worse than a missing one. Aim for 2 px at full
resolution, and leave out what cannot be placed to 4. Say what the photo shows, never what it ought to show.

Read pixels with the grid crop, coarse to find a feature, fine to read it, and again with the candidate drawn on before
recording it:

    python3 -I ../verify/crop.py references/photos/FILE x0 y0 x1 y1 STEP OUT.jpg [WIDTH] [x,y:label ...]

## Sides

`_left` is the aircraft's own port side, `_right` its starboard (the pilot's left and right), not the photo's. Seen from
ahead, the aircraft's right is on the photo's left; seen from below with the nose up the page, its right is on the photo's
left too; seen from above with the nose up the page, or from astern, its right is on the photo's right. What tells them
apart: the thin **pitot boom** stands ahead of the **right** wing's tip; the **right** gear pod's nose is a black cone, the
left one's is body colour; the nose wheel stands to the **right** of the middle; the ladder's door is on the **left**. A
far-side feature keeps its own side's name.

## On the middle line

- `muzzle`: the middle of the gun's front face (seven barrels round it), where the clamp's front face stands.
- `nose_tip`: the foremost point of the body's skin above the gun, only near side-on or from above.
- `receptacle_fore`, `receptacle_aft`: the middles of the front and rear edges of the bare metal refuelling plate on the nose.
- `glass_foot`: the lowest, foremost point of the flat front window's glass, at the middle.
- `bow_top`: the top of the arch between windscreen and canopy, at the split between them (canopy shut).
- `canopy_crown`: the canopy's highest point, only near side-on.
- `canopy_aft`: the aftmost point of the canopy's clear glass.
- `mast_fore`, `mast_aft`: the front and rear ends of the flat top of the T-shaped antenna on the spine.
- `tail_eye`: the middle of the big round sensor on the tail cone's end. `tail_stub`: the middle of the blunt square stub under it.
- `belly_mast_fore`: the front lower corner of the big swept blade antenna under the rear fuselage.

## Nose and body, by side (append `_left` or `_right`)

- `disc`: the middle of the small round sensor on each side of the nose, in or above the shark's mouth.
- `bow_foot`: where the arch between windscreen and canopy meets the body's sill, at the split.
- `window_fore`: the foremost corner of the triangular side window's glass; `window_low`: its rear lower corner; `window_top`: its rear
  upper corner.
- `scoop_fore`, `scoop_aft`: the front ends of the two small bullet-shaped air scoops on the upper side behind the cockpit (on the left the
  bullets' round ends point forward; mark the round end).
- `hole_upper`, `hole_lower`: the middles of the two small dark recessed squares on the upper side beside the scoops (left side: one ahead of
  each scoop, `hole_upper` the forward, higher one; right side: `hole_upper` the forward one, `hole_lower` the aft one above the star).
- `star`: the middle of the national star on the body's side.
- `lamp_fore`, `lamp_aft`: the middles of the ends of the pale formation light strip low on the body's side behind the cockpit.
- `strake_fore`: the front tip of the triangular plate ahead of the wing's root, where it leaves the body; `strake_low`: its lower front corner;
  `strake_aft`: its rear lower corner.
- `vent`: the middle of the dark round hole low on the rear body, under the nacelle.

## Wing (append `_left` or `_right`)

- `pod_nose`: the tip of the gear pod's nose. `pod_tail`: the aftmost point of the pod under the wing.
- `slat_in`, `slat_out`: the slat's two front corners (the hinged strip between body and pod).
- `step_fore`: where the outer wing's leading edge leaves the pod.
- `tip_fore`: where the straight leading edge ends and the tip's curve begins. `tip_aft`: the tip's rear corner, at the trailing edge.
- `tip_disc`: the middle of the round sensor at the front of the drooped tip. `tip_light`: the coloured light's middle.
- `boom_tip_right`: the front end of the pitot boom; `boom_root_right`: where it leaves the leading edge.
- `aileron_in_trailing`, `aileron_out_trailing`: the aileron's rear corners. `aileron_in_fore`, `aileron_out_fore`: its front corners as seen
  (say from above or below: end the name `_upper` or `_lower` before the side, e.g. `aileron_in_fore_lower_left`).
- `tab_out_trailing`: the outer rear corner of the narrow tab in the aileron's trailing edge.
- `flap_in_trailing`, `flap_break_trailing`, `flap_out_trailing`: the trailing edge corners of the two flaps: the inner one's inboard end, the gap
  between the two, the outer one's outboard end.
- `pylon_N_fore`, `pylon_N_aft`: the lower front and lower rear corner of pylon N (1 the port outermost to 11 the starboard outermost, 6 in the
  middle; no side added). Mark the pylon's own corner, never the launcher's or the store's under it.

## Nacelles (append `_left` or `_right`)

- `spinner`: the tip of the fan's domed hub seen in the intake.
- `core_end_top`, `core_end_bottom`: the uppermost and lowest points of the inner exhaust pipe's rear edge, only near side-on.
- `lip_top`, `lip_bottom`: the uppermost and lowest points of the intake's front edge, only near side-on.
- `cowl_end_top`, `cowl_end_bottom`: the same of the nacelle's own rear edge, only near side-on.

## Tail (append `_left` or `_right`)

- `fin_tip_fore`: where the fin's straight leading edge ends and its rounded corner begins, at the top. `fin_tip_aft`: the rudder's upper rear corner.
- `fin_low_aft`: the rudder's lower rear corner. `fin_low`: the lowest point of the fin's rounded foot, only near side-on.
- `fin_low_fore`: where the straight leading edge ends and the rounded foot begins.
- `rudder_top`, `rudder_low`: the ends of the rudder's hinge line, at the fin's top and foot.
- `rod_fore`: the front tip of the long thin fairing on the fin's outer side near its foot.
- `tail_in_fore`, `tail_out_fore`: where the tailplane's leading edge meets the body and the fin.
- `elevator_in_trailing`, `elevator_out_trailing`: the elevator's rear corners. `elevator_in_hinge`, `elevator_out_hinge`: its front corners as seen.

## Gear, on the ground or down

- `axle_nose`, `axle_main_left`, `axle_main_right`: the wheel hub's middle. `contact_nose`, `contact_main_*`: the tyre's lowest point.

## Edges

Traced as `[[x, y], ...]`, 8 to 20 points on the outline against sky or ground, evenly spread, read on the edge itself:

- Side-on: `body_top` (from the nose to the canopy's foot, then from behind the canopy to the nacelle), `canopy_top`, `body_bottom` (the
  belly's outline, antennas left out).
- From above or below: `body_side_left`, `body_side_right` where nothing covers them.
- Wings: `wing_fore_*`, `wing_aft_*`. Fins: `fin_fore_*`, `fin_aft_*`.
- Nacelles: `cowl_out_*` (the outer outline), `lip_ring_*` (the front edge all the way round as far as it shows, 16 points or more),
  `cowl_ring_*` and `core_ring_*` (the two exhaust rims seen from behind).

## The file

One JSON file a photo, `references/research/marks/<photo id>.json`:

    {"photo": "<id>", "marks": {"name": [x, y], ...}, "edges": {"name": [[x, y], ...], ...},
     "doubt": {"name": "why"}, "note": "what the jet carries, what is raised, open or deflected, what could not be seen"}

Pixels are the photo's own at full resolution, x right and y down. Put a mark you are unsure of under `doubt` as well as `marks`.
