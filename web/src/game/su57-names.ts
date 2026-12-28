// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What each control in the Su-57's cockpit is called when the pointer rests on it, in
// the player's language: the legends painted beside them are Russian whatever the
// displays show (claude/plans/air-su57.md, decision 4). By joint name; a row of keys
// that do one thing takes one name, under its name without the number.
import type { MessageDescriptor } from '@lingui/core'
import { msg } from '@lingui/core/macro'

const NAMES: Record<string, MessageDescriptor> = {
  // the port pillar and panel
  gear: msg`Landing gear`, gear_release: msg`Landing gear lock override`, headlights: msg`Landing and taxi lights`, beam: msg`High or low light beam`,
  control_reserve: msg`Backup flight controls`, lock_own: msg`Lock friend or foe`, emission_missile: msg`Radar transmitter`, emission_optical: msg`Infrared sensor`,
  manoeuvre: msg`High agility`, stick_manoeuvre: msg`High agility`,
  side_go: msg`Autopilot: hold attitude`, side_gsv: msg`Autopilot: hold altitude`, side_low: msg`Autopilot: hold low altitude`, console_low: msg`Autopilot: hold low altitude`, autopilot_off: msg`Autopilot off`,
  parachute_deploy: msg`Deploy braking parachute`, parachute_release: msg`Release braking parachute`,

  // the up-front panel
  mode_navigation: msg`Navigation`, mode_far_surface: msg`Long range ground attack`, mode_near_surface: msg`Short range ground attack`, mode_near_air: msg`Close air combat`, mode_far_air: msg`Long range air combat`,
  mode_intercept: msg`Intercept`, side_nvd: msg`Intercept`,
  radio: msg`Set radio frequency`, select_left_1: msg`Set radio frequency`, select_right_1: msg`Set radio frequency`, select_left_2: msg`Next mode`, select_right_2: msg`Select weapon`,
  select_left_3: msg`Choose waypoint by number`, select_right_3: msg`Set autopilot altitude`,
  digit: msg`Number key`, correct: msg`Delete last digit`, clear: msg`Delete number`, enter: msg`Enter number`, reset: msg`Cancel number or reset master caution`, designate: msg`Next target`,
  bright_head: msg`Head-up display brightness`, bright_panel: msg`Front panel brightness`, bright_video: msg`Video brightness`, volume_left: msg`Radio 1 volume`, volume_right: msg`Radio 2 volume`,

  // the screens
  display_left_top: msg`Choose page`, display_right_top: msg`Choose page`, display_left_bottom: msg`Page function`, display_right_bottom: msg`Page function`,
  display_left_bright: msg`Display brightness`, display_right_bright: msg`Display brightness`, display_small_bright: msg`Display brightness`,

  // the strips and the starboard pillar
  fire_left: msg`Shut down left engine and put out fire`, fire_right: msg`Shut down right engine and put out fire`,
  annunciator_1: msg`Fuel warning light`, annunciator_2: msg`Hydraulics warning light`, annunciator_3: msg`Generator warning light`, annunciator_4: msg`Fire warning light`,
  fuel_dump: msg`Fuel dump`, pillar_switch: msg`Heating`,

  // refuelling
  probe: msg`Fuel probe`, probe_emergency: msg`Emergency fuel probe extension`, probe_light: msg`Fuel probe light`, probe_valve: msg`Fuel transfer valves`, pedals: msg`Pedal position`,

  // the starboard console
  identify: msg`Transponder identification`, starboard_yellow: msg`Manual guidance`, jamming: msg`Jammer`, stop: msg`Stop jamming`,
  console_a_3: msg`Tactical jettison`, console_a_4: msg`Weapon fuze`, console_a_5: msg`Master arm`, console_a_6: msg`Test lights`,
  console_b_1: msg`Transponder mode`, console_b_3: msg`Transponder identification`, console_b_5: msg`Transponder code reply`, console_b_6: msg`Transponder code`, console_b_7: msg`Transponder code`, console_b_8: msg`Transponder code`,
  console_c_1: msg`Day or night lighting`, console_c_2: msg`Warning light brightness`, console_c_3: msg`Instrument panel lighting`, console_c_4: msg`Flood lighting`, console_c_5: msg`Console lighting`, console_c_6: msg`All displays brightness`, console_c_7: msg`Position lights`,
  side_1_1: msg`Heating`, side_1_2: msg`Heating`, side_2_1: msg`Battery`, side_2_2: msg`Left generator`, side_2_3: msg`Right generator`, side_2_4: msg`Fuel pump`, side_2_5: msg`Fuel pump`, side_2_6: msg`Fuel pump`, side_2_7: msg`Fuel pump`,
  side_2_8: msg`Auxiliary power unit`, side_3_1: msg`Hydraulic system`, side_3_2: msg`Air data probe heating`, side_3_3: msg`Glass heating`, side_3_4: msg`Cabin pressure`, side_3_5: msg`Cabin temperature`, side_3_6: msg`System test`,

  // the port console
  port_oxygen: msg`Oxygen mixture`, port_console_1: msg`Oxygen supply`, port_console_2: msg`G-suit`, port_console_4: msg`Start left engine`, port_console_5: msg`Start right engine`, port_console_6: msg`Auxiliary power unit`, oxygen_emergency: msg`Emergency oxygen`,

  // the canopy, the seat and the hands
  canopy_lever: msg`Canopy`, canopy_jettison: msg`Jettison canopy`, eject: msg`Eject`, harness_lock: msg`Harness lock`, seat_height: msg`Seat height`,
  trigger: msg`Fire weapon`, weapon_release: msg`Release weapon`, stick_button: msg`Select weapon`, trim_vertical: msg`Trim hat`, sensor_control_vertical: msg`Sensor control`, stick_paddle: msg`Autopilot and nosewheel steering release`,
  stick_view: msg`Look around`, throttle_view_vertical: msg`Look around`, throttle_cursor_vertical: msg`Move radar cursor`, throttle_top: msg`Designate`, throttle_paddle_1: msg`Speed brake`, throttle_button_1: msg`Release countermeasures`,
}
const COVER = msg`Safety cover`

// NAMELESS are those whose legend, or place, says nothing we can tell the use of, and
// which do nothing in the game.
export const NAMELESS = [
  'emission_stlp', 'console_nm', 'side_nm', 'side_gd', 'row', 'options', 'receive', 'nozzle_manual', 'pillar_knob', 'console_b_2', 'console_b_4', 'console_b_9', 'console_c_8', 'console_d', 'side_end', 'port_console_3', 'handle',
  'throttle_button_2', 'throttle_paddle_2', 'display_left_port', 'display_left_starboard', 'display_right_port', 'display_right_starboard', 'display_small_top', 'display_small_bottom', 'display_small_port', 'display_small_starboard',
]

// row is a key's name without its number, for one of a row.
export const row = (control: string) => control.replace(/_\d+$/, '')

// name is a control's, or undefined for one that has none.
export const name = (control: string): MessageDescriptor | undefined => (control.endsWith('_guard') ? COVER : (NAMES[control] ?? NAMES[row(control)]))
