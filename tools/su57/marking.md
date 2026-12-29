# Marking the Su-57's reference photos

The names and rules for marking points on the reference photos (`photos.json`; procedure in `../verify/README.md`,
step 4). Each name is one feature of the aircraft. Accuracy matters more than coverage: a wrong mark is worse than a
missing one. Aim for 2 px at full resolution. Read a feature with the grid crop, coarse to find it, fine to read it, and
once more with the candidate drawn on:

    python3 -I ../verify/crop.py references/exterior/photos/FILE x0 y0 x1 y1 STEP OUT.jpg [WIDTH] [x,y:label ...]

`left` and `right` are the pilot's own (port and starboard), never the photo's. Seen from the front, the aircraft's right
is on the photo's left. A picture shown to you may be scaled down: give every mark in the original file's pixels.

A corner between two straight edges that is rounded or cut off is marked where the edges' lines would meet, and the note
says so. An outline's highest or lowest point is not a corner: mark it only where the name asks for it.

## Fixed airframe (these tie the cameras together: look for every one)

- `apex`: the tip of the nose.
- `radome_top`, `radome_bottom`: the radome's joint (the change of paint behind the nose cone) on the centreline.
  `radome_chine_<side>`: where that joint meets the sharp line along the nose's side.
- `chine_extension_<side>`: where the sharp line along the nose's side meets the root extension's front end.
- `ball_front`: the front of the infrared sensor's ball ahead of the windscreen (starboard of the middle). `ball_mount_aft`:
  the aft end of its mount.
- `windscreen_front`: the windscreen glass's lowest point on the centreline. `bow_foot_<side>`: the foot of the frame between
  the windscreen and the canopy, at the sill. `bow_top`: that frame's top on the centreline.
- `mirror_tip_<side>`: the outer end of the small rod that stands out beside the canopy frame.
- `hinge_opening_<side>`: the middle of the small dark square hole at the root extension's hinge, near its outer end.
- `window_aft_low_<side>`: the aft lower corner of the canopy's side glass.
- `turret`: the middle of the small ball turret on the spine behind the canopy.
- `scoop_<side>`: the front lip's top point of the air scoop at the fin's foot (the production aircraft's blunt one only).
- `fin_foot_front_<side>`: the front end of the fin's fixed foot fairing, where it leaves the wing's upper skin.
- `nacelle_joint_top_<side>`: the top of the ring where the painted nacelle meets the bare metal ahead of the nozzle.
- `boom_tip`: the aft tip of the tail boom between the engines.
- `boom_cone_top`, `boom_cone_bottom`: the joint of the boom's pale end cone on the centreline.
- `intake_top_outer_<side>`, `intake_top_inner_<side>`, `intake_bottom_outer_<side>`, `intake_bottom_inner_<side>`: the four
  corners of the intake's mouth, on the lip's front edge.
- `belly_ball`: the lowest point of the small turret under the nose.
- `bay_forward_front`, `bay_forward_aft`, `bay_aft_front`, `bay_aft_aft`: the ends of the two main bays' closed seams on the
  centreline.
- `side_bay_front_<side>`, `side_bay_aft_<side>`: the pointed ends of the long fairing under the wing root.
- `body_corner_<side>`: where the root extension's hinge meets the body's outer edge (the aft outer corner of the moving
  part, on the fixed side). `wing_root_<side>`: where the body's outer edge meets the wing's leading edge.
- `wing_tip_front_<side>`, `wing_tip_back_<side>`: the ends of the wing tip's edge that runs straight along the body.
  `wing_tip_trailing_<side>`: where the raked part of the tip meets the trailing edge (on the fixed tip, not the aileron).
- `tip_paint_front_<side>`, `tip_paint_back_<side>`: the wing tip panel's inboard joint at the leading and the trailing edge.
- `pod_inner_front_<side>`, `pod_inner_aft_<side>`, `pod_outer_front_<side>`, `pod_outer_aft_<side>`: the pointed ends of the
  two actuator fairings under each wing. The aft ones lie on the moving surfaces.
- `star_wing_above_<side>`, `star_wing_below_<side>`: the middle of the star on the wing.

## Parts that move (mark them, and give the pose as you see it)

- The root extension's moving part, which hinges along its aft edge: `extension_root_<side>`, its front end beside the nose
  (the lowest corner when it droops); `extension_corner_<side>`, the bend between its front edge and its short outer side;
  `extension_outer_<side>`, the hinge's outer end; `extension_hinge_inner_<side>`, the hinge's inner end.
  On its upper face are two small red crosses: `extension_cross_hinge_<side>` nearer the hinge,
  `extension_cross_edge_<side>` nearer the front edge.
- The fin turns as a whole: `fin_tip_front_<side>`, `fin_tip_aft_<side>`, `fin_root_front_<side>`, `fin_root_aft_<side>` (the
  foot of the moving part, above its fixed fairing); `fin_paint_front_<side>`, `fin_paint_aft_<side>`, the tip panel's joint at
  the leading and the trailing edge; `star_fin_<side>`, the middle of the star.
- The tailplane turns as a whole, and on the ground it often rests with its leading edge pitched well up, so that its front
  inner corner stands above the wing and its trailing edge below: `tailplane_tip_front_<side>`,
  `tailplane_tip_back_<side>`, the ends of its short tip edge; `tailplane_root_aft_<side>`, the inner end of its trailing
  edge; `tailplane_root_front_<side>`, the inner end of its leading edge.
- `flap_inner_<side>`: the inner end of the wing's leading edge flap, on the leading edge itself.
- `aileron_inner_<side>`: the trailing edge where the aileron and the flaperon meet.
- `nozzle_top_<side>`, `nozzle_bottom_<side>`, `nozzle_outer_<side>`, `nozzle_inner_<side>`: the nozzle's exit rim at its
  highest, lowest, outermost and innermost points. Not corners: give each a sigma.
- `axle_nose_left`, `axle_nose_right`: the nose wheel's hub, whichever face shows. `axle_main_<side>`: the main wheel's hub,
  its outboard face. `ground_nose`, `ground_main_<side>`: where the tyre meets the ground.
- `main_door_front_<side>`, `main_door_aft_<side>`: the lower front and lower aft corners of the large main gear door.

Other crisp points that a second photo also shows are welcome, with a snake case name of full words and a note: panel
corners, the ends of the pale strips on the skin, light fittings. Red crosses and arrows printed on the skin are the best
of all. Paint blocks differ between aircraft: use one only between photos of the same number.

## What to write

One JSON file a photo, `references/research/marks-2026-12-22/ID.json` (`52-head-on-snow.json` there is the example), checked
with the close-up sheet, which draws a crosshair on every mark, or on the names given:

    python3 -I references/research/marks-2026-12-22/sheet.py ID OUT.jpg [NAME ...]

It holds `{"id", "size", "marks": {name: [x, y]}, "sigma": {name: pixels}, "notes": {name: text}, "pose":
{"gear", "tailplanes", "extension", "flaps", "fins", "bays", "canopy"}, "hidden": [names looked for and not visible]}`: `sigma` only
where a mark is worse than 2 px, `pose` in plain words.
