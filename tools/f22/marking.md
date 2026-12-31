# Marking the F-22A's reference photos

The names and rules for marking points on the reference photos (`photos.json`; procedure in
`../verify/README.md`, step 4). Each point name is a landmark the build exports (its features file), so every
mark has a model counterpart. Accuracy matters more than coverage: a wrong mark is worse than a missing one.
Aim for 3 px at full resolution.

Read pixels with the grid crop, coarse to find a feature, fine (300 to 600 px across, STEP 10 to 25) to read it,
and again with the candidate drawn on before recording it:

    python3 -I ../verify/crop.py references/photos/FILE x0 y0 x1 y1 STEP OUT.jpg [WIDTH] [x,y:label ...]

## Frame

Inches: `station` aft from the nose's tip, `waterline` up from it, `buttline` out from the centreline, positive to
starboard. The nose's tip is 0, 0, 0.

## Sides

`_left` and `_right` are the aircraft's own port and starboard (the pilot's left and right), not the photo's, and a
name ending so is solved as a mirrored pair. From above with the nose at the photo's left, port is at the bottom; from
below with the nose at the left, port is at the top. Head-on, the aircraft's right is on the photo's left. The
insignia tells the side: it is on the port wing's top and the starboard wing's underside. Features on one side only
end in `_port` or `_starboard`, which are never mirrored.

## Edges and corners

- `apex`: the very tip of the nose.
- `inlet_upper_outer_left` / `_right`: the corner in plan where the inlet's swept upper lip turns into the fuselage's
  long, nearly straight side: the widest point ahead of the wing.
- `inlet_upper_inner_*`: the kink where that upper lip's outline meets the forward fuselage's side. `inlet_side_upper_*`:
  where the inlet's inner side lip meets the upper lip, a little outboard and aft of it, across the gap beside the fuselage.
- `inlet_lower_outer_*`: the inlet mouth's bottom outer corner. Its bottom inner corner is cut across by a short edge:
  `inlet_lower_inner_fore_*` is that edge's forward end, where the inner side lip ends, and `inlet_lower_inner_aft_*` its
  aft end, where the bottom lip begins.
- `wing_root_leading_*`: the kink in plan where the fuselage's side meets the wing's swept leading edge.
- `slat_inner_*`: the inner end of the leading-edge flap, where a short gap cuts the leading edge just outboard of that kink.
- `wingtip_leading_*`: where the leading edge meets the short tip edge. `wingtip_trailing_*`: where the tip edge meets
  the swept cut at the tip's rear.
- `aileron_outer_*`: the trailing end of the gap between that cut and the aileron: the aileron's outer trailing corner.
- `aileron_inner_*`: the aileron's inner trailing corner. `flaperon_outer_*`: the flaperon's outer trailing corner,
  across the gap from it. `flaperon_inner_*`: the flaperon's inner trailing corner, by the tailplane.
- `tailplane_tip_leading_*`, `tailplane_tip_trailing_*`: the two ends of the tailplane's tip edge.
- `tailplane_aft_*`: its rearmost corner. `tailplane_inner_aft_*`: the aft end of its inner edge, beside the tail boom.
- `fin_tip_leading_*`, `fin_tip_trailing_*`: the fin's top corners. `fin_root_leading_*`: where its leading edge meets
  the body. `rudder_bottom_*`: the rudder's bottom trailing corner.
- `rudder_hinge_top_*`: the top end of the gap between fin and rudder.
- `boom_aft_inner_*`, `boom_aft_outer_*`: the two ends of the tail boom's swept aft edge: the inner beside the nozzle, the
  outer rearmost, beside the tailplane's inner edge.
- `fin_stub_top_*`, `fin_stub_bottom_*`: the top and bottom aft corners of the fixed base under the rudder.
- `stinger_tip`: the aft tip of the narrow beam between the nozzles, where a view from above, below or the side shows a
  point (from astern it is an end face: leave it out). `beam_front`: the pointed front tip of that beam's fairing, below.
- `nozzle_upper_tip_*`, `nozzle_lower_tip_*`: the middle point of the upper and the lower flap's pointed aft edge.
- `canopy_front`: the foremost point of the clear canopy on the centreline. `canopy_crown`: its highest point.
  `canopy_aft`: the aft end of the clear part on the centreline.
- `probe_left` / `_right`: the tip of the small air-data probe on that side of the lower nose.

## Small sharp features, upper surface

- `lamp_upper_*`: the middle of the lamp near the wing's tip.
- `guide_front_left` / `_right`: the outer front corners of the painted mark ahead of the refuelling door (two black
  wedges with three black dashes between them): the wide end, nearer the canopy. `guide_aft_left` / `_right`: the
  outer aft corners of its narrow end, at the door.
- `spine_vent_front`, `spine_vent_aft`: the ends of the dark long six-sided opening on the centreline between the engines.
- `sensor_spine`: the middle of the small diamond on the centreline a little behind the canopy.
- `slot_front_*`, `slot_aft_*`: the middles of the two short ends of the long thin dark slot in the upper skin just
  behind the inlet's upper lip.
- `exhaust_port`: the middle of the dark diamond hole in a six-sided door on the port upper wing root.
- `door_port`: the middle of the plain six-sided door ahead of it. `door_starboard`: the middle of the dark six-sided
  door on the starboard upper wing root.
- `skirt_upper_left` / `_right`: the middle tooth's tip of the saw edge where the engine's upper skin ends ahead of the nozzle.

## Small sharp features, underside

- `bay_front`, `bay_aft`: the front and aft ends of the seam on the centreline between the two main bays' doors.
- Three pairs of dark diamonds behind the bays, one either side of the centreline, each the middle of the diamond:
  `diamond_front_port` / `_starboard` (the largest pair, foremost), `diamond_side_port` / `_starboard` (next aft), and
  `diamond_aft_port` / `_starboard` (the small aft pair). `diamond_middle`: a larger diamond on the centreline, plain on
  some jets only.
- `diamond_bay_port`: the dark diamond just port of the centreline ahead of the main bays, by the inlet.
- `belly_panel_aft`: the aft point, on the centreline, of the triangular panel just ahead of `beam_front`.
- `skirt_lower_outer_*`, `skirt_lower_inner_*`: the two tooth tips where the engine's lower skin ends ahead of the nozzle;
  `skirt_lower_notch_*`: the notch between them.
- `hex_outer_port`: the middle of the six-sided panel aft of the port main gear door, high on the engine bay's side.
  `hex_side_starboard`: the dark one aft of the starboard door, nearer the centreline: not a mirror of the other.
- `diamond_wing_port`: the middle of the small black diamond under the port wing.
- `well_outer_front_*`, `well_outer_aft_*`: the two outboard corners of the six-sided main gear door.
- `lamp_lower_*`: the middle of the lamp under the wing's tip.

## Small sharp features, sides

- `nose_window_*`: the middle of the small black diamond low on the nose's side, just aft of the probe's tip.
  `nose_hole_*`: the middle of the small dark hole aft of it and higher.
- `side_hole_port`: the middle of the dark oval hole high on the port side, just ahead of the wing's root.

## Gear

- `axle_nose`, `axle_main_*`: the middle of the hub, only where the wheel's outboard face shows (the nose wheel is single:
  mark either face). `tyre_main_*`, `tyre_nose`: a tyre seen tread-on: the middle of its outline.
- `contact_main_*`, `contact_nose`: where the tyre's outline meets the ground, in a side view.

## Other crisp points

Add any other small, sharp point that a second photo of yours also shows, with a plain snake_case name, the side as
above, and a note saying what it is and where, so that somebody else can find it. They tie the cameras together.

## Do not mark

A rounded edge's outline as if it were a corner, anything through vapour or glare, a corner cut by the frame or
hidden by another part, a shadow, or a paint patch's edge (patches differ from jet to jet). Fuselage sides, chines and
canopy frames seen edge-on are outlines, not corners.

## Pose and recording

One JSON object, photo id to entry: `file` (`photos/<id>.jpg`), `pose` (`{"gear": 1}` with the gear down, else `{}`),
`marks` (`{"name": [x, y]}`), `extra` (`{"name": "what it is and where"}` for names of your own), `unseen` (named
features you looked for and could not mark, and why) and `notes` (surfaces deflected and roughly how far, bays open,
tanks, blur, haze, anything uncertain).
