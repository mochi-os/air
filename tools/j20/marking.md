# Marking the J-20's reference photos

The names and rules for marking points on the reference photos (`photos.json`; procedure in `../verify/README.md`,
step 4). Each name is one feature of the aircraft. Accuracy matters more than coverage: a wrong mark is worse than a
missing one. Aim for 2 px at full resolution. Read a feature with the grid crop, coarse to find it, fine to read it, and
once more with the candidate drawn on:

    python3 -I ../verify/crop.py references/photos/FILE x0 y0 x1 y1 STEP OUT.jpg [WIDTH] [x,y:label ...]

`left` and `right` are the pilot's own (port and starboard), never the photo's. Seen from the front, the aircraft's right is
on the photo's left.

A corner between two straight edges that is rounded or cut off is marked where the edges' lines would meet, and the note
says so. An outline's highest or lowest point is not a corner: mark it only where the name asks for it.

## Fixed airframe (these tie the cameras together: look for every one)

- `apex`: the tip of the nose.
- `chine_radome_<side>`: where the radome's joint (the change of paint and the saw-toothed seam behind the nose cone) meets
  the sharp edge along the nose's side.
- `sensor_front`, `sensor_aft`, `sensor_bottom`: the faceted glass housing under the nose, on the centreline: where its
  front and aft ends meet the skin, and its lowest corner.
- `canopy_front`: the canopy glass's front end on the centreline, where it meets the nose. `canopy_aft`: its aft end on the
  centreline. `canopy_crown`: the highest point of the canopy's outline (only in a level side view).
- `bow_top`, `bow_foot_<side>`: the dark arch inside the glass ahead of the pilot: its top, and its foot at the sill.
- `sill_aft_<side>`: the canopy's aft lower corner.
- The intake's mouth has four corners. `intake_top_outer_<side>`, `intake_top_inner_<side>` (where the lip's top edge meets
  the fuselage), `intake_bottom_outer_<side>`, `intake_bottom_inner_<side>`: on the lip's front edge.
- `window_front_<side>`, `window_aft_<side>`: the middles of the two pale hexagonal panels low on the fuselage side just
  behind the intake lip. `blister_<side>`: the small teardrop bump below them, the middle of its pale square.
- `star_<side>`: the middle of the star on the fuselage side.
- `strake_front_<side>`: where the thin strake ahead of the wing leaves the fuselage, just behind the canard.
- `wing_kink_<side>`: where the strake's edge meets the wing's own leading edge (the bend seen from above).
- `slat_inner_<side>`, `slat_outer_<side>`: the ends of the leading-edge flap, on the leading edge itself.
- `wing_tip_front_<side>`, `wing_tip_aft_<side>`: the wing tip's two corners. The aft one lies on the aileron, so note any
  droop.
- `fairing_inner_front_<side>`, `fairing_inner_aft_<side>`, `fairing_outer_front_<side>`, `fairing_outer_aft_<side>`: the two
  pods under each wing over the flap actuators: their pointed ends.
- `boom_tip_<side>`: the aft-most tip of the tail boom outboard of the engine, under the fin.
- `ventral_front_<side>`, `ventral_tip_front_<side>`, `ventral_tip_aft_<side>`, `ventral_aft_<side>`: the small fin under each
  boom: root front, tip front, tip aft, root aft.
- `nozzle_root_top_<side>`, `nozzle_root_bottom_<side>`: the nozzle's outline where its petals begin.
- `bay_front`, `bay_aft`: the main weapon bay doors' closed seam on the centreline, its front and aft ends.

## Parts that move (mark them, and give the pose as you see it)

- The canard turns as a whole: `canard_tip_front_<side>`, `canard_tip_aft_<side>`, `canard_root_front_<side>`,
  `canard_root_aft_<side>`. The fin turns as a whole too: `fin_tip_front_<side>`, `fin_tip_aft_<side>`,
  `fin_root_front_<side>`, `fin_root_aft_<side>` (the foot of the moving part, above its fixed stub).
- `flap_split_<side>`: the trailing edge where the flap and the aileron meet.
- `nozzle_exit_top_<side>`, `nozzle_exit_bottom_<side>`: the nozzle's outline at its aft end.
- `axle_nose_left`, `axle_nose_right`: the nose wheel's hub, whichever face shows. `axle_main_<side>`: the main wheel's hub,
  its outboard face. `ground_nose`, `ground_main_<side>`: where the tyre meets the ground.
- `nose_door_front`, `nose_door_aft`: the lower corners of the large nose gear door that hangs open on the ground.

Other crisp points that a second of your photos also shows are welcome, with a snake_case name and a note: panel corners,
the ends of the pale strips on the skin, light fittings. They tie the cameras best of all.

## What to write

One JSON file, `{"photos": [{"id", "size", "marks": {name: [x, y]}, "sigma": {name: pixels}, "notes": {name: text}, "pose":
{"gear", "canards", "flaps", "fins", "bay", "canopy"}, "hidden": [names looked for and not visible]}]}`: `sigma` only where a mark is worse than
2 px, `pose` in plain words.
