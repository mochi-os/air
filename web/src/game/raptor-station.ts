// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-22A's cockpit at work (claude/plans/air-f22.md, Cockpit): its displays, its
// integrated control panel and its head-up display fed with how the jet stands
// (station.ts), its switches tied to the game's, and which lamps are lit.
//
// Guessed, since no source open to us says: every legend but the canopy switch's, so
// what most of the consoles' switches do; the unmarked first places of the arming, bleed
// air and auxiliary power switches, taken as a simulated arming and as off; what each
// key of the control panel brings up; and that the jet turns an engine over by itself
// once its lever leaves cutoff with the auxiliary power unit running.
import type { Points } from './cockpit'
import { built } from './raptor'
import * as hud from './raptor-hud'
import * as screens from './raptor-screens'
import { ordered, type Caution, type Cockpit, type Entry, type Face, type Flight, type Game, type Station, type Wire } from './station'

// ---- what the cockpit keeps itself ----

export interface Own {
  screens: screens.Own
  switches: Record<string, number> // where each stands that the game does not hold
  feet: number // how far the pedals stand forward, -1 to 1
}
export const kept = (points: Pick<Points, 'joints'>): Own => ({
  screens: screens.fresh(),
  switches: Object.fromEntries(Object.entries(points.joints).flatMap(([name, joint]) => (joint.positions || joint.smooth ? [[name, joint.rest ?? 0]] : []))),
  feet: 0,
})

const within = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))

// ---- what a key asks of the jet ----

const D = Math.PI / 180, POUND = 0.45359237
// UNIT is what a number typed for each is in, against the game's own: feet, knots,
// degrees by the compass, hundredths of an inch of mercury, pounds, minutes.
const UNIT: Partial<Record<Entry, number>> = { altitude: 0.3048, floor: 0.3048, speed: 0.514444, heading: D, course: D, pressure: 0.338639, bingo: POUND, timer: 60 }
const LONGEST: Partial<Record<Entry | 'waypoint', number>> = { radio_one: 6, radio_two: 6, code: 4, waypoint: 2, heading: 3, course: 3, speed: 3, altitude: 5, floor: 4, bingo: 5, pressure: 4, beacon: 3, landing: 2, timer: 2 }

// enter hands over what was typed: a radio's MHz with three digits before the point, a
// waypoint's number, or a number in the pilot's units.
export function enter(game: Game, own: Own, f: Flight): void {
  const { entry } = own.screens
  if (!entry) return
  const { what, digits } = entry, radio = what === 'radio_one' || what === 'radio_two', value = Number(digits)
  let taken = digits.length >= (radio ? 3 : 1)
  if (taken && what === 'waypoint') {
    taken = f.route.some((one) => one.number === value)
    if (taken) game.steer(value)
  } else if (taken && what !== 'waypoint') taken = game.enter(what, radio ? value / 10 ** (digits.length - 3) : value * (UNIT[what] ?? 1) + (what === 'heading' || what === 'course' ? f.variation : 0))
  if (taken) own.screens.entry = null
  else entry.wrong = true
}

const KEPT = 37040, FARTHEST = 296320 // m: 20 and 160 miles, the rings' least and most with no radar
// perform does what a key, a legend or a touch asked (raptor-screens legends).
export function perform(game: Game, own: Own, f: Flight, asked: string): void {
  const [what, name = '', page] = asked.split(':'), s = own.screens, theirs = game.wires, way = Number(name)
  switch (what) {
    case 'menu': s.menu = s.menu === name ? null : (name as screens.Side); break
    case 'page': s.page[name as screens.Side] = page as screens.Page; s.menu = null; break
    case 'group': s.group = name as screens.Group; s.entry = null; break
    case 'surface': s.surfaces[name as screens.Surface] = !s.surfaces[name as screens.Surface]; break
    case 'checklist': s.page.left = s.page.left === 'CHKL' ? 'DEF' : 'CHKL'; s.menu = null; break // on the port display (gs-cockpit)
    case 'pick': { const most = f.cautions.length; s.pick = most ? (Math.min(s.pick, most - 1) + (way || 1) + most) % most : 0; break }
    case 'acknowledge': theirs.master_caution?.press?.(); break
    case 'pressure': if (way) game.act(way > 0 ? 'baro.up' : 'baro.down'); else game.enter('pressure', 1013.25); break
    case 'route': s.route = !s.route; break
    case 'range':
      if (f.scan) game.act(way > 0 ? 'range.up' : 'range.down')
      else s.range = within(s.range * (way > 0 ? 2 : 0.5), KEPT, FARTHEST)
      break
    case 'step': { const at = f.route.findIndex((one) => one.number === f.steer?.number), next = f.route[at < 0 ? 0 : (at + way + f.route.length) % f.route.length]; if (next) game.steer(next.number); break }
    case 'target': {
      if (!way) { game.act('radar.undesignate'); break }
      const list = f.contacts.filter((one) => one.kind !== 'friend').sort((a, b) => a.range - b.range), next = list[(list.findIndex((one) => one.chosen) + 1) % (list.length || 1)]
      if (next) game.choose(next.name)
      break
    }
    case 'contact': game.choose(name); break
    case 'weapon': game.select(name); break
    case 'arm': theirs.master_arm?.set?.(f.armed ? 1 : 0); break
    case 'radar': theirs.sensor_radar?.set?.(f.scan?.on ? 1 : 2); break
    case 'scan': game.act('radar.mode'); break
    case 'bars': game.act('radar.bars'); break
    case 'width': game.act('radar.width'); break
    case 'jammer': theirs.jammer_mode?.set?.(f.countermeasures.jamming ? 0 : 4); break
    case 'dispense': theirs.dispenser_remote?.press?.(); break
    case 'jettison': game.act('jettison.tanks'); break
    case 'clutter': { const reject = theirs.symbology_reject; reject?.set?.(((reject.read?.() ?? 0) + 1) % 3); break }
    case 'clear': game.clear(); break
    case 'throttle': theirs.throttle_automatic?.press?.(); break
    case 'identify': theirs.upfront_identify?.press?.(); break
    case 'test': theirs.lights_test?.set?.(0); break
    case 'hold': {
      const { on, heading, altitude } = f.autopilot
      const held = on && { attitude: heading === null && altitude === null, select: heading !== null, barometric: altitude !== null, coupled: Boolean(f.director) }[name]
      game.hold(held ? '' : (name as 'attitude'))
      break
    }
    case 'mode':
      if (name === 'navigation') { if (f.mode !== 'navigation') game.act(f.mode === 'ground' ? 'mode.ground' : 'mode.air') }
      else if (f.mode !== 'missile' && f.mode !== 'gun') game.act('mode.air')
      break
    case 'line': { // the key beside one of the control panel's five windows
      const one = screens.panel(s, f)[way]
      if (one?.what) s.entry = s.entry?.what === one.what ? null : { what: one.what, digits: '', wrong: false }
      else if (one?.ask) perform(game, own, f, one.ask)
      break
    }
    case 'digit': if (s.entry) s.entry = { ...s.entry, digits: (s.entry.wrong ? '' : s.entry.digits).slice(0, (LONGEST[s.entry.what] ?? 6) - 1) + name, wrong: false }; break
    case 'wipe': s.entry = s.entry?.digits ? { ...s.entry, digits: '', wrong: false } : null; break
    case 'enter': enter(game, own, f); break
  }
}

// ---- the lamps ----

// lit is the lamps on now: the fire buttons, the gear handle's light while the wheels
// move or are asked for, a light for each wheel locked down, and the stores jettison
// button's while its guard is up.
export function lit(own: Own, f: Flight, all: Iterable<string>): Set<string> {
  if (!f.power.battery && !f.power.main) return new Set()
  if (f.lights.test) return new Set(all)
  const has = (...names: Caution[]) => f.cautions.some((one) => names.includes(one.name)), down = f.gear > 0.98
  const on: Record<string, boolean> = {
    fire_left: has('engine_fire_left'), fire_right: has('engine_fire_right'), fire_bay: has('fuel_fire'), fire_auxiliary: false,
    gear_handle: (f.gear > 0.02 && !down) || f.alarm === 'gear' || has('gear_nose', 'gear_left', 'gear_right'),
    wheel_nose: down && !has('gear_nose'), wheel_left: down && !has('gear_left'), wheel_right: down && !has('gear_right'),
    stores_jettison: own.switches.stores_jettison_guard === 1,
  }
  return new Set([...all].filter((name) => on[name]))
}

// ---- controls ----

const HAND: readonly (readonly [string, string, number?, number?])[] = [ // ours, theirs, and what theirs is taken by and lifted by
  ['trigger', 'stick_trigger'], ['weapon_release', 'stick_release'], ['paddle', 'stick_paddle'], ['trim_vertical', 'stick_trim_longitudinal', -1], ['trim_lateral', 'stick_trim_lateral'],
  ['target_management_vertical', 'stick_sensor_longitudinal', -1], ['target_management_lateral', 'stick_sensor_lateral'], ['throttle_cursor_vertical', 'throttle_designator_longitudinal'], ['throttle_cursor_lateral', 'throttle_designator_lateral'],
  ['throttle_speedbrake', 'throttle_speedbrake', 1, -1], ['throttle_countermeasures', 'throttle_dispense', -1, 1], ['throttle_cage', 'throttle_cage'], ['eject_left', 'seat_ejection'], ['eject_right', 'seat_ejection'],
]
const LEVELS: readonly (readonly [string, string])[] = [ // the knobs that are the game's own, OFF to full
  ['lighting_consoles', 'lights_console'], ['lighting_instruments', 'lights_instrument'], ['lighting_flood', 'lights_flood'], ['lighting_warnings', 'lights_warning'], ['head_bright', 'symbology_brightness'], ['head_brightness', 'symbology_brightness'],
  ['volume_first', 'upfront_volume_1'], ['volume_second', 'upfront_volume_2'], ['volume_missile', 'volume_weapon'], ['volume_threat', 'volume_warning'], ['volume_tacan', 'volume_navigation'],
]
const GROUPED: readonly screens.Group[] = screens.GROUPS.filter((one) => one !== 'identify')

// wired ties the switches to the game. A switch runs from its lowest or aft place up or
// forward, a knob clockwise. seen gives the last frame's state.
export function wired(game: Game, own: Own, seen: () => Flight | null): Record<string, Wire> {
  const w: Record<string, Wire> = {}, theirs = game.wires, s = own.switches
  for (const name of Object.keys(s)) w[name] = { read: () => s[name], set: (v) => void (s[name] = v) }

  const push = (name: string, press: (f: Flight) => void) => void (w[name] = { press: () => { const f = seen(); if (f) press(f) } })
  const asks = (name: string, asked: string) => push(name, (f) => perform(game, own, f, asked))
  const shows = (name: string, read: (f: Flight) => number) => void (w[name] = { read: () => { const f = seen(); return f ? read(f) : 0 } })
  const other = (name: string) => theirs[name]?.read?.() ?? 0
  const turned = (name: string, one: string, order: readonly number[]) => { if (theirs[one]) w[name] = ordered(theirs[one], order) }
  // placed is a switch with an unmarked first place beside one the game has two of
  const placed = (name: string, one: string, off: number, on: number) => {
    if (theirs[one]) w[name] = {
      read: () => (other(one) === off ? Math.min(1, s[name]) : 2),
      set: (v) => {
        s[name] = v
        theirs[one].set?.(v === 2 ? on : off)
      },
    }
  }

  // the hands, the feet and what they carry: moved by the game, a click only touches them
  shows('stick_pitch', (f) => f.stick.aft)
  shows('stick_roll', (f) => f.stick.right)
  for (const [k, side] of ['left', 'right'].entries()) {
    shows(`throttle_${side}`, (f) => { const at = f.throttles[k] ?? f.throttles[0] ?? 0; return at < 0 ? -0.1 : at <= 1 ? 0.75 * at : 0.75 + 0.25 * Math.min(at - 1, 1) }) // the build's: cut off, idle, full dry, full reheat
    shows(`pedal_${side}`, (f) => f.stick.yaw)
  }
  for (const [name, one, by = 1, lift = 0] of HAND) w[name] = { read: () => (theirs[one]?.read ? other(one) * by + lift : 0) }
  shows('throttle_dogfight', (f) => (f.mode === 'gun' ? 1 : f.mode === 'missile' ? -1 : 0))
  push('throttle_hold', () => theirs.throttle_automatic?.press?.())
  w.seat_bucket = { read: () => other('seat_bucket') }
  w.seat_height = { read: () => 1 + Math.sign(other('seat_height')), act: (way) => theirs.seat_height?.act?.(way) } // down, still, up: thrown while the motor runs
  w.pedal_adjust = { read: () => own.feet }
  w.pedal_release = { read: () => s.pedal_release, set: (v) => void (s.pedal_release = v), act: (way) => { own.feet = within(own.feet + way * 0.25, -1, 1) } } // the handle frees them, and the feet put them where they are wanted
  if (theirs.seat_safety) w.ejection_arm = theirs.seat_safety // SAFE, ARMED

  // the main panel
  placed('master_arm', 'master_arm', 1, 0) // unmarked, SAFE, ARM
  turned('gear', 'gear_handle', [1, 0]) // down, up
  w.gear_emergency = { read: () => (other('gear_handle_twist') > 0 ? 1 : 0), set: (v) => { if (v) theirs.gear_handle?.pull?.() } }
  if (theirs.brake_handle) w.brake_emergency = { read: () => (other('brake_handle') === 1 && other('brake_handle_twist') !== 1 ? 1 : 0), set: (v) => { if (other('brake_handle_twist') !== 1) theirs.brake_handle.set?.(v) } }
  push('horn_silence', () => theirs.gear_silence?.press?.())
  push('stores_jettison', () => game.act('jettison.emergency'))
  for (const side of ['left', 'right']) push(`fire_${side}`, () => { if (other(`fire_${side}`) !== 1) theirs[`fire_${side}`]?.press?.(); theirs.extinguisher?.press?.() }) // cuts the engine off and lets the bottle go
  push('fire_bay', () => theirs.extinguisher?.press?.())
  push('fire_auxiliary', () => { theirs.auxiliary_power?.set?.(1); theirs.extinguisher?.press?.() })
  w.canopy_jettison = { read: () => other('canopy_jettison'), set: (v) => { if (v) theirs.canopy_jettison?.pull?.() }, pull: () => theirs.canopy_jettison?.pull?.() }
  turned('canopy_switch', 'canopy_switch', [2, 1, 0]) // DOWN, HOLD, UP

  // the port console
  if (theirs.lights_landing) w.light_landing = { // TAXI, OFF, LDG: the game has the one lamp for both
    read: () => (other('lights_landing') === 0 ? (s.light_landing === 0 ? 0 : 2) : 1),
    set: (v) => {
      s.light_landing = v
      theirs.lights_landing.set?.(v === 1 ? 1 : 0)
    },
  }
  for (const [name, one] of [['light_formation', 'lights_formation'], ['light_position', 'lights_position']]) if (theirs[one]) w[name] = { read: () => Math.round(other(one) * 2), set: (v) => theirs[one].set?.(v / 2) }
  if (theirs.lights_strobe) w.light_strobe = { read: () => (other('lights_strobe') === 1 ? 0 : 1), set: (v) => theirs.lights_strobe.set?.(v ? 0 : 1) } // OFF, on
  turned('refuel_door', 'fuel_probe', [1, 0]) // CLOSE, OPEN
  if (theirs.brake_handle_twist) w.brake_parking = { read: () => (other('brake_handle_twist') === 1 ? 1 : 0), set: (v) => theirs.brake_handle_twist.set?.(v ? 1 : 2) }
  push('fuel_dump', () => game.act('dump'))
  for (const side of ['left', 'right']) if (theirs[`fire_${side}`]) w[`engine_${side}`] = { read: () => other(`fire_${side}`), set: (v) => { if (v !== other(`fire_${side}`)) theirs[`fire_${side}`].press?.() } } // run, CUTOFF under its guard
  placed('auxiliary', 'auxiliary_power', 1, 0) // unmarked, OFF, START
  placed('bleed_air', 'bleed_air', 0, 2) // unmarked, OFF, on
  turned('battery', 'battery', [1, 0]) // OFF, ON
  for (const side of ['left', 'right']) turned(`generator_${side}`, `generator_${side}`, [1, 0]) // OFF, on

  // the starboard console
  for (const [name, one] of LEVELS) if (theirs[one]) w[name] = theirs[one]
  if (theirs.lights_mode) w.lighting_night = { // unmarked, day, night
    read: () => (other('lights_mode') === 0 ? 2 : Math.min(1, s.lighting_night)),
    set: (v) => {
      s.lighting_night = v
      theirs.lights_mode.set?.(v === 2 ? 0 : 1)
    },
  }

  // the integrated control panel
  for (const group of GROUPED) asks(group, `group:${group}`)
  push('identify', (f) => { // pressed again with its page up, it answers a controller's call
    if (own.screens.group === 'identify') perform(game, own, f, 'identify')
    own.screens.group = 'identify'
  })
  for (let k = 0; k <= 9; k++) asks(`digit_${k}`, `digit:${k}`)
  for (let k = 1; k <= 5; k++) asks(`line_${k}`, `line:${k - 1}`)
  asks('clear', 'wipe')
  asks('enter', 'enter')
  asks('raise', 'step:1')
  asks('lower', 'step:-1')

  // the keys round each display do what the words beside them say
  for (const screen of Object.keys(screens.PLACE) as screens.Screen[])
    for (const [edge, places] of Object.entries(screens.PLACE[screen]))
      places.forEach((_, k) => push(`display_${screen}_${edge}_${k + 1}`, (f) => {
        const one = f.power.main || KEPT_LIT.includes(screen) ? screens.legends(own.screens, f, screen)[`${edge as screens.Edge}_${k + 1}`] : undefined
        if (one) perform(game, own, f, one.ask)
      }))
  return w
}

// ---- the cockpit ----

const KEPT_LIT: readonly screens.Screen[] = ['front_left', 'front_right'] // the two the battery keeps, with the standby instruments
const EVERY: Partial<Record<screens.Screen, number>> = { left: 0.05, right: 0.05, lower: 0.1, front_left: 0.1, front_right: 0.04 } // s
const FULL = 0.6 // where a brightness knob rests, and shows its display as bright as it goes

export function start(game: Game, points: Points): Station {
  const own = kept(points)
  let last: Flight | null = null
  const wires = wired(game, own, () => last)
  const knob = (...names: string[]) => names.reduce((share, name) => share * Math.min(1, (own.switches[name] ?? FULL) / FULL), 1)
  const faces = (Object.keys(screens.SIZE) as screens.Screen[]).map((screen): Face => ({
    glass: `display_${screen}`, ...screens.SIZE[screen], ...(EVERY[screen] && { every: EVERY[screen] }),
    bright: (f) => (f.power.main || (KEPT_LIT.includes(screen) && f.power.battery) ? knob(`display_${screen}_bright`, 'lighting_displays', 'display_brightness') : 0),
    draw: (on, f) => screens.draw(on, own.screens, f, screen),
    touch: (x, y, phase, way) => {
      if (!last) return
      if (phase === 'wheel' && screen === 'centre') perform(game, own, last, `range:${way > 0 ? 1 : -1}`)
      else if (phase === 'wheel' && (screen === 'left' || screen === 'right' || screen === 'lower')) {
        const { length } = screens.PAGES, at = screens.PAGES.indexOf(screens.paged(own.screens, last, screen))
        own.screens.page[screen] = screens.PAGES[(at + (way > 0 ? length - 1 : 1)) % length]
      } else if (phase === 'down') {
        const asked = screens.touch(own.screens, last, screen, x, y)
        if (asked) perform(game, own, last, asked)
      }
    },
  }))
  for (const number of [0, 1, 2, 3, 4, null])
    faces.push({
      glass: `controller_${number === null ? 'scratch' : number + 1}`, ...screens.WINDOW, every: 0.1, bright: (f) => (f.power.main || f.power.battery ? knob('controller_brightness') : 0), draw: (on, f) => screens.line(on, own.screens, f, number),
      touch: (_x, _y, phase) => { if (phase === 'down' && last && number !== null) perform(game, own, last, `line:${number}`) },
    })
  return {
    wires, faces,
    symbols: { field: hud.FIELD, legible: hud.LEGIBLE, bright: (f) => (f.power.main ? Math.min(1, (game.wires.symbology_brightness?.read?.() ?? 1) / FULL) : 0), draw: (on, f, scale) => hud.draw(on, f, game.wires.symbology_reject?.read?.() ?? 0, scale) },
    lamps: (f) => lit(own, f, Object.keys(points.cockpit.lamps ?? {})),
    step: (f) => {
      last = f
      // the jet starts its own engines, one at a time, while the auxiliary unit gives it air
      const crank = game.wires.engine_crank, side = f.engines.findIndex((one, k) => one.speed < 0.3 && (f.throttles[k] ?? -1) >= 0 && game.wires[k ? 'fire_right' : 'fire_left']?.read?.() !== 1)
      if (crank && side >= 0 && side < 2 && f.auxiliary >= 1 && f.fuel.inside > 0 && crank.read?.() === 1) crank.set?.(side ? 2 : 0)
    },
  }
}

const [document] = Object.values(import.meta.glob<Points>('../assets/f22-cockpit-new.json', { import: 'default', eager: true })) as (Points | undefined)[]
const model = built['f22-cockpit-new.glb']
// cockpit is the jet's, once tools/f22 has built it.
export const cockpit: Cockpit | null = document && model ? { model, points: document, languages: ['english'], start: (game) => start(game, document) } : null
