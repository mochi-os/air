// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The J-20's cockpit at work (claude/plans/air-j20.md, Cockpit): its switches tied to
// the game's, and which lamps are lit. Its screens, head-up display and helmet show
// nothing yet, so the buttons that page through them, the up-front keys among them,
// only move.
//
// Every control's place and purpose is guessed: no source open to us shows the
// consoles.
import './chinese' // its legends' characters, without which the first of them stops the cockpit being fitted
import type { Points } from './cockpit'
import { model as named } from './j20'
import { ordered, type Caution, type Cockpit, type Flight, type Game, type Station, type Wire } from './station'

// SAME are the controls that run as the game's of the same name does.
const SAME = [
  'fire_left', 'fire_right', 'extinguisher', 'master_caution', 'mode_air', 'mode_ground', 'gear_handle', 'gear_silence', 'jettison_emergency', 'lights_landing',
  'standby_altimeter_set', 'symbology_brightness', 'flight_reset', 'trim_rudder', 'trim_takeoff', 'volume_weapon', 'volume_warning', 'volume_navigation',
  'lights_instrument', 'lights_console', 'lights_flood', 'lights_formation', 'lights_position', 'lights_mode', 'sensor_inertial', 'sensor_radar', 'threat_power',
  'throttle_speedbrake', 'throttle_dispense', 'throttle_cage', 'throttle_designator_lateral', 'throttle_designator_longitudinal', 'throttle_left_lift', 'throttle_right_lift',
  'stick_trigger', 'stick_paddle', 'stick_release', 'stick_trim_lateral', 'stick_trim_longitudinal', 'stick_sensor_lateral', 'stick_sensor_longitudinal', 'stick_weapon', 'stick_undesignate',
  'seat_ejection', 'seat_safety', 'seat_bucket', 'upfront_emission',
] as const

// TURNED are the switches whose positions stand in another order: for each of this
// one's, from the lower or the first, the game's (engine.ts pit_wiring).
export const TURNED: Readonly<Record<string, readonly number[]>> = {
  master_arm: [1, 0], // safe, arm
  attitude_source: [2, 1, 0], // standby, automatic, inertial
  brake_skid: [1, 0], // off, on
  fuel_probe: [2, 1, 0], // emergency, retract, extend
  fuel_dump: [1, 0], // off, dump
  auxiliary_power: [1, 0], // off, on
  engine_crank: [0, 1, 2], // left, off, right
  canopy_switch: [2, 1, 0], // close, hold, open
  antenna_radio: [2, 1, 0], // lower, automatic, upper
  radio_guard: [1, 0], // off, on
  battery: [2, 1, 0], // emergency, off, on
  generator_left: [1, 0], // off, on
  generator_right: [1, 0],
  ground_power_external: [2, 1], // off, on
  lights_strobe: [2, 1, 0], // dim, off, bright
  bleed_air: [3, 2, 1, 0], // the left alone, both, the right alone, off
  ice_engine: [1, 0], // off, on
  sensor_infrared: [2, 1, 0], // off, standby, on
  sensor_laser: [1, 0], // safe, armed
  jammer_mode: [0, 1, 3, 4], // off, standby, receive, transmit
  dispenser_mode: [2, 1, 0], // off, on, bypass
  recorder_mode: [1, 0], // off, on
}

// wired ties the controls to the game; now is the flight as last told, null before the
// first frame. A control left out moves only itself.
export function wired(game: Game, now: () => Flight | null): Record<string, Wire> {
  const theirs = game.wires, wires: Record<string, Wire> = {}
  for (const name of SAME) if (theirs[name]) wires[name] = theirs[name]
  for (const [name, order] of Object.entries(TURNED)) if (theirs[name]) wires[name] = ordered(theirs[name], order)
  const push = (press: () => void): Wire => ({ press })

  wires.fuel_wing = ordered(theirs.fuel_external_wing ?? {}, [2, 1, 0]) // the four tanks under the wing: stop, normal, before all else
  wires.volume_voice = theirs.upfront_volume_1 ?? {}
  wires.bay_doors = game.doors ?? {} // close, automatic, open
  const parachute = theirs.parachute_handle, out = () => parachute?.read?.() ?? 0 // in, called for, gone
  wires.parachute_handle = { read: () => (out() ? 0 : 1), set: (value) => { if (out() === (value === 0 ? 0 : 1)) parachute?.press?.() } } // deploy, stow
  wires.parachute_release = push(() => { if (out() === 1) parachute?.press?.() })
  wires.brake_parking = { // on, off: the game's is a handle, turned to park and put away
    read: () => (theirs.brake_handle_twist?.read?.() ? 0 : 1),
    set: (value) => (value === 0 ? theirs.brake_handle_twist : theirs.brake_handle)?.set?.(value === 0 ? 1 : 0),
  }
  wires.canopy_jettison = { read: () => theirs.canopy_jettison?.read?.() ?? 0, set: (value) => { if (value === 1) theirs.canopy_jettison?.pull?.() } }
  wires.lights_test = push(() => theirs.lights_test?.set?.(0))
  wires.standby_attitude_cage = push(() => theirs.standby_attitude_cage?.set?.(1))
  wires.seat_height = { read: () => 1 + Math.sign(theirs.seat_height?.read?.() ?? 0), act: (way) => theirs.seat_height?.act?.(way), set: (value) => { if (value !== 1) theirs.seat_height?.act?.(value - 1) } }
  wires.mode_navigation = push(() => { // the game has no key for it: the mode in use, pressed again, falls back to it
    const mode = now()?.mode ?? 'navigation'
    if (mode !== 'navigation') game.act(mode === 'ground' ? 'mode.ground' : 'mode.air')
  })
  wires.upfront_autopilot = push(() => game.hold(now()?.autopilot.on ? '' : 'attitude'))
  wires.upfront_throttle = push(() => game.act('atc'))
  return wires
}

const BAYS = ['bay.main', 'bay.left.door', 'bay.right.door']

// lit is the lamps on now, of all there are. The test lights every one, the battery
// alone keeps them.
export function lit(flight: Flight, all: Iterable<string>, wires: Readonly<Record<string, Wire>> = {}): Set<string> {
  if (!flight.power.battery && !flight.power.main) return new Set()
  if (flight.lights.test) return new Set(all)
  const has = (...names: Caution[]) => flight.cautions.some((one) => names.includes(one.name))
  const down = (leg: Caution) => flight.gear > 0.98 && !has(leg)
  const on: Record<string, boolean> = {
    auxiliary_ready: flight.auxiliary > 0.98,
    display_ready: flight.power.main,
    display_fault: !flight.power.main || has('computer_one', 'computer_two'),
    extinguisher: ['fire_left', 'fire_right'].some((name) => !!wires[name]?.read?.()), // ready once an engine is cut off
    fire_left: has('engine_fire_left'),
    fire_right: has('engine_fire_right'),
    gear_nose: down('gear_nose'),
    gear_left: down('gear_left'),
    gear_right: down('gear_right'),
    gear_warning: (flight.gear > 0.02 && flight.gear < 0.98) || flight.alarm === 'gear' || has('gear_nose', 'gear_left', 'gear_right'),
    master_caution: flight.caution,
    threat_power: flight.power.main,
    warning_bay: BAYS.some((name) => flight.drive(name) > 0.02),
    warning_missile: flight.alarm === 'missile' || flight.threats.some((threat) => threat.level === 'launch'),
    warning_probe: flight.drive('probe') > 0.02,
    warning_terrain: flight.alarm === 'terrain',
  }
  return new Set([...all].filter((name) => on[name]))
}

export function start(game: Game, points: Points): Station {
  let last: Flight | null = null
  const wires = wired(game, () => last), lamps = Object.keys(points.cockpit.lamps ?? {})
  return { wires, faces: [], lamps: (flight) => lit(flight, lamps, wires), step: (flight) => { last = flight } }
}

const documents = import.meta.glob<Points>('../assets/j20-cockpit{,-new}.json', { import: 'default', eager: true })
const document = (documents['../assets/j20-cockpit.json'] ?? documents['../assets/j20-cockpit-new.json']) as Points | undefined
const model = named('j20-cockpit')
// cockpit is the jet's, once tools/j20 has built it.
export const cockpit: Cockpit | null = document && model ? { model, points: document, languages: ['chinese', 'english'], start: (game) => start(game, document) } : null
