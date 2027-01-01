// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The J-20's cockpit at work (claude/plans/air-j20.md, Cockpit): its switches tied to
// the game's, which lamps are lit, and what its four screens, its head-up display and
// its helmet show (j20screens.ts, j20hud.ts, j20helmet.ts).
//
// Every control's place and purpose is guessed: no source open to us shows the
// consoles. The wide display takes a hand rather than keys, having none in the model,
// and the small display between the legs is worked by the twenty round its edge.
import './chinese' // its legends' characters, without which the first of them stops the cockpit being fitted
import type { Pit } from './j15t-station'
import { model as named } from './j20'
import * as helmet from './j20helmet'
import * as hud from './j20hud'
import * as screens from './j20screens'
import { ordered, type Caution, type Cockpit, type Face, type Flight, type Game, type Hold, type Station, type Wire } from './station'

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

// after is the one that stands so many places on in a round, or the first.
function after<T>(list: readonly T[], at: number, by = 1): T | undefined {
  return at < 0 ? list[0] : list[(at + by + list.length) % list.length]
}

// perform does what a display's key, or a hand on the wide display, asks of the jet
// (j20screens touched, press and pick).
export function perform(game: Game, f: Flight, ask: string): void {
  const [what, name = ''] = ask.split(':')
  if (what === 'weapon') game.select(name)
  else if (what === 'act') game.act(name)
  else if (what === 'hold') game.hold(name as Hold | '')
  else if (what === 'load') game.clear()
  else if (what === 'caution') game.wires.master_caution?.press?.()
  else if (what === 'jammer') game.wires.jammer_mode?.set?.(f.countermeasures.jamming ? 1 : 4)
  else if (what === 'target') {
    if (name) {
      game.choose(name)
      return
    }
    // with no contact named, the next of those worth shooting at
    const list = f.contacts.filter((one) => one.kind !== 'friend' && !!one.ship === (f.mode === 'ground')).sort((a, b) => a.range - b.range)
    const next = after(list, list.findIndex((one) => one.chosen))
    if (next) game.choose(next.name)
  }
}

// enter hands over the number typed on the up-front panel.
export function enter(game: Game, view: screens.View, f: Flight): void {
  if (!view.typed) return
  const number = screens.value(view.typed, f.variation)
  if (number === null) {
    view.typed = { ...view.typed, wrong: true }
    return
  }
  const place = view.typed.place
  let taken: boolean
  if (place === 'waypoint') {
    taken = f.route.some((one) => one.number === number)
    if (taken) game.steer(number)
  } else taken = game.enter(place, number)
  view.typed = taken ? null : { ...view.typed, wrong: true }
}

// wired ties the controls to the game; now is the flight as last told, null before the
// first frame. A control left out moves only itself. view is what the pilot has made
// of the displays, its own where a caller has none.
export function wired(game: Game, now: () => Flight | null, view: screens.View = screens.fresh()): Record<string, Wire> {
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
  wires.upfront_autopilot = push(() => {
    view.topic = 'held'
    view.typed = null
    game.hold(now()?.autopilot.on ? '' : 'attitude')
  })
  wires.upfront_throttle = push(() => game.act('atc'))

  // the twenty keys round the small display between the legs, and the six beside the
  // up-front panel's screen, each doing what the page it stands on says now
  const asked = (ask: (f: Flight) => string) => push(() => {
    const flight = now()
    if (flight && flight.power.main) perform(game, flight, ask(flight))
  })
  for (let number = 1; number <= 20; number++) wires[`display_centre_button_${number}`] = asked(() => screens.press(view, number))
  for (let number = 1; number <= 6; number++) wires[`upfront_option_${number}`] = asked((flight) => screens.pick(view, number, flight))

  // its keypad, which the battery alone keeps alive
  for (const digit of '0123456789') wires[`upfront_key_${digit}`] = push(() => screens.type(view, digit))
  wires.upfront_key_clear = push(() => screens.clear(view))
  wires.upfront_key_enter = push(() => {
    const flight = now()
    if (flight) enter(game, view, flight)
  })

  // the keys that call up one of its pages, some of them straight onto a number to type
  const opens = (name: string, topic: screens.Topic, place?: screens.Place) => {
    wires[name] = push(() => {
      view.topic = topic
      if (place) screens.begin(view, place)
      else view.typed = null
    })
  }
  opens('upfront_menu', 'menu')
  opens('upfront_navigation', 'navigation')
  opens('upfront_set', 'settings')
  opens('upfront_waypoint', 'navigation', 'waypoint')
  opens('upfront_beacon', 'navigation', 'beacon')
  opens('upfront_landing', 'navigation', 'landing')
  opens('upfront_direction', 'navigation', 'heading')
  opens('upfront_identification', 'menu', 'code')
  opens('upfront_fuel', 'settings', 'bingo')
  opens('upfront_time', 'settings', 'timer')
  wires.upfront_communication = push(() => {
    view.topic = 'menu'
    screens.begin(view, view.typed?.place === 'radio_one' ? 'radio_two' : 'radio_one')
  })
  wires.upfront_mark = asked(() => 'target')
  wires.upfront_link = push(() => void (view.north = !view.north))

  return wires
}

// CALLS are the keys either side of the wide display and the page each puts on it. The
// map is the situation with north up. The game has nothing to show for the checklist,
// the recorder, the data link or the optical sight, whose keys only move.
const CALLS: Readonly<Record<string, screens.Page>> = {
  page_map: 'situation', page_situation: 'situation', page_radar: 'radar', page_electronic: 'defence',
  page_stores: 'stores', page_engine: 'engine', page_fuel: 'fuel', page_system: 'system',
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

const NIGHT = 0.4 // how bright the displays stay with their night switch on, as the J-15T's here
const share = (value: number) => Math.min(Math.max(value, 0), 1)

export function start(game: Game, points: Pit, view: screens.View = screens.fresh()): Station {
  let last: Flight | null = null
  const wires = wired(game, () => last, view), lamps = Object.keys(points.cockpit.lamps ?? {})

  // the knobs the displays are read by: the panel's dimmer, and the small display's
  // own brightness. Their rest is what the model opens at.
  const rest = (name: string, or = 1) => (points.joints[name] as { rest?: number } | undefined)?.rest ?? or
  let dimmer = rest('display_dimmer'), centre = rest('display_centre_brightness')
  wires.display_dimmer = { read: () => dimmer, set: (value) => void (dimmer = share(value)) }
  wires.display_centre_brightness = { read: () => centre, set: (value) => void (centre = share(value)) }
  // the switches beside the wide display, and which window of it, from the left, its
  // keys put their pages on
  const thrown = (name: string, or?: number) => {
    let at = rest(name, or)
    wires[name] = { read: () => at, set: (value) => void (at = Math.round(value)) }
    return () => at
  }
  const powered = thrown('display_power'), window = thrown('display_select'), night = thrown('display_night', 0)
  const combiner = thrown('symbology_mode'), visor = thrown('helmet_power')
  for (const [name, page] of Object.entries(CALLS)) {
    wires[name] = { press: () => {
      screens.place(view, page, window())
      if (page === 'situation') view.north = name === 'page_map'
    } }
  }
  wires.mode_dogfight = { press: () => { // the heat-seekers up, and the radar onto whoever is ahead
    if (!last) return
    if (screens.carried(last).includes('pl10')) game.select('pl10')
    else if (last.mode !== 'missile') game.act('mode.air')
    game.act('acquire')
  } }
  // the knob's middle is already full and its foot dim, not dark
  const lit_by = (value: number) => share(0.35 + value) * (night() ? NIGHT : 1)

  // the four glasses. The wide one takes a hand, having no keys in the model; the
  // standby one is the only display the battery alone keeps.
  const alive = (flight: Flight) => powered() > 0 && flight.power.main
  const faces: Face[] = [
    {
      glass: 'display_wide', ...screens.SIZE.wide, every: 0.05,
      bright: (flight) => (alive(flight) ? view.bright * lit_by(dimmer) : 0),
      draw: (on, flight) => screens.wide(on, view, flight, game.language()),
      touch: (x, y, phase, way) => {
        const flight = last
        if (flight && alive(flight)) perform(game, flight, screens.touched(view, x, y, phase, way, flight))
      },
    },
    {
      glass: 'display_centre', ...screens.SIZE.centre, every: 0.05,
      bright: (flight) => (alive(flight) ? share(0.35 + centre) * lit_by(dimmer) : 0),
      draw: (on, flight) => screens.centre(on, view, flight, game.language()),
    },
    {
      glass: 'standby_flight', ...screens.SIZE.standby, every: 0.05,
      bright: (flight) => (flight.power.battery || flight.power.main ? lit_by(1) : 0),
      draw: (on, flight) => screens.standby(on, flight),
    },
    {
      glass: 'upfront', ...screens.SIZE.upfront, every: 0.1,
      bright: (flight) => (flight.power.battery || flight.power.main ? lit_by(dimmer) : 0),
      draw: (on, flight) => screens.upfront(on, view, flight, game.language()),
    },
  ]

  return {
    wires,
    faces,
    symbols: { field: hud.FIELD, legible: hud.LEGIBLE, draw: (on, flight, scale) => { if (alive(flight) && combiner()) hud.draw(on, flight, scale) } },
    // the visor is dark toward the combiner, which writes the same things, over the
    // instruments, and with the helmet itself called out on the warnings
    visor: {
      field: helmet.FIELD,
      legible: helmet.LEGIBLE,
      bright: (flight) => (alive(flight) && visor() && !flight.cautions.some((one) => one.name === 'helmet') && helmet.shows(flight, points.cockpit.sill ?? []) ? 1 : 0),
      draw: (on, flight, scale) => helmet.draw(on, flight, scale),
    },
    lamps: (flight) => lit(flight, lamps, wires),
    step: (flight) => { last = flight },
  }
}

const documents = import.meta.glob<Pit>('../assets/j20-cockpit{,-new}.json', { import: 'default', eager: true })
const document = (documents['../assets/j20-cockpit.json'] ?? documents['../assets/j20-cockpit-new.json']) as Pit | undefined
const model = named('j20-cockpit')
// cockpit is the jet's, once tools/j20 has built it.
export const cockpit: Cockpit | null = document && model ? { model, points: document, languages: ['chinese', 'english'], start: (game) => start(game, document) } : null
