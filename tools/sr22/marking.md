# Marking the SR22's reference photos

The names and rules for marking points on the reference photos (procedure in `../verify/README.md`, step 4, its
Pitfalls first). Accuracy matters more than coverage: a wrong mark is worse than a missing one. Aim for 2 px at full
resolution, and leave out what cannot be placed to 4. Say what the photo shows, never what it ought to show.

Read pixels with the grid crop, coarse to find a feature, fine to read it, and again with the candidate drawn on
before recording it:

    python3 -I ../verify/crop.py references/photos/FILE x0 y0 x1 y1 STEP OUT.jpg [WIDTH] [x,y:label ...]

## Sides

`_left` is the aircraft's own port side, `_right` its starboard (a seated pilot's), not the photo's. Nose at the
photo's left: you see the left side. The baggage door is on the left side only. A far-side feature keeps its own
side's name. Mark a far-side feature only where it is seen directly, never through glass.

Where two straight edges meet in a rounded corner, mark where the edges would cross if carried on, and only where
both edges are straight for a few times the rounding. These are marked (cross).

## Body, on the middle line

- `spinner_tip`: the point of the propeller's spinner.
- `windscreen_foot`: where the windscreen's lower edge meets the cowl on the middle line (from ahead or above only).
- `whip_foot`: where the tall thin aerial on the roof leaves the skin; `whip_tip`: its tip.
- `dome_top`: the middle of the top of the tallest white aerial on the roof, above the cabin.
- `cap_leading`: on the fin's leading edge, the joint between the fin and the cap on top of it.
- `cap_trailing`: the same joint at the trailing edge, where rudder and cap part.
- `fin_top_trailing`: the topmost aft corner of the fin and its cap.
- `rudder_foot_hinge`: the bottom end of the line between fin and rudder, on the lower outline.
- `rudder_foot_trailing`: on the rudder's trailing edge, the joint above its rounded lower part, if seen.
- `tiedown`: the lowest point of the ring or bump under the tail.
- `pant_nose_aft_top`, `pant_nose_aft_low`: the corners of the blunt aft end of the nose wheel's fairing, side views only.
- `contact_nose`: the lowest point of the nose wheel's tyre.

## By side (append `_left` or `_right`)

- `split_aft`: where the cowl's level split line meets the upright joint at the cowl's aft end.
- `cowl_square`: the middle of the small square latch or vent just behind that joint.
- `window_door_fore_low`, `window_door_fore_top`, `window_door_aft_top`, `window_door_aft_low`: corners of the door's
  glass (cross).
- `window_rear_fore_low`, `window_rear_fore_top`: front corners of the rear cabin glass (cross). `window_rear_aft`:
  its aftmost point, side views only.
- `handle_fore`, `handle_aft`: the ends of the dark recess that holds the door's handle.
- `baggage_fore_low`, `baggage_aft_low`, `baggage_aft_top`: corners of the baggage door's joint (cross), left only.
- `fin_plate`: the middle of the round or oval plate high on the fin's side.
- `cuff`: the step in the wing's leading edge a little over half way out, at the leading edge itself.
- `tip_joint_leading`, `tip_joint_trailing`: the ends of the joint between the wing and its curved tip.
- `tip_aft`: the aftmost corner of the wing's tip.
- `aileron_out`, `aileron_in`: the aileron's outer and inner corners on the wing's trailing edge.
- `flap_in`: the flap's inner corner on the trailing edge. Leave the flap's and aileron's corners out where they are
  deflected, and say so in the note.
- `bracket_in`, `bracket_middle`, `bracket_out`: the lowest tips of the triangular brackets under the wing's trailing
  edge, counted from the body.
- `fuel_cap`: the middle of the fuel filler's cap on the wing's upper side.
- `fillet_aft`: the aft point of the fairing at the wing's root, on the fuselage's side.
- `tail_tip_leading`, `tail_tip_trailing`: the outer corners of the tailplane, leading and trailing (the elevator's).
- `tail_hinge_tip`: at the tip, the line between tailplane and elevator.
- `pant_main_aft_top`, `pant_main_aft_low`: the corners of the blunt aft end of a main wheel's fairing.
- `contact_main`: the lowest point of a main wheel's tyre.
- `step_foot`: the aft lower end of the boarding step's foot, behind the wing.
- `exhaust`: the middle of the exhaust pipe's open end, under the cowl.
- `inlet_low`, `inlet_out`: the lowest and the outermost points of the round cooling inlet beside the spinner.

## New names

A small sharp feature (a vent's corner, a drain, a plate, a hinge) seen in two or more photos is worth a name of your
own: describe it in the file's `names`. Don't invent one for something seen once.

## Leave out

Anything the propeller blurs, paint edges and lettering (each aircraft's differ), shadows, reflections, the outline of a
rounded surface, and anything an open door carries.

## What to write

`photos.json`, under `marks`, a group to each marker:

    "<group>": {"names": {"new_name": "what it is"},
     "<photo id>": {"marks": {"name": [x, y]}, "note": "nose to the left or right; flaps; what was unclear and why"}}

with x and y in the photo's own full-resolution pixels, one decimal. The photo ids are those of `references.json`.
