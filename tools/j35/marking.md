# Marking the J-35's reference photos

The names and rules for marking points on the reference photos (`references.json`; procedure in `../verify/README.md`,
step 4). Each name is one feature of the aircraft. Accuracy matters more than coverage: a wrong mark is worse than a
missing one. Aim for 2 px at full resolution. Read a feature with the grid crop, coarse to find it, fine to read it, and
once more with the candidate drawn on:

    python3 -I ../verify/crop.py references/photos/FILE x0 y0 x1 y1 STEP OUT.jpg [WIDTH] [x,y:label ...]

`left` and `right` are the pilot's own (port and starboard), never the photo's. Seen from the front, the aircraft's right is
on the photo's left.

A corner between two straight edges that is rounded or cut off is marked where the edges' lines would meet, and the note
says so. An outline's highest or lowest point is not a corner: mark it only where the name asks for it.

`p23` (from below) and `p959` (head-on) show most of these features: look at both before starting, whichever photos are yours.

## Fixed airframe (these tie the cameras together: look for every one)

- `apex`: the tip of the nose.
- `sensor_front`, `sensor_aft`, `sensor_bottom`: the faceted glass housing under the nose, on the centreline: where its
  front and aft ends meet the skin, and its lowest corner.
- `vane_<side>`: the small air data probe on the nose's side, where it leaves the skin.
- `strip_nose_front_<side>`, `strip_nose_aft_<side>`: the ends of the short pale or yellow strip on the nose's side.
- `canopy_front`: the canopy glass's front end on the centreline. `canopy_aft`: the glass's aft end on the centreline.
  `canopy_crown`: the highest point of the canopy's outline (only in a level side view).
- `bow_top`, `bow_foot_<side>`: the dark arch inside the glass ahead of the pilot: its top, and its foot at the glass's edge.
- `sill_aft_<side>`: the glass's aft lower corner. `frame_low_<side>`: the lowest corner of the canopy frame's seam in the
  skin, below the bow.
- `probe_door_front_<side>`, `probe_door_aft_<side>`: the ends of the long dark outline below the canopy's sill (seen on the
  right only so far).
- `intake_tip_<side>`: the foremost point of the intake, where its lip meets the sharp edge along the body's side.
  `intake_bottom_outer_<side>`, `intake_bottom_inner_<side>`, `intake_top_inner_<side>`: the mouth's other corners, on the
  lip's front edge.
- `chevron_<side>`: the aft point of the pale arrow painted on the intake's side.
- `scoop_front`, `scoop_aft`: the raised scoop on the left shoulder: the middle of its open front end, and where it fades out.
- `wing_root_front_<side>`: where the wing's leading edge meets the body. `wing_root_aft_<side>`: where its trailing edge does.
- `fold_front_<side>`, `fold_aft_<side>`: the wing fold's line at the leading edge and at the trailing edge (at the hinge line
  of the flap if the flap is down; say which).
- `wing_tip_front_<side>`, `wing_tip_outer_<side>`, `wing_tip_aft_<side>`: the clipped tip's three corners, front to aft.
- `pod_front_<side>`, `pod_aft_<side>`: the pointed fairing under each outer wing over the aileron's actuator, its two ends.
- `boom_tip_<side>`: the aft-most point of the body outboard of the nozzle, inboard of the tailplane.
- `hook_front`, `hook_aft`: the long narrow fairing between the engines on the underside, its front point and its aft end.
- `bay_front`, `bay_aft`: the weapon bay doors' closed seam on the centreline, its front and aft ends. `bay_corner_front_<side>`,
  `bay_corner_aft_<side>`: the doors' outer corners, at the hinge line.
- `main_door_front_<side>`, `main_door_split_top_<side>`, `main_door_split_bottom_<side>`, `main_door_aft_<side>`: the two
  many-sided doors on the body's side ahead of the main wheel, shut: the front point, the ends of the seam between them, the
  aft point.
- `nozzle_root_top_<side>`, `nozzle_root_bottom_<side>`: the nozzle's outline where its petals begin.

## Parts that move (mark them, and give the pose as you see it)

- The tailplane turns as a whole. Its outline's corners from the root forward round to the root aft:
  `tail_root_front_<side>`, `tail_tip_front_<side>`, `tail_tip_outer_<side>`, `tail_tip_aft_<side>`, `tail_root_aft_<side>`.
- The fin is fixed, its rudder moves. `fin_root_front_<side>`, `fin_tip_front_<side>`, `fin_tip_aft_<side>` (the fixed tip's
  aft corner), `rudder_top_<side>`, `rudder_bottom_<side>` (the hinge line's ends), `fin_root_aft_<side>`.
  `strip_fin_low_<side>`, `strip_fin_high_<side>`: the ends of the pale strip on the fin's outer face.
- `flap_split_<side>`: the trailing edge where the flap and the aileron meet.
- `nozzle_exit_top_<side>`, `nozzle_exit_bottom_<side>`: the nozzle's outline at its aft end.
- `axle_nose_left`, `axle_nose_right`: the nose wheels' hubs, whichever face shows. `axle_main_<side>`: the main wheel's hub,
  its outboard face; for its inboard face add `_inner`. `ground_nose_left`, `ground_nose_right`, `ground_main_<side>`: where
  each tyre meets the ground.
- `nose_door_front`, `nose_door_aft`: the lower corners of the nose gear door that hangs open on the ground.

Added while marking the first photos (2026-12-22); `p23`, `p942` and `p947` show them best:

- Canopy: `sill_front_<side>`, `sill_low_<side>`: the glass's other lower corners. `frame_front_<side>`, `frame_aft_<side>`:
  the ends of the frame's seam in the skin; `frame_low` is only a slight bend.
- `sensor_bottom` is the aft corner of the housing's flat lowest pane, `sensor_bottom_front` its front one.
- `probe_door_front_top`, `_front_bottom`, `_split_top`, `_split_bottom`, `_aft_top`, `_aft_bottom`: that outline's corners.
- `patch_<corner>_<side>`: the dark four-sided patch below the canopy's aft end. `window_side_<corner>_<side>`: the
  five-sided window on the nose's side. `window_shoulder_*`, `triangle_shoulder_*`: the marks behind the canopy.
- `intake_notch_<side>`: where the upper lip meets the body's sharp edge. It is not `intake_top_inner`, the mouth's corner.
- `fin_tip_low_<side>`: the fixed tip's second aft corner. `rudder_tip_<side>`, `rudder_heel_<side>`: the rudder's own aft
  corners. `fin_stub_aft`, `fin_vent_*`, `strip_fin_middle`, `vent_boom`.
- The boom ends in a diagonal cut: `boom_tip` is its outboard corner, `boom_corner` its inboard one.
- `aileron_outer_front_<side>`, `aileron_outer_aft_<side>`: the aileron's outer end.
- `nose_door_front` and `nose_door_aft` are the right door; the left one adds `_left`.

Other crisp points that a second of your photos also shows are welcome, with a snake_case name and a note: panel corners,
hatches, light fittings, the small dark windows behind the canopy. They tie the cameras best of all. Painted numbers and
letters differ from jet to jet: do not mark them. The oval pod under the belly is a removable radar reflector: leave it out.

## Names added while marking

Corners are named by where they stand: `front`, `aft`, `top`, `bottom`, `inner`, `outer`, and last the side.

- `radome_edge_<side>`, `radome_split_<side>`: the radome's joint at the chine, and its aft notch. `diverter_top`, `diverter_high`, `diverter_low`: the lightning strips on the radome, each `_front` and `_aft`.
- `vane_tip_<side>`, `vane_aft_<side>`: the bent probe's point and its elbow. `sensor_corner_<side>`, `sensor_top_corner_<side>`: the chin window's corners.
- `patch_<corner>_<side>`: the slanting dark window under the canopy's aft end. `window_high_aft_<corner>_<side>`: the black hexagon on the shoulder. `triangle_shoulder_<corner>_<side>`: the small black triangle below it.
- `frame_top_front`, `frame_top_aft`: the canopy frame's outline where it crosses the middle, ahead of and behind the glass.
- `strip_intake_<front, split, aft>_<side>`: the yellow strip on the intake's side.
- `scoop_corner_<inner, top, side, outer>`: the scoop's mouth. `spine_bulge`, `spine_door`, `spine_fitting`, `spine_light`, `spine_oval`, `spine_wedge`: what stands or is let into the spine, front to back.
- `nose_doors_front`, `nose_doors_aft`, `nose_panel_aft`: the nose doors' ends and the panel behind them. `nose_fitting`: the low wedge on the nose's crown, just ahead of the canopy. `hook_panel_aft`: the hook's front door.
- `main_door_front_top_<side>`, `main_door_front_bottom_<side>`: the wheel door's front corners.
- `fold_bend_<side>`: where the fold's strip turns. `fold_hinge_<side>`, `tip_hinge_<side>`: the ends of the ailerons' hinge line, inboard and outboard.
- `fin_slot_<corner>_<side>`: the slot at the fin's foot. `fin_vent_<corner>_<side>`, `vent_boom`: the dark vents on the boom, above and below. `fin_cap_dev_front_<side>`: the development jets' longer fin cap, not used for the shape.
- `rudder_foot_front_<side>`, `rudder_top_edge_<side>`: the rudder's front lower corner, and its upper edge at the hinge.
- `beam_aft`, `beam_aft_<side>`: the beam between the nozzles, its aft end and corners.

## What to write

One JSON file, `{"photos": [{"id", "size", "marks": {name: [x, y]}, "sigma": {name: pixels}, "notes": {name: text}, "pose":
{"gear", "tailplanes", "flaps", "ailerons", "slats", "rudders", "nozzles", "bay", "canopy"}, "hidden": [names looked for and
not visible]}]}`: `sigma` only where a mark is worse than 2 px, `pose` in plain words.
