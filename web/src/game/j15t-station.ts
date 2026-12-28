// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The J-15T's cockpit at work (claude/plans/air-j15t.md, Cockpit): its screens, head-up
// display and helmet fed with how the jet stands (station.ts), its switches tied to the
// game's, and which lamps are lit.
//
// Guessed, since no source open to us says: what each control does, by the J-20's here;
// what the key panel's named keys call up; and when each lamp under the coaming lights.
import type { Points } from './cockpit'
import { model as named } from './j15t'
import * as hud from './j15t-hud'
import * as screens from './j15t-screens'
import type { Keys } from './joints'
import { ordered, type Caution, type Cockpit, type Entry, type Face, type Flight, type Game, type Hold, type Station, type Wire } from './station'

const D = Math.PI / 180

// ---- what the cockpit keeps itself ----

export interface Own {
  screens: screens.Own
  switches: Record<string, number> // where each stands that the game does not hold
  dim: boolean // the displays, for the night
}
export const kept = (points: Pick<Points, 'joints'>): Own => ({
  screens: screens.fresh(),
  switches: Object.fromEntries(Object.entries(points.joints).flatMap(([name, joint]) => (joint.positions || joint.smooth ? [[name, joint.rest ?? 0]] : []))),
  dim: false,
})

// ---- what a key asks of the jet ----

// LONGEST is how many digits each takes.
const LONGEST: Record<screens.Place, number> = { radio_one: 6, radio_two: 6, code: 4, landing: 2, beacon: 3, waypoint: 2, pressure: 4, floor: 4, bingo: 5, timer: 4, heading: 3, course: 3, altitude: 5, speed: 4 }

// typed is a number as the pilot keys it in the game's own unit: a radio's MHz with
// three digits before the point, minutes and seconds, a direction by the compass, km/h.
export function typed(place: Entry, digits: string, f: Flight): number {
  const value = Number(digits)
  switch (place) {
    case 'radio_one': case 'radio_two': return value / 10 ** (digits.length - 3)
    case 'timer': return Math.floor(value / 100) * 60 + (value % 100)
    case 'heading': case 'course': return value * D + f.variation
    case 'speed': return value / 3.6
    default: return value
  }
}

function enter(game: Game, own: Own, f: Flight): void {
  const entry = own.screens.entry
  if (!entry) return
  const { place, digits } = entry
  let taken = digits.length >= (place.startsWith('radio') ? 3 : 1)
  if (taken && place === 'waypoint') {
    taken = f.route.some((one) => one.number === Number(digits))
    if (taken) game.steer(Number(digits))
  } else if (taken) taken = game.enter(place as Entry, typed(place as Entry, digits, f))
  own.screens.entry = taken ? null : { ...entry, wrong: true }
}

const stepped = <T>(list: readonly T[], at: number, way: number): T | undefined => list[(((at < 0 && way < 0 ? 0 : at) + way) % list.length + list.length) % list.length]

// perform does what a key asked (j15t-screens press).
export function perform(game: Game, own: Own, f: Flight, asked: string): void {
  const [what, name, page] = asked.split(':'), s = own.screens, theirs = game.wires, way = Number(name)
  switch (what) {
    case 'page': s.page[name as screens.Large] = page as screens.Page; break
    case 'hold': {
      const { on, altitude, heading } = f.autopilot
      const held = name === 'attitude' ? on && altitude === null && heading === null : name === 'select' ? on && heading !== null : name === 'coupled' ? !!f.director : on && altitude !== null
      game.hold(held ? '' : (name as Hold))
      break
    }
    case 'load': game.clear(); break
    case 'range': s.range = screens.RANGES[Math.max(0, Math.min(screens.RANGES.length - 1, screens.RANGES.indexOf(s.range) + way))]; break
    case 'reach': game.act(way > 0 ? 'range.up' : 'range.down'); break
    case 'step': {
      const next = stepped(f.route, f.route.findIndex((one) => one.number === f.steer?.number), way)
      if (next) game.steer(next.number)
      break
    }
    case 'turn': game.act(name); break
    case 'radar': theirs.sensor_radar?.set?.(f.scan?.on ? 1 : 2); break
    case 'scan': game.act('radar.mode'); break
    case 'width': game.act('radar.width'); break
    case 'bars': game.act('radar.bars'); break
    case 'target': {
      const list = f.contacts.filter((one) => one.kind !== 'friend' && !!one.ship === (f.mode === 'ground')).sort((a, b) => a.range - b.range), next = stepped(list, list.findIndex((one) => one.chosen), 1)
      if (next) game.choose(next.name)
      break
    }
    case 'jammer': theirs.jammer_mode?.set?.(f.countermeasures.jamming ? 0 : 4); break
    case 'silent': theirs.sensor_radar?.set?.(1); theirs.jammer_mode?.set?.(0); break
    case 'weapon': game.select(name); break
    case 'mode': // the game has no key for navigation: the mode in use, pressed again, falls back to it
      if (name === 'navigation') { if (f.mode !== 'navigation') game.act(f.mode === 'ground' ? 'mode.ground' : 'mode.air') }
      else if (name === 'ground') { if (f.mode !== 'ground') game.act('mode.ground') }
      else if (f.mode !== 'missile' && f.mode !== 'gun') game.act('mode.air')
      break
    case 'read': s.read = f.cautions.map((one) => one.name); if (f.caution) theirs.master_caution?.press?.(); break
    case 'type': s.entry = s.entry?.place === name ? null : { place: name as screens.Place, digits: '', wrong: false }; break
    case 'digit': if (s.entry) s.entry = { ...s.entry, digits: (s.entry.wrong ? '' : s.entry.digits).slice(0, LONGEST[s.entry.place] - 1) + name, wrong: false }; break
    case 'clear': s.entry = s.entry?.digits ? { ...s.entry, digits: '', wrong: false } : null; break
    case 'enter': enter(game, own, f); break
    case 'lines': s.lines = (s.lines + 1) % screens.LINES.length; s.entry = null; break
  }
}

// ---- the lamps ----

// lit is the lamps on now, of all there are. The test lights every one, the battery
// alone keeps them.
export function lit(f: Flight, all: Iterable<string>, wires: Readonly<Record<string, Wire>> = {}): Set<string> {
  if (!f.power.battery && !f.power.main) return new Set()
  if (f.lights.test) return new Set(all)
  const has = (...names: Caution[]) => f.cautions.some((one) => names.includes(one.name))
  const down = (leg: Caution) => f.gear > 0.98 && !has(leg), approach = f.gear > 0.98 && !f.grounded, off = f.alpha / D - hud.ONSPEED
  const on: Record<string, boolean> = {
    attack_fast: approach && off < -0.7, attack_speed: approach && Math.abs(off) < 1.2, attack_slow: approach && off > 0.7, // two at once a little off the speed
    auxiliary_ready: f.auxiliary > 0.98,
    extinguisher: ['fire_left', 'fire_right'].some((name) => !!wires[name]?.read?.()), // ready once an engine is cut off
    fire_left: has('engine_fire_left'), fire_right: has('engine_fire_right'), master_caution: f.caution,
    gear_nose: down('gear_nose'), gear_left: down('gear_left'), gear_right: down('gear_right'), gear_warning: f.gear > 0.02 && f.gear < 0.98,
    hook_light: f.drive('hook') > 0.9,
    launch_ready: f.drive('holdback') > 0.5 && f.throttles.every((lever) => lever > 0.98), // held on the catapult, the engines run up
    selector_navigation: f.mode === 'navigation', selector_air: f.mode === 'missile' || f.mode === 'gun', selector_ground: f.mode === 'ground',
    threat_power: f.power.main,
    warning_fold: f.drive('fold') > 0.02 || has('wing_unlocked'), warning_gear: f.alarm === 'gear' || has('gear_nose', 'gear_left', 'gear_right'), warning_launch_bar: f.drive('bar') > 0.5,
    warning_missile: f.alarm === 'missile' || f.threats.some((one) => one.level === 'launch'), warning_probe: f.drive('probe') > 0.02, warning_terrain: f.alarm === 'terrain',
    warning_wave: approach && !!f.landing && f.landing.up < -0.7 * D && f.time % 0.5 < 0.3, // too low on the beam
  }
  return new Set([...all].filter((name) => on[name]))
}

// ---- controls ----

// SAME are the controls that run as the game's of the same name does.
const SAME = [
  'fire_left', 'fire_right', 'extinguisher', 'master_caution', 'gear_handle', 'gear_silence', 'hook_handle', 'hook_bypass', 'jettison_emergency', 'standby_altimeter_set', 'symbology_brightness', 'flight_reset',
  'trim_rudder', 'trim_takeoff', 'volume_weapon', 'volume_warning', 'volume_navigation', 'lights_instrument', 'lights_console', 'lights_flood', 'lights_formation', 'lights_position', 'lights_mode',
  'sensor_inertial', 'sensor_radar', 'threat_power', 'fuel_wing', 'throttle_speedbrake', 'throttle_cage', 'throttle_designator_lateral', 'throttle_designator_longitudinal', 'throttle_left_lift', 'throttle_right_lift',
  'stick_trigger', 'stick_paddle', 'stick_release', 'stick_trim_lateral', 'stick_trim_longitudinal', 'stick_sensor_lateral', 'stick_sensor_longitudinal', 'stick_weapon', 'stick_undesignate',
  'seat_ejection', 'seat_safety', 'upfront_emission',
] as const

// TURNED are the switches whose positions stand in another order: for each of this
// one's, from the lower or the first, the game's (engine.ts pit_wiring).
export const TURNED: Readonly<Record<string, readonly number[]>> = {
  master_arm: [1, 0], // safe, arm
  attitude_source: [2, 1, 0], // standby, automatic, inertial
  launch_bar_switch: [1, 0], // extend, retract
  symbology_mode: [2, 1, 0], // least, less, all: the game's reject
  auxiliary_power: [1, 0], // off, on
  engine_crank: [0, 1, 2], // left, off, right
  lights_landing: [1, 0], // off, on
  brake_skid: [1, 0], // off, on
  fuel_probe: [2, 1, 0], // emergency, in, out
  flap: [2, 1, 0], // full, half, automatic
  fuel_dump: [1, 0], // off, dump
  canopy_switch: [2, 1, 0], // close, hold, open
  antenna_radio: [2, 1, 0], // lower, automatic, upper
  radio_guard: [1, 0], // off, on
  cipher_mode: [2, 0, 1], // plain, cipher, zero: the game's relay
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
const GIVEN: Readonly<Record<string, string>> = { symbology_mode: 'symbology_reject', cipher_mode: 'radio_relay' } // the game's names where they differ

// CALLS are the key panel's named keys: what each asks for, or the page it puts on a screen.
const CALLS: Readonly<Record<string, string>> = {
  waypoint: 'type:waypoint', identification: 'type:code', beacon: 'type:beacon', landing: 'type:landing', direction: 'type:course', set: 'type:pressure', mark: 'type:heading',
  navigation: 'page:right:map', link: 'page:right:situation', up: 'step:1', down: 'step:-1', menu: 'lines',
}

// wired ties the controls to the game; seen is the flight as last told, null before the
// first frame.
export function wired(game: Game, own: Own, seen: () => Flight | null): Record<string, Wire> {
  const w: Record<string, Wire> = {}, theirs = game.wires, s = own.switches
  for (const name of Object.keys(s)) w[name] = { read: () => s[name], set: (v) => void (s[name] = v) }
  for (const name of SAME) if (theirs[name]) w[name] = theirs[name]
  for (const [name, order] of Object.entries(TURNED)) if (theirs[GIVEN[name] ?? name]) w[name] = ordered(theirs[GIVEN[name] ?? name], order)

  const push = (name: string, press: (f: Flight) => void) => void (w[name] = { press: () => { const f = seen(); if (f) press(f) } })
  const asks = (name: string, ask: string) => push(name, (f) => perform(game, own, f, ask))
  const other = (name: string) => theirs[name]?.read?.() ?? 0

  // the panel and the pedestal
  asks('selector_navigation', 'mode:navigation')
  asks('selector_air', 'mode:air')
  asks('selector_ground', 'mode:ground')
  push('gear_emergency', () => theirs.gear_handle?.pull?.())
  push('lights_test', () => theirs.lights_test?.set?.(0))
  push('display_night', () => { own.dim = !own.dim })
  w.standby_attitude_cage = { read: () => other('standby_attitude_cage'), act: () => theirs.standby_attitude_cage?.set?.(1) }
  w.altimeter_radar = { read: () => other('radar_altimeter_set'), act: (way) => theirs.radar_altimeter_set?.act?.(way), pull: () => theirs.radar_altimeter_set?.pull?.() }
  w.heading_set = { read: () => s.heading_set ?? 0.5, act: (way) => { s.heading_set = (((s.heading_set ?? 0.5) + way * 0.05) % 1 + 1) % 1; game.act(way > 0 ? 'heading.right' : 'heading.left') } }
  w.pedal_adjust = { read: () => s.pedal_adjust_knob ?? 0.5 }
  w.cabin_pressure = { read: () => Math.max(0, Math.min(1, (seen()?.cabin ?? 0) / 12000)) }

  // the consoles
  w.brake_parking = { // off, on: the game's is a handle, turned to park and put away
    read: () => (other('brake_handle_twist') ? 1 : 0),
    set: (v) => (v ? theirs.brake_handle_twist : theirs.brake_handle)?.set?.(v ? 1 : 0),
  }
  w.throttle_dispense = { read: () => ((theirs.throttle_dispense?.read?.() ?? 1) !== 1 ? 1 : 0) }
  w.volume_voice = theirs.upfront_volume_1 ?? {}
  w.seat_height = { read: () => 1 + Math.sign(other('seat_height')), act: (way) => theirs.seat_height?.act?.(way), set: (v) => { if (v !== 1) theirs.seat_height?.act?.(v - 1) } }
  w.seat_bucket = { read: () => other('seat_bucket') } // the seat on its rails, where the motor has it
  const handle = () => (theirs.wing_fold_pull?.read?.() === 0 ? 3 : 2 - other('wing_fold')) // folded, held, spread, and locked too
  w.wing_fold = { // folded, held, spread: the game's handle turns a place at a time, and goes in at the last to lock
    read: () => Math.min(2, handle()),
    set: (v) => {
      const to = v === 2 ? 3 : v
      for (let k = 0; k < 3 && handle() !== to; k++) {
        const from = handle()
        theirs.wing_fold?.act?.(to > from ? 1 : -1)
        if (handle() === from) return
      }
    },
  }
  push('launch_ready', () => game.act('launch'))

  // the key panel
  for (const digit of '0123456789') asks(`upfront_key_${digit}`, `digit:${digit}`)
  asks('upfront_key_clear', 'clear')
  asks('upfront_key_enter', 'enter')
  for (const [name, ask] of Object.entries(CALLS)) asks(`upfront_${name}`, ask)
  for (let k = 0; k < 10; k++) push(`upfront_option_${k + 1}`, (f) => { const place = screens.LINES[own.screens.lines][k % 5]?.[k < 5 ? 0 : 1]; if (place) perform(game, own, f, `type:${place}`) }) // down the port side, then the starboard
  push('upfront_communication', (f) => perform(game, own, f, own.screens.entry?.place === 'radio_one' ? 'type:radio_two' : 'type:radio_one'))
  push('upfront_autopilot', (f) => game.hold(f.autopilot.on ? '' : 'attitude'))
  push('upfront_throttle', () => game.act('atc'))
  push('upfront_time', () => { own.screens.low.left_low = screens.LOW.left_low.indexOf('clock') })
  push('upfront_fuel', () => { own.screens.low.right_low = screens.LOW.right_low.indexOf('fuel') })

  // the keys round the displays
  const live = (f: Flight) => (f.power.main || f.power.battery) && s.display_power !== 0
  for (const screen of screens.LARGE)
    for (let number = 1; number <= 22; number++) push(`display_${screen}_button_${number}`, (f) => { if (live(f) && f.power.main) perform(game, own, f, screens.press(own.screens, f, screen, number)) })
  for (const screen of ['left_low', 'right_low'] as const) for (let k = 0; k < 4; k++) push(`display_${screen}_button_${k + 1}`, (f) => { if (live(f)) own.screens.low[screen] = k })
  return w
}

// ---- the cockpit ----

// GLASS is the points file's name for each screen, how often it is drawn, s, the knob
// that dims it, and whether the battery keeps it.
const GLASS: Record<Exclude<screens.Screen, 'dial'>, { glass: string; every: number; knob?: string; kept?: boolean }> = {
  left: { glass: 'display_left', every: 0.04, knob: 'display_left_brightness' }, middle: { glass: 'display_middle', every: 0.03, knob: 'display_middle_brightness' }, right: { glass: 'display_right', every: 0.04, knob: 'display_right_brightness' },
  left_low: { glass: 'display_left_low', every: 0.05, kept: true }, right_low: { glass: 'display_right_low', every: 0.1, kept: true }, upfront: { glass: 'upfront_line', every: 0.1, knob: 'display_dimmer', kept: true },
}

// Pit is the cockpit's points file, with the sill it sees out over: the height the view
// begins at by the bearing off the nose, radians.
export type Pit = Points & { cockpit: { sill?: Keys } }

export function start(game: Game, points: Pit): Station {
  const own = kept(points), s = own.switches
  let last: Flight | null = null
  const wires = wired(game, own, () => last), knob = (name?: string) => (name ? Math.max(0, Math.min(1, wires[name]?.read?.() ?? 1)) : 1)
  // the landing beam's switch: with it off the jet hears none
  const heard = (f: Flight): Flight => (s.landing_beam === 0 && f.landing ? { ...f, landing: null } : f)
  const faces = (Object.keys(GLASS) as (keyof typeof GLASS)[]).map((screen): Face => {
    const { glass, every, knob: name, kept: battery } = GLASS[screen]
    return {
      glass, ...screens.SIZE[screen], every,
      bright: (f) => (s.display_power !== 0 && (f.power.main || (battery && f.power.battery)) ? (0.15 + 0.85 * knob(name)) * (own.dim ? 0.4 : 1) : 0),
      draw: (on, f) => screens.draw(on, own.screens, heard(f), screen, game.language()),
    }
  })
  faces.push({ glass: 'standby_attitude', ...screens.SIZE.dial, round: true, reflective: true, every: 0.05, draw: (on, f) => screens.draw(on, own.screens, f, 'dial', game.language()) })
  return {
    wires, faces,
    symbols: {
      field: hud.FIELD, bright: (f) => (f.power.main ? (game.wires.symbology_brightness?.read?.() ?? 1) : 0),
      legible: hud.LEGIBLE, draw: (pen, f, scale) => hud.draw(pen, heard(f), game.language(), game.wires.symbology_reject?.read?.() ?? 0, scale),
    },
    visor: { field: hud.SIGHT, bright: (f) => (f.power.main && s.helmet_power !== 0 ? 1 : 0), draw: (pen, f) => hud.glance(pen, f, game.language(), points.cockpit.sill) },
    lamps: (f) => lit(heard(f), Object.keys(points.cockpit.lamps ?? {}), wires),
    step: (f) => {
      last = f
      if (own.screens.read.length) own.screens.read = own.screens.read.filter((name) => f.cautions.some((one) => one.name === name))
    },
  }
}

const documents = import.meta.glob<Pit>('../assets/j15t-cockpit{,-new}.json', { import: 'default', eager: true })
const document = (documents['../assets/j15t-cockpit.json'] ?? documents['../assets/j15t-cockpit-new.json']) as Pit | undefined
const model = named('j15t-cockpit')
// cockpit is the jet's, once tools/j15t has built it.
export const cockpit: Cockpit | null = document && model ? { model, points: document, languages: ['chinese', 'english'], start: (game) => start(game, document) } : null
