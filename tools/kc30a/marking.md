# Marking the KC-30A's reference photos

The names and rules for marking points and edges on the reference photos (`photos.json`; procedure in
`../verify/README.md`, step 4). Accuracy matters more than coverage: a wrong mark is worse than a missing one. Aim for
2 px at full resolution, and leave out what cannot be placed to 4.

Read pixels with the grid crop, coarse to find a feature, fine to read it, and again with the candidate drawn on
before recording it:

    python3 -I ../verify/crop.py references/photos/FILE x0 y0 x1 y1 STEP OUT.jpg [WIDTH] [x,y:label ...]

## Sides

`_left` is the aircraft's own port side, `_right` its starboard (the pilot's left and right), not the photo's. Seen from
ahead, the aircraft's right is on the photo's left. A far-side feature seen past the fuselage keeps its own side's name.

## Known points (they anchor the camera; `photos.json` holds where each stands)

- `nose`: the radome's tip, only in a view near side-on (within about 20 degrees), where it is the outline's foremost point.
- `windscreen_low`, `windscreen_top`: the foot and top of the windscreen on the centre post.
- `windscreen_low_outer_*`, `windscreen_top_outer_*`: the front pane's outer corners, at the post beside the side windows.
- The flight deck has three panes a side: the front pane, then window 2 (opening, its front end pointed), then window 3.
  `deck_window_2_top_aft_*`, `deck_window_2_low_aft_*`; `deck_window_3_low_fore_*`, `deck_window_3_low_aft_*`,
  `deck_window_3_top_aft_*` (where its top edge breaks downward, not its aft edge's top). Mark where the glass's edges
  meet, at the frame's inner edge.
- `door_1_*` to `door_4_*`, counted from the nose: passenger doors 1, 2 and 4 are tall, door 3 (over the wing's trailing
  edge) is narrower to the eye and lower. Corners `top_fore`, `top_aft`, `low_fore`, `low_aft`, fore meaning toward the nose. The corners are rounded: mark where
  the two straight edges' lines meet. Use the door's own seam, not the bright frame or the scuff plate beneath it.
- `window_<number>_*`: the middle of a cabin window, named by its distance from the nose in millimetres. Forward of door 2 the
  first ones counted aft from door 2 are 12565, 12035, 11505, 10975, 10445, 9915, 9398, 8868, 8338, 7808 (one more stands nearer the door, at about 13090:
  leave it out). Aft of door 2: 15745, 16275, 16807, 17340, 17873, 18407, 18937, 19467, a gap, then 20536 and on, 530 apart. Aft of door 3: 36977,
  37507, 38037 and so on, 530 apart, to 44398, the last before door 4. Some are blanked, their outline still faintly
  seen: count them. Mark 6 to 10 spread along the length, and check the count from both ends.
- `fin_tip_trailing`: the fin's top aft corner. `fin_foot_trailing`: where the rudder's trailing edge meets the tail cone.

## Free points (the photos measure them)

- `fin_tip_leading`: where the fin's straight leading edge and its level top would meet.
- `tailcone_end_top`, `tailcone_end_bottom`: the tail cone's aft end, at its top and bottom outline (level views only).
- `tailplane_tip_trailing_*`, `tailplane_tip_leading_*`: the tailplane's tip, its aft corner, and where the leading edge's line
  meets the tip's.
- `winglet_tip_leading_*`, `winglet_tip_trailing_*`: the winglet's top corners. `winglet_foot_leading_*`: where the
  winglet's leading edge leaves the wing's. `winglet_foot_trailing_*`: the trailing corner where wing and winglet meet.
- `track_1_end_*` to `track_4_end_*`: the four long flap track fairings' aft ends, narrow and
  upright, counted from the fuselage out: the middle of the end's height. Not the black pipe trailing behind the third.
- `inlet_top_*`, `inlet_bottom_*`, `inlet_inner_*`, `inlet_outer_*`: the engine inlet lip's extremes, as seen from ahead (inner is
  toward the fuselage). From the side mark only top and bottom, on the lip's foremost edge.
- `fan_exit_top_*`, `fan_exit_bottom_*`: the outer cowl's aft edge. `core_exit_top_*`, `core_exit_bottom_*`: the inner, hot
  nozzle's aft edge. `plug_tip_*`: the tip of the cone at its middle.
- The refuelling pod under each outer wing: `pod_nose_*` (the spinner's tip, where the little turbine's blades meet),
  `pod_shoulder_*` (the front of the pod's fixed skin, just behind the blades, at its lowest point), `pod_tail_*` (the middle of its tail's pale
  dome), `pod_recess_outer_top_*`, `pod_recess_outer_bottom_*`, and `inner` likewise (the dark signal recess in either flank near the
  tail, not the hose's mouth: the middles of its upper and lower edges; outer is the flank away from the fuselage),
  `pod_tunnel_fore_*`, `pod_tunnel_aft_*` (the ends of the hose tunnel's long mouth, seen only from below or behind),
  `pod_pylon_fore_top_*` (where the pylon's leading edge meets the wing), `pod_pylon_fore_low_*` (where it meets the pod),
  `pod_pylon_aft_top_*`, `pod_pylon_aft_low_*` (its trailing edge likewise).
- The boom under the tail: `boom_root` (its pivot, where it leaves the fairing), `boom_fairing_fore`, `boom_fairing_aft`
  (the root fairing's front and aft ends on the belly), `boom_end` (stowed: its aft tip), `boom_nozzle_end` (lowered: the nozzle's tip, the tube run out), `boom_rudder_root_*`,
  `boom_rudder_tip_fore_*`, `boom_rudder_tip_aft_*` (the control surfaces near its end). Say in `note` whether it is stowed or lowered.
- Antennas and lumps, on the centreline unless a side is given, marked where the front edge meets the skin:
  `antenna_top_1`, `antenna_top_2` ... counted from the nose along the crown, `antenna_belly_1` ... along the belly,
  `rail_fore`, `rail_aft` (the ends of the long rail on stanchions on the crown), `receptacle` (the front of the receptacle's hump above and behind the
  flight deck), `beacon_top`, `beacon_belly`. The numbers count every one on the aircraft: where some are hidden, describe the one
  marked in `note` instead of guessing its number, and leave it out of `marks`.
- `gear_nose_hub_*`, `gear_main_fore_hub_*`, `gear_main_aft_hub_*`: the middles of the wheels' hubs on the outer face, near side only; of a
  main pair, the outer wheel's.

## What to write

    {"<photo id>": {"marks": {"<name>": [x, y], ...}, "edges": {...}, "note": "..."}}

Edges, where they stand against sky or a plain background, 8 to 20 points each, on the edge itself: `crown`, `keel`,
`fin_leading`, `fin_trailing`, `wing_leading_*`, `wing_trailing_*`, `winglet_leading_*`, `winglet_trailing_*`, `tailplane_leading_*`,
`tailplane_trailing_*`, `nacelle_top_*`, `nacelle_bottom_*`, `pod_top_*`, `pod_bottom_*`, `boom_top`, `boom_bottom`.
