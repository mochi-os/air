// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The naval J-35's cockpit at work (claude/plans/air-j35.md, The detailed cockpit): its
// controls over the game's, its lamps, and its displays and head-up display given what
// the game tells every cockpit (station.ts).
import { airframe } from './airframes'
import type { Points } from './cockpit'
import { built } from './j35'
import * as hud from './j35hud'
import * as screens from './j35screens'
import { ordered, type Caution, type Cockpit, type Entry, type Face, type Flight, type Game, type Hold, type Station, type Wire } from './station'

// ORDERS is the game's position for each of a switch's own, for those that run
// another way from the F/A-18C's. The J-35's count from the lowest or aftmost up
// and from left to right (tools/j35 kit.py), and each is lettered in that order in
// tools/j35 interior.json. The rest that share a name share its order.
export const ORDERS: Readonly<Record<string, readonly number[]>> = {
  antenna_radio: [2, 1, 0], // lower, automatic, upper
  attitude_source: [2, 1, 0], // standby, automatic, inertial
  auxiliary_power: [1, 0], // off, on
  battery: [2, 1, 0], // emergency, off, on
  bleed_air: [0, 3, 2, 1], // off, left, both, right: the F/A-18C's name the side shut
  brake_skid: [1, 0], // off, on
  canopy_switch: [2, 1, 0], // close, hold, open
  dispenser_mode: [2, 1, 0], // off, on, bypass
  flap: [2, 1, 0], // full, half, automatic
  fuel_dump: [1, 0], // off, on
  fuel_probe: [2, 1, 0], // emergency, retract, extend
  fuel_wing: [0, 1, 1], // stop, normal, and a third the game has nothing for
  generator_left: [1, 0], // off, on
  generator_right: [1, 0],
  ground_power_external: [2, 1], // off, on
  ice_engine: [1, 0], // off, on
  jammer_mode: [0, 1, 3, 4], // off, standby, receive, transmit
  launch_bar_switch: [1, 0], // extend, retract
  lights_strobe: [2, 1, 0], // dim, off, bright
  master_arm: [1, 0], // safe, arm
  radio_guard: [1, 0], // off, on
  sensor_infrared: [2, 1, 0], // off, standby, on
  sensor_laser: [1, 0], // safe, arm
  symbology_mode: [1, 0], // night, day
}

// SAME is every other control with the F/A-18C's name, positions and order.
export const SAME: readonly string[] = [
  'altitude_source', 'course_set', 'engine_crank', 'gear_handle', 'heading_set', 'hook_handle', 'lights_landing', 'lights_mode', 'recorder_mode', 'seat_ejection', 'seat_safety', 'sensor_inertial',
  'sensor_radar', 'stick_weapon', 'throttle_left_lift', 'throttle_right_lift', 'throttle_speedbrake', 'wing_fold',
  // buttons, knobs and what the hand holds
  'extinguisher', 'fire_left', 'fire_right', 'flight_reset', 'gear_silence', 'helmet_brightness', 'jettison_emergency', 'lights_console', 'lights_flood',
  'lights_formation', 'lights_instrument', 'lights_position', 'master_caution', 'mode_air', 'mode_ground', 'standby_altimeter_set',
  'stick_paddle', 'stick_release', 'stick_sensor_lateral', 'stick_sensor_longitudinal', 'stick_trigger', 'stick_trim_lateral',
  'stick_trim_longitudinal', 'stick_undesignate', 'symbology_brightness', 'throttle_cage', 'throttle_designator_lateral',
  'throttle_designator_longitudinal', 'trim_rudder', 'trim_takeoff', 'volume_navigation', 'volume_warning', 'volume_weapon',
]

// pressed is a switch of the game's worked by a button: in while the switch stands
// anywhere but at rest, and each push takes it to the next of round.
export function pressed(wire: Wire, rest: number, round: readonly number[]): Wire {
  const at = () => Math.round(wire.read?.() ?? rest)
  return {
    read: () => (at() === rest ? 0 : 1),
    ...(wire.set && { press: () => wire.set?.(round[(round.indexOf(at()) + 1) % round.length]) }),
  }
}

// controls is what the J-35's own controls do, by joint. One the game lacks is left
// out and moves only itself.
export function controls(game: Pick<Game, 'wires'>): Record<string, Wire> {
  const out: Record<string, Wire> = {}
  for (const name of SAME) if (game.wires[name]) out[name] = game.wires[name]
  for (const [name, order] of Object.entries(ORDERS)) if (game.wires[name]) out[name] = ordered(game.wires[name], order)
  const button = (name: string, rest: number, round: readonly number[]) => {
    if (game.wires[name]) out[name] = pressed(game.wires[name], rest, round)
  }
  button('lights_test', 1, [1, 0]) // the F/A-18C's is held at its first position for as long as a hand would
  button('standby_attitude_cage', 0, [0, 1])
  button('throttle_dispense', 1, [1]) // worked by the dispense keys, forward or aft
  button('upfront_direction', 1, [1, 0, 2]) // off, the first radio, the second
  const parked = game.wires.brake_handle_twist, handle = game.wires.brake_handle
  if (parked && handle) // on, off: the game's is a handle, turned to park and put away
    out.brake_parking = { read: () => (parked.read?.() ? 0 : 1), set: (value) => (value === 0 ? parked.set?.(1) : handle.set?.(0)) }
  const seat = game.wires.seat_height
  if (seat) out.seat_height = { read: () => 1 + Math.sign(seat.read?.() ?? 0), act: (way) => seat.act?.(way), set: (value) => { if (value !== 1) seat.act?.(value - 1) } } // down, still, up
  return out
}

// LAMPS are its warning lights and lit buttons, by their names in the points file.
export const LAMPS = [
  'attack_fast', 'attack_slow', 'attack_speed', 'auxiliary_ready', 'caution_battery', 'caution_bays', 'caution_brake', 'caution_canopy',
  'caution_controls', 'caution_fuel', 'caution_generator_left', 'caution_generator_right', 'caution_hydraulic', 'caution_inertial', 'caution_seat',
  'caution_wings', 'extinguisher', 'fire_left', 'fire_right', 'gear_left', 'gear_nose', 'gear_right', 'gear_warning', 'hook_light',
  'launch_bar_light', 'master_caution', 'mode_air', 'mode_ground', 'threat_power', 'warning_gear', 'warning_jamming', 'warning_lock',
  'warning_missile', 'warning_stall', 'warning_terrain', 'warning_wave',
] as const
export type Lamp = (typeof LAMPS)[number]

// Told is what the lamps read of the jet, and handles where its controls stand: the
// gear's and the hook's handles down, a fire button in, the warning receiver on.
export type Told = Pick<Flight, 'time' | 'lights' | 'power' | 'caution' | 'cautions' | 'mode' | 'gear' | 'grounded' | 'alarm' | 'drive' | 'auxiliary' | 'alpha' | 'landing' | 'threats' | 'countermeasures' | 'hydraulics'>
export interface Handles { gear: boolean; hook: boolean; secured: boolean; receiver: boolean }

const FLASH = 1.1 // s: the gear warning's, on for its first half
const D = Math.PI / 180
const ONSPEED = airframe('j35').approach?.alpha ?? 11 // degrees: how it is flown to the ship

// lit is the lamps lit now, guessed from the F/A-18C's, as the lamps themselves are.
export function lit(flight: Told, handles: Handles): Lamp[] {
  if (!flight.power.battery && !flight.power.main) return []
  if (flight.lights.test) return [...LAMPS]
  const wrong = new Set<Caution>(flight.cautions.map((caution) => caution.name))
  const down = (leg: 'gear_nose' | 'gear_left' | 'gear_right') => flight.gear > 0.98 && !wrong.has(leg)
  const locked = down('gear_nose') && down('gear_left') && down('gear_right')
  const hook = flight.drive('hook'), open = (...drives: string[]) => drives.some((drive) => flight.drive(drive) > 0.02)
  const approach = flight.gear > 0.98 && !flight.grounded, off = flight.alpha / D - ONSPEED
  const gear = flight.alarm === 'gear' ? flight.time % FLASH < FLASH / 2 : handles.gear ? !locked : flight.gear > 0.02
  const on: Record<Lamp, boolean> = {
    attack_fast: approach && off < -0.7,
    attack_slow: approach && off > 0.7,
    attack_speed: approach && Math.abs(off) < 1.2, // two at once a little off the speed
    auxiliary_ready: flight.auxiliary >= 1,
    caution_battery: wrong.has('battery'),
    caution_bays: open('bay.left', 'bay.right'),
    caution_brake: wrong.has('brake_parking'),
    caution_canopy: wrong.has('canopy') || open('canopy'),
    caution_controls: wrong.has('flight_controls') || wrong.has('mechanical'),
    caution_fuel: wrong.has('fuel_low') || wrong.has('fuel_bingo'),
    caution_generator_left: wrong.has('generator_left') || wrong.has('generators'),
    caution_generator_right: wrong.has('generator_right') || wrong.has('generators'),
    caution_hydraulic: flight.hydraulics.some((pressure) => pressure < 0.5),
    caution_inertial: wrong.has('inertial') || wrong.has('position'),
    caution_seat: wrong.has('seat'),
    caution_wings: wrong.has('wing_unlocked') || open('fold'),
    extinguisher: handles.secured,
    fire_left: wrong.has('engine_fire_left'),
    fire_right: wrong.has('engine_fire_right'),
    gear_nose: down('gear_nose'),
    gear_left: down('gear_left'),
    gear_right: down('gear_right'),
    gear_warning: gear,
    hook_light: Math.abs(hook - (handles.hook ? 1 : 0)) > 0.02 || (handles.hook && flight.grounded),
    master_caution: flight.caution,
    mode_air: flight.mode === 'missile' || flight.mode === 'gun',
    mode_ground: flight.mode === 'ground',
    threat_power: handles.receiver && flight.power.main,
    launch_bar_light: flight.drive('bar') > 0.5,
    warning_gear: gear,
    warning_jamming: flight.countermeasures.jamming,
    warning_lock: flight.threats.some((threat) => threat.level !== 'search'),
    warning_missile: flight.alarm === 'missile' || flight.threats.some((threat) => threat.level === 'launch'),
    warning_stall: flight.alarm === 'stall',
    warning_terrain: flight.alarm === 'terrain',
    warning_wave: approach && !!flight.landing && flight.landing.up < -0.7 * D && flight.time % 0.5 < 0.3, // too low on the beam
  }
  return LAMPS.filter((lamp) => on[lamp])
}

// after is the one that stands so many places on in a round, or the first.
function after<T>(list: readonly T[], at: number, by = 1): T | undefined {
  return at < 0 ? list[0] : list[(at + by + list.length) % list.length]
}

// perform does what a display's key asks of the jet (j35screens press and pick).
export function perform(game: Game, f: Flight, ask: string): void {
  const [what, name = ''] = ask.split(':'), by = Number(name)
  if (what === 'weapon') game.select(name)
  else if (what === 'act') game.act(name)
  else if (what === 'hold') game.hold(name as Hold | '')
  else if (what === 'load') game.clear()
  else if (what === 'caution') game.wires.master_caution?.press?.()
  else if (what === 'jammer') game.wires.jammer_mode?.set?.(f.countermeasures.jamming ? 1 : 4)
  else if (what === 'floor') game.enter('floor', Math.max(0, Math.round(f.floor / 10) * 10 + by))
  else if (what === 'pressure') game.enter('pressure', Math.round(f.pressure) + by)
  else if (what === 'bingo') game.enter('bingo', Math.max(0, Math.round(f.fuel.bingo / 100) * 100 + by))
  else if (what === 'waypoint') {
    const next = after(f.route, f.route.findIndex((one) => one.number === f.steer?.number), by)
    if (next) game.steer(next.number)
  } else if (what === 'target') {
    const list = f.contacts.filter((one) => one.kind !== 'friend' && !!one.ship === (f.mode === 'ground')).sort((a, b) => a.range - b.range), next = after(list, list.findIndex((one) => one.chosen))
    if (next) game.choose(next.name)
  }
}

// enter hands over the number typed on the up-front panel.
export function enter(game: Game, view: screens.View, f: Flight): void {
  if (!view.typed) return
  const number = screens.value(view.typed, f.variation), place = view.typed.place
  let taken = number !== null
  if (number !== null && place === 'waypoint') {
    taken = f.route.some((one) => one.number === number)
    if (taken) game.steer(number)
  } else if (number !== null) taken = game.enter(place as Entry, number)
  view.typed = taken ? null : { ...view.typed, wrong: true }
}

const share = (v: number) => Math.min(Math.max(v, 0), 1)

// wired is every control's wire: those the game holds (controls), the displays' and the
// up-front panel's keys, and what the hands, the feet and the pressures move. seen
// gives the last frame's state.
export function wired(game: Game, view: screens.View, seen: () => Flight | null): Record<string, Wire> {
  const w = controls(game), theirs = game.wires
  const push = (name: string, press: (f: Flight) => void) => void (w[name] = { press: () => { const f = seen(); if (f) press(f) } })
  const shows = (name: string, read: (f: Flight) => number) => void (w[name] = { read: () => { const f = seen(); return f ? read(f) : 0 } })
  shows('stick_pitch', (f) => f.stick.aft)
  shows('stick_roll', (f) => f.stick.right)
  for (const name of ['pedal_left', 'pedal_right']) shows(name, (f) => f.stick.yaw)
  for (const [name, side] of [['throttle_left', 0], ['throttle_right', 1]] as const)
    shows(name, (f) => { const at = f.throttles[side] ?? f.throttles[0] ?? 0; return at < 0 ? -0.1 : at <= 1 ? 0.75 * at : 0.75 + 0.25 * share(at - 1) }) // cut off, idle, full dry, full reheat, as built
  shows('cabin_altitude', (f) => share(f.cabin / 12000))
  shows('hydraulic_pressure', (f) => share((Math.max(0, ...f.hydraulics) * 28) / 30))
  shows('oxygen_pressure', (f) => (f.power.battery || f.power.main ? 0.75 : 0.7)) // a full bottle's 15 MPa: the game breathes none of it

  for (const side of screens.SIDES) {
    for (let number = 1; number <= 24; number++) push(`display_${side}_button_${number}`, (f) => { if (f.power.main) perform(game, f, screens.press(view, side, number, f)) })
    w[`display_${side}_brightness`] = { act: (way) => void (view.bright[side] = share(view.bright[side] + way * 0.1)) }
  }

  for (let number = 1; number <= 10; number++) push(`upfront_option_${number}`, (f) => perform(game, f, screens.pick(view, number, f)))
  for (const digit of '0123456789') push(`upfront_key_${digit}`, () => screens.type(view, digit))
  push('upfront_key_clear', () => screens.clear(view))
  push('upfront_key_enter', (f) => enter(game, view, f))
  const open = (name: string, topic: screens.Topic, place?: screens.Place) => push(name, () => {
    view.topic = topic
    if (place) screens.begin(view, place)
    else view.typed = null
  })
  open('upfront_menu', 'menu')
  open('upfront_navigation', 'navigation')
  open('upfront_autopilot', 'held')
  open('upfront_set', 'settings')
  open('upfront_waypoint', 'navigation', 'waypoint')
  open('upfront_beacon', 'navigation', 'beacon')
  open('upfront_landing', 'navigation', 'landing')
  open('upfront_identification', 'menu', 'code')
  open('upfront_fuel', 'settings', 'bingo')
  open('upfront_time', 'settings', 'timer')
  push('upfront_communication', () => { view.topic = 'menu'; screens.begin(view, view.typed?.place === 'radio_one' ? 'radio_two' : 'radio_one') })
  push('upfront_throttle', () => game.act('atc'))
  if (theirs.upfront_emission) w.upfront_emission = theirs.upfront_emission
  for (const name of ['upfront_brightness', 'upfront_volume_1', 'upfront_volume_2']) if (theirs[name]) w[name] = theirs[name]
  return w
}

// start is the cockpit from the moment the pilot sits in it.
export function start(game: Game, points: Points): Station {
  const view = screens.fresh()
  let last: Flight | null = null, dimmer = points.joints.display_dimmer?.rest ?? 1, receiver = 1
  const wires = wired(game, view, () => last), at = (name: string, rest: number) => wires[name]?.read?.() ?? rest
  wires.display_dimmer = { read: () => dimmer, set: (v) => void (dimmer = share(v)) }
  // the warning receiver's button lights while it is on, as it stands from the start
  wires.threat_power = {
    press: () => {
      receiver = 1 - receiver
      game.wires.threat_power?.press?.()
    },
  }
  const lit_by = (v: number) => share(0.35 + v) // the knob's middle is already full, its foot dim and not dark
  const faces: Face[] = screens.SIDES.map((side) => ({
    glass: `display_${side}`, ...screens.SIZE.display, every: 0.05,
    bright: (f) => (f.power.main ? view.bright[side] * lit_by(dimmer) : 0),
    draw: (on, f) => screens.display(on, side, view, f, game.language()),
  }))
  faces.push({ glass: 'upfront', ...screens.SIZE.upfront, every: 0.1, bright: (f) => (f.power.battery || f.power.main ? lit_by(at('upfront_brightness', 1)) : 0), draw: (on, f) => screens.upfront(on, view, f, game.language()) })
  faces.push({ glass: 'standby_flight', ...screens.SIZE.standby, every: 0.05, bright: (f) => (f.power.battery || f.power.main ? 1 : 0), draw: screens.standby })
  return {
    wires,
    faces,
    symbols: { field: hud.FIELD, legible: hud.LEGIBLE, draw: (on, f, scale) => { if (f.power.main) hud.draw(on, f, scale) } },
    lamps: (f) => lit(f, { gear: at('gear_handle', 1) > 0.5, hook: at('hook_handle', 0) > 0.5, secured: at('fire_left', 0) > 0.5 || at('fire_right', 0) > 0.5, receiver: receiver === 1 }),
    step: (f) => void (last = f),
  }
}

const [document] = Object.values(import.meta.glob<Points>('../assets/j35-cockpit.json', { import: 'default', eager: true })) as (Points | undefined)[]
const model = built['j35-cockpit.glb']
// cockpit is the jet's, once tools/j35 has built it.
export const cockpit: Cockpit | null = document && model ? { model, points: document, languages: ['chinese', 'english'], start: (game) => start(game, document) } : null
