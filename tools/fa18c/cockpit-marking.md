# Marking the F/A-18C's cockpit photos

The names and rules for marking the instrument panel on the cockpit photos (`cockpit-photos.json`, solved as the
exterior's are: `../verify/README.md` steps 4 and 5). The bundle solves each photo's camera from the anchors
(points the exterior's own photo match fixes) and triangulates every other mark from the photos that see it.
Accuracy matters more than coverage: a wrong mark is worse than a missing one. Aim for 3 px at full resolution.

Read pixels with the grid crop, coarse to find a feature, fine to read it, and again with the candidate drawn
on before recording it:

    python3 -I ../verify/crop.py references/photos/cockpit/FILE x0 y0 x1 y1 STEP OUT.jpg [WIDTH] [x,y:label ...]

## Sides and words

- `left` and `right` are the pilot's own, seated and facing forward: in a photo taken from behind the seat they
  are the photo's left and right; in one taken from the right sill looking across, the near side is the right.
- `top` and `bottom` are as the panel stands in the jet (up is up), whatever the camera's roll.
- A module's corners are its front face's outer corners: the four corners of the plate or bezel that faces the
  pilot, not of its mounting or the hole it sits in. Where a corner is chamfered or rounded, mark where the two
  straight edges would meet if extended, and say so in the photo's notes.
- A button, key or light: the centre of its face (the lit cap), not of the hole round it.
- A knob: the centre of its top face (the axis), not of its skirt.
- A dial: the centre of the dial (where the needles pivot); its bezel's centre where the needles are hidden.

## Anchors (fixed by the exterior; mark wherever seen, they set each camera)

- `hud_top_left`, `hud_top_right`: the HUD frame's top outer corners, where each post meets the frame's top bar
  (the frame is the black open box round the combiner glass, two posts rising from the panel top).
- `hud_foot_left`, `hud_foot_right`: where each HUD post's outer edge meets the top of the box below it.
- `windscreen_top`: the top of the windscreen's aft arch (the heavy frame between the fixed windscreen and the
  canopy) on the centreline, its inner (aft) edge's highest point. With the canopy shut it is the bow's.
- `bow_top`: the same arch's top on the centreline when the canopy is shut; leave it out when the canopy is
  raised (the bow lifts with the canopy).
- `windscreen_foot_left`, `windscreen_foot_right`: where the arch's inner edge meets the cockpit's sill on that
  side, its lowest point. The two stand about 31 in apart, so they set the photos' scale across the panel: mark
  them wherever seen.

## Traces

An edge with no corners to mark (a curved lip, a panel's lower edge) is traced: a polyline of points along it in
full-resolution pixels, a point every 30-60 px and closer on bends, from the end named first to the end named
last. Trace only where the edge is seen; where something hides part of it, end the trace and start another under
the same name (a trace is a list of polylines). Record traces beside the marks as `"traces": {"name": [[[x, y],
...], ...]}`, and check each by drawing it on the crop.

## Glareshield and HUD

- `glareshield_left`, `glareshield_right` (traces): the glareshield's aft edge, the lip of the hood over each DDI,
  where its padded top turns under: from its inboard end beside the HUD, outboard over the DDI and down its outer
  side to where it meets the cockpit's side. Trace the edge's outline as it stands against what lies below or
  behind it.
- `glareshield_inner_left` / `_right`: the lip's inboard end, where it meets the HUD or the box under it;
  `glareshield_foot_left` / `_right`: its outboard lower end, where it meets the sill or the side panel.
- The HUD frame is two posts rising from the HUD's body, each an open frame of an outer and an inner leg, with
  two glass plates between them, each a hexagon: a level top edge, chamfered corners down to the posts, and sides
  along the posts. The forward plate is the larger and rises higher.
- `hud_inner_foot_left` / `_right`: where each post's inner leg's inboard edge meets the box or body below it.
- `hud_glass_front_top_left` / `_right`: the forward plate's top edge's two ends, where it turns into the chamfers;
  `hud_glass_front_side_left` / `_right`: where its chamfer meets the post, the chamfer's lower end.
- `hud_glass_back_top_left` / `_right` and `hud_glass_back_side_left` / `_right`: the same on the aft plate.
- Mark a glass corner on the plate's own edge (seen as a thin grey or bright line), not where it seems to meet
  something behind it; say in the notes which plate a line belongs to where both are seen.

## Upper panel

- `camera_top_left` / `_right`, `camera_bottom_left` / `_right`: the box under the HUD and above the UFC (on later
  jets carrying GO and NO GO lights and a BIT button; on some a plain box, on others a selector panel): its aft
  face's corners. Its controls: `camera_test` (the BIT button), `camera_pass` (GO light), `camera_fail` (NO GO
  light). The camera on top of it, a short cylinder: `camera_head_left`, `camera_head_right`, the centres of its
  two end faces as the pilot sees them, left and right.
- `panel_bottom` (trace): the upper panel's lower edge, the black panel's edge where it meets the lower panels or
  the ledge under the DDIs, from the left DDI's outboard side to the right's, wherever seen.
- `upfront_top_left` / `_right`, `upfront_bottom_left` / `_right`: the UFC's front face (the black panel with
  the keypad in its middle, the five option windows on its right, and the row of function buttons A/P, IFF,
  TCN, ILS, D/L, BCN, ON/OFF along its bottom): its outer corners.
- `upfront_key_1`, `upfront_key_3`, `upfront_key_7`, `upfront_key_9`, `upfront_key_clear`,
  `upfront_key_enter`: the keypad's keys 1, 3, 7, 9, CLR and ENT. A photo that reads the keypad square on (from
  the seat) marks every key: also `upfront_key_2`, `_4`, `_5`, `_6`, `_8`, `upfront_key_0`.
- `upfront_option_1` ... `upfront_option_5`: the five option select buttons, top to bottom (the round buttons
  left of the option windows).
- `upfront_autopilot`, `upfront_identification`, `upfront_navigation`, `upfront_landing`, `upfront_link`,
  `upfront_beacon`, `upfront_power`: the function buttons A/P, IFF, TCN, ILS, D/L, BCN and ON/OFF.
- `upfront_identify` (I/P), `upfront_direction` (ADF switch, its pivot), `upfront_emission` (EMCON),
  `upfront_brightness` (BRT knob), `upfront_volume_1`, `upfront_volume_2` (the COMM 1 and COMM 2 volume knobs,
  left and right of the keypad), `upfront_channel_1`, `upfront_channel_2` (the large channel knobs below the
  UFC at its lower left and right corners).
- `display_left_top_left` / `_right`, `display_left_bottom_left` / `_right`: the left DDI bezel's outer
  corners. Likewise `display_right_*`.
- `display_left_screen_top_left` / `_right`, `display_left_screen_bottom_left` / `_right`: the corners of the
  left DDI's glass (the dark display window). Likewise `display_right_screen_*`.
- The DDIs' twenty pushbuttons, five on each side of the bezel: `display_left_button_top_1` ...
  `display_left_button_top_5` (top row, left to right), `display_left_button_bottom_1` ... `_5` (bottom row, left
  to right), `display_left_button_side_left_1` ... `_5` (left column, top to bottom),
  `display_left_button_side_right_1` ... `_5` (right column, top to bottom). Likewise `display_right_button_*`.
  An oblique photo marks only the ends of each row (`_1` and `_5`); a square-on photo marks all twenty.
- `display_left_selector` (the brightness selector OFF/NIGHT/DAY at the bezel's top), `display_left_brightness`
  (BRT knob, the bezel's lower left corner), `display_left_contrast` (CONT knob, lower right). Likewise
  `display_right_*`.
- `symbology_top_left` / `_right`, `symbology_bottom_left` / `_right`: the HUD control panel's face, below the
  UFC (REJ, SYM BRT, DAY/NIGHT, BLK LVL, BAL, AOA INDEXER, ALT BARO/RDR, ATT INS/AUTO/STBY). Its controls:
  `symbology_reject`, `symbology_brightness`, `symbology_mode`, `video_mode`, `video_black`, `video_balance`,
  `indexer_brightness`, `altitude_source`, `attitude_source` (each knob's centre or each toggle's pivot, where
  the bat leaves the panel).
- `arm_top_left` / `_right`, `arm_bottom_left` / `_right`: the master arm panel (left of the left DDI: FIRE
  EXTGH, A/A, A/G, MASTER ARM, EMERG JETT). Its controls: `extinguisher`, `mode_air`, `mode_ground`,
  `master_arm` (toggle pivot), `jettison_emergency` (the large round button).
- `warning_left_top_left` ... `_bottom_right`: the panel of lights above the master arm panel and left of the
  HUD, under the glareshield (left FIRE light and the caution lights). Its controls: `fire_left` (the FIRE
  light's centre), `master_caution`.
- `warning_right_top_left` ... `_bottom_right`: the matching panel right of the HUD (right FIRE, APU FIRE,
  LOCK/SHOOT). Its controls: `fire_right`, `fire_auxiliary`, and the LOCK and SHOOT lights `lock`, `shoot`.
- `spin_top_left` ... `_bottom_right`: the panel right of the right DDI (IR COOL, HMD, SPIN with its striped
  guard). Its controls: `seeker_cooling`, `helmet_brightness`, `spin_recovery` (the switch's pivot; with the
  guard down mark the guard's hinge as `spin_recovery_guard`).

## Lower panel

- `indicator_top_left` ... `_bottom_right`: the IFEI's front face (the engine and fuel readout below the left
  DDI, its two windows lit green or orange). Its buttons: `indicator_mode`, `indicator_quantity`, `indicator_up`,
  `indicator_down`, `indicator_zone`, `indicator_timer`.
- `recorder_top_left` ... `_bottom_right`: the VIDEO RECORD panel (two toggles, HUD/LDDI or HUD/RDDI and
  MAN/OFF/AUTO, on later jets below the left DDI): its face's corners; its toggles `recorder_source` and
  `recorder_mode` (each pivot).
- `lower_left_top_left` ... `_bottom_right`: the grey panel below the left DDI that carries the IFEI, its face's
  outer corners; `lower_right_top_left` ... `_bottom_right`: likewise the grey panel right of the AMPCD that
  carries the standby instruments.
- `display_centre_*`: the AMPCD (the colour display below the UFC, the largest of the three), named as the DDIs
  are: bezel corners, screen corners, the twenty buttons (`display_centre_button_top_1` ...), and its four
  rockers at the bezel's corners: `display_centre_range` (upper left, NGT/DAY), `display_centre_symbology`
  (upper right), `display_centre_gain` (lower left), `display_centre_contrast` (lower right), and its OFF/BRT
  knob `display_centre_brightness`. The HDG and CRS switches just outside its upper corners: `heading_set`,
  `course_set`.
- The standby instruments right of the AMPCD, each its dial's centre: `standby_attitude` (the ball, with its
  cage knob below right: `standby_attitude_cage`), `azimuth` (the radar warning scope, a round screen with
  range rings), `standby_airspeed`, `standby_altimeter`, `standby_climb` (vertical speed). Name a dial only
  where its face reads clearly; say which you could not tell apart.
- Each standby instrument's front, to scale the panel by (their cases are standard sizes): for
  `standby_attitude`, `azimuth`, `standby_airspeed`, `standby_altimeter`, `standby_climb` and `clock`, the
  bezel's outer edge where it crosses the dial's horizontal and vertical lines through its centre:
  `<name>_bezel_left`, `_bezel_right`, `_bezel_top`, `_bezel_bottom`; the glass window's edge the same way:
  `<name>_window_left` ... `_window_bottom`; and where the case has a square flange round the bezel, its
  corners: `<name>_flange_top_left`, `_flange_top_right`, `_flange_bottom_right`, `_flange_bottom_left`.
  Left, right, top and bottom are the dial's own as it stands on the panel, not the photo's.
- `gear_handle`: the landing gear handle's wheel-shaped grip, its centre (left vertical panel, left of the
  IFEI); `jettison_select`: the SELECT JETT knob's centre; `brake_handle`: the emergency and parking brake
  handle's grip (lower left, often yellow and black).
- `vertical_left_top_left` ... `_bottom_right`: the left vertical panel's face (the panel with the gear handle,
  angled toward the pilot), where its corners show.
- `hook_handle`: the arresting hook handle's grip (right vertical panel); `wing_fold`: the wing fold handle.
- `vertical_right_top_left` ... `_bottom_right`: the right vertical panel's face (below the hook handle, on the
  right of the knee well, the left vertical panel's mirror), where its corners show. Its dials:
  `vertical_right_dial_1`, the upper one under the hook handle in its own dark square case;
  `vertical_right_dial_2`, the round HYD PRESS dial below it. `vertical_right_cooling`: the AV COOL switch's pivot.
- The centre pedestal: the narrow plate between the knees under the centre display, carrying the ECM JETT button,
  the dispenser and ECM switches and a CABIN PRESS ALT dial. `pedestal_top_left` ... `_bottom_right`: its face's
  outer corners; `pedestal_jettison`: the ECM JETT button's face; `pedestal_pressure`: the cabin pressure dial's
  centre; `pedestal_dispenser`: the DISPENSER switch's pivot.

## Stick, seat and consoles

- The stick, top down: the crown, a thin guard hoop arching up and forward over a cluster of switches (the trim
  switch, a round disc lettered NOSE DOWN on the right; a castle-shaped switch in the middle; the red weapon
  release button on the left); the grip, black, waisted under the crown and full in the hand below, curving
  forward as it falls; a chrome or metal collar ring where the grip meets the shaft, often with a small label; the
  shaft (often carrying a printed part number) running down to a round fitting or boot at the floor.
- `stick_top`: the guard hoop's highest point as the jet stands (where it crosses the grip's centre line).
  `stick_release`: the red weapon release button's middle. `stick_trim`: the middle of the NOSE DOWN disc.
- `stick_side`: the second red button, lower on the grip's left side. `stick_trigger`: the trigger's middle, on
  the grip's front below the crown.
- `stick_neck`: the middle of the collar ring where the grip meets the shaft. `stick_base`: the middle of the
  shaft where it enters the round fitting or boot at the floor.
- `stick_left`, `stick_right` (traces): the grip's outline on each side as the photo sees it, from the neck up and
  over the crown, wherever the outline stands against something behind it.
- `ejection_handle_left`, `ejection_handle_right`: the ends of the seat's ejection handle (the yellow and black
  loop between the pilot's knees) where it leaves the seat; `ejection_handle_top`: its loop's top.
- `seat_front_left`, `seat_front_right`: the seat pan's front corners (its cushion's front edge where it meets the
  bucket's sides); `seat_back_left`, `seat_back_right`: the bucket's sides' top aft corners where the backrest
  starts; `headbox_top_left`, `headbox_top_right`: the headbox's top front corners (the exterior's photo match
  places them too).
- `console_left_front_inner`, `console_left_front_outer`, `console_left_back_inner`, `console_left_back_outer`: the
  left console's top surface's corners (inner is toward the seat). Likewise `console_right_*`.
- `console_left_<title>_<front|back>_<inner|outer>` (and `console_right_...`): a corner of one of the titled
  control panels in a row along a console's top (ELEC, ECS, FCS, FUEL, LIGHTS and so on), the title in lower case,
  its first word; front is toward the instrument panel. The same panel takes the same name in every photo; say in
  the notes which titles you used and their order from the front.
- `console_left_inner`, `console_left_outer`, `console_right_inner`, `console_right_outer` (traces): the console
  top's inboard and outboard edges.
- `wall_left_foot`, `wall_right_foot` (traces): where the side wall between the sill and the console meets the
  console. Where that is the console's outer edge, trace it once, as the console's.
- `wall_left_<legend>`, `wall_right_<legend>`: a light, button or switch on a side wall, the centre of its face
  (its legend's first word in lower case), such as the canopy switch on the right wall (`wall_right_canopy`).
- `throttle_left`, `throttle_right`: the middle of each throttle grip's top; `throttle_base`: the middle of the
  quadrant's slot where the levers leave it, at its forward end.
- `sill_left` (trace), `sill_right` (trace): the cockpit's side sill's inner top edge, from the windscreen's foot
  aft as far as seen.
- `pedal_left`, `pedal_right`: the middle of each rudder pedal's face, where the boot's ball rests.

## Per photo

Give each photo's marks as `{"name": [x, y]}` in full-resolution pixels, and beside them its `notes`: the
canopy open or shut, anything chamfered or rounded you extended, any name you were unsure of and why, and the
names you looked for and could not find (hidden, out of frame, too dark, or a different panel on this jet).
