// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Rafale's cockpit at work (claude/plans/air-rafale.md, Cockpit): its screens and
// head-up display fed with how the jet stands (station.ts), its switches tied to the
// game's, and which lamps are lit.
//
// Guessed, since no source open to us says: what stands on in flight, what the knob of
// BULL, BINGO and DEST gives the key pad's UPD to change, what each place of the stores
// switch lets go, the caption windows' words, which no photo can be read for, and the
// levers beside the throttle taken as each engine's start and stop.
import type { Points } from './cockpit'
import { model as named } from './rafale'
import * as hud from './rafale-hud'
import * as screens from './rafale-screens'
import { ordered, type Caution, type Cockpit, type Entry, type Face, type Flight, type Game, type Station, type Wire } from './station'

// ---- what the cockpit keeps itself ----

export interface Own {
  screens: screens.Own
  switches: Record<string, number> // where each stands that the game does not hold
  feet: number // how far the pedals stand forward, -1 to 1
}
const RUNNING: Record<string, number> = { computer_one: 1, computer_two: 1, voice: 2, suit: 1, bright_level: 1, bright_small: 1, bright_side: 1 } // where each stands in a jet that flies
export const kept = (points: Pick<Points, 'joints'>): Own => ({
  screens: screens.fresh(),
  switches: Object.fromEntries(
    Object.entries(points.joints).flatMap(([name, joint]) => (joint.positions || joint.smooth ? [[name, RUNNING[name] ?? joint.rest ?? 0]] : []))
  ),
  feet: 0,
})

const clamp = (value: number) => Math.max(0, Math.min(1, value))

// ---- what a touch asks of the jet ----

const D = Math.PI / 180
// UNIT is what a number typed for each is in, against the game's own.
const UNIT: Partial<Record<Entry, number>> = { altitude: 0.3048, speed: 0.514444, heading: D }
const LONGEST: Partial<Record<Entry | 'waypoint', number>> = { radio_one: 6, radio_two: 6, code: 4, waypoint: 2, heading: 3, speed: 3, altitude: 5, bingo: 4 }

// enter hands over what was typed: a radio's MHz with three digits before the point, a
// height in feet, a speed in knots, a heading by the compass, or a waypoint's number.
export function enter(game: Game, own: Own, f: Flight): void {
  const pad = own.screens.pad
  if (!pad) return
  const { what, digits } = pad, radio = what === 'radio_one' || what === 'radio_two', value = Number(digits)
  let taken = digits.length >= (radio ? 3 : 1)
  if (taken && what === 'waypoint') {
    taken = f.route.some((one) => one.number === value)
    if (taken) game.steer(value)
  } else if (taken && what !== 'waypoint') taken = game.enter(what, radio ? value / 10 ** (digits.length - 3) : value * (UNIT[what] ?? 1) + (what === 'heading' ? f.variation : 0))
  if (taken) own.screens.pad = null
  else pad.wrong = true
}

// perform does what a touch or a key asked (rafale-screens touch).
export function perform(game: Game, own: Own, f: Flight, asked: string): void {
  const [what, name, page] = asked.split(':'), s = own.screens, theirs = game.wires
  switch (what) {
    case 'menu': s.menu = s.menu === name ? null : (name as screens.Side); break
    case 'page': s.page[name as screens.Side] = page as screens.Page; s.menu = null; break
    case 'contact': game.choose(name); break
    case 'weapon': game.select(name); break
    case 'waypoint': game.steer(Number(name)); break
    case 'arm': theirs.master_arm?.set?.(f.armed ? 1 : 0); break
    case 'radar': theirs.sensor_radar?.set?.(f.scan?.on ? 1 : 2); break
    case 'width': game.act('radar.width'); break
    case 'bars': game.act('radar.bars'); break
    case 'scan': game.act('radar.mode'); break
    case 'jammer': theirs.jammer_mode?.set?.(f.countermeasures.jamming ? 0 : 4); break
    case 'silent': theirs.sensor_radar?.set?.(1); theirs.jammer_mode?.set?.(0); break
    case 'read': s.read = f.cautions.map((one) => one.name); if (f.caution) theirs.master_caution?.press?.(); break
    case 'throttle': theirs.throttle_automatic?.press?.(); break
    case 'approach': s.page.left = 'NAV'; if (f.mode !== 'navigation') perform(game, own, f, 'mode:navigation'); break
    case 'hold': {
      const held = f.autopilot.on && (name === 'barometric' ? f.autopilot.altitude : f.autopilot.heading) !== null
      game.hold(held ? '' : (name as 'barometric' | 'select'))
      break
    }
    case 'mode':
      if (name === 'navigation') { if (f.mode !== 'navigation') game.act(f.mode === 'ground' ? 'mode.ground' : 'mode.air') }
      else if (name === 'ground') { if (f.mode !== 'ground') game.act('mode.ground') }
      else if (f.mode !== 'missile' && f.mode !== 'gun') game.act('mode.air')
      break
    case 'type': s.pad = s.pad?.what === name ? null : { what: name as Entry, digits: '', wrong: false }; break
    case 'digit': if (s.pad) s.pad = { ...s.pad, digits: (s.pad.wrong ? '' : s.pad.digits).slice(0, (LONGEST[s.pad.what] ?? 6) - 1) + name, wrong: false }; break
    case 'clear': s.pad = s.pad?.digits ? { ...s.pad, digits: '', wrong: false } : null; break
    case 'enter': enter(game, own, f); break
  }
}

// ---- the lamps ----

// lit is the lamps on now: three windows each side under the coaming, ten captions on the
// starboard column, three lamps over the arming switch and those of the gear.
export function lit(f: Flight, all: Iterable<string>): Set<string> {
  if (!f.power.battery && !f.power.main) return new Set()
  if (f.lights.test) return new Set(all)
  const has = (...names: Caution[]) => f.cautions.some((one) => names.includes(one.name)), flash = f.time % 0.5 < 0.3
  const warned = f.cautions.some((one) => one.level === 'warning'), down = f.gear > 0.98
  const on: Record<string, boolean> = {
    coaming_left_1: f.autopilot.on, coaming_left_2: f.caution, coaming_left_3: warned && flash,
    coaming_right_1: warned && flash, coaming_right_2: f.caution, coaming_right_3: f.threats.some((one) => one.level === 'launch') && flash,
    caption_1: f.drive('probe') > 0.02 || has('probe'), caption_2: has('engine_fire_left', 'engine_fire_right', 'fuel_fire'),
    caption_3: has('gear_nose', 'gear_left', 'gear_right') || f.alarm === 'gear', caption_4: f.cautions.some((one) => one.level === 'caution'),
    caption_5: has('engine_left', 'flameout_left', 'engine_fire_left'), caption_6: has('engine_right', 'flameout_right', 'engine_fire_right'), caption_7: has('flight_controls', 'mechanical'),
    caption_8: f.hydraulics.some((share) => share < 0.6), caption_9: has('generator_left', 'generator_right', 'generators', 'battery'), caption_10: has('fuel_low', 'fuel_bingo', 'fuel_leak'),
    arm_amber: f.armed, arm_blue: f.mode === 'ground', arm_green: Boolean(f.armed && f.weapon?.ready),
    gear_nose: down && !has('gear_nose'), gear_left: down && !has('gear_left'), gear_right: down && !has('gear_right'), gear_moving: f.gear > 0.02 && !down,
    flight_controls: !has('flight_controls', 'mechanical'), radio: f.power.main,
  }
  return new Set([...all].filter((name) => on[name]))
}

// ---- controls ----

// wired ties the switches to the game. A lever runs from its lowest place up, a knob
// clockwise. seen gives the last frame's state.
export function wired(game: Game, own: Own, seen: () => Flight | null): Record<string, Wire> {
  const w: Record<string, Wire> = {}, theirs = game.wires, s = own.switches
  for (const name of Object.keys(s)) w[name] = { read: () => s[name], set: (v) => void (s[name] = v) }

  const push = (name: string, press: (f: Flight) => void) => void (w[name] = { press: () => { const f = seen(); if (f) press(f) } })
  const button = (name: string, other: string) => push(name, () => theirs[other]?.press?.())
  const shows = (name: string, read: (f: Flight) => number) => void (w[name] = { read: () => { const f = seen(); return f ? read(f) : 0 } })
  const other = (name: string) => theirs[name]?.read?.() ?? 0
  const turned = (name: string, one: string, order: readonly number[]) => { if (theirs[one]) w[name] = ordered(theirs[one], order) }

  // the hands, the feet and what they carry: moved by the game, a click only touches them
  shows('stick_pitch', (f) => f.stick.aft)
  shows('stick_roll', (f) => f.stick.right)
  shows('throttle', (f) => { const at = f.throttles[0] ?? 0; return at < 0 ? -0.1 : at <= 1 ? 0.75 * at : 0.75 + 0.25 * Math.min(at - 1, 1) }) // the build's: cut off, idle, full dry, full reheat
  for (const name of ['pedal_left', 'pedal_right']) shows(name, (f) => f.stick.yaw)
  shows('canopy', (f) => f.drive('canopy'))
  w.pedal_adjust = { read: () => own.feet }
  for (const [name, one] of [
    ['trigger', 'stick_trigger'], ['weapon_release', 'stick_release'], ['stick_paddle', 'stick_paddle'], ['trim_lateral', 'stick_trim_lateral'], ['sensor_lateral', 'stick_sensor_lateral'],
    ['cursor_lateral', 'throttle_designator_lateral'], ['cursor_vertical', 'throttle_designator_longitudinal'], ['cursor_press', 'throttle_designator_press'], ['throttle_automatic', 'throttle_automatic'], ['eject', 'seat_ejection'],
  ]) w[name] = { read: () => other(one) }
  w.trim_vertical = { read: () => -other('stick_trim_longitudinal') } // forward is +1 here and -1 there
  w.sensor_vertical = { read: () => -other('stick_sensor_longitudinal') }
  w.throttle_brake = { read: () => other('throttle_speedbrake') - 1 }
  w.throttle_decoys = { read: () => 1 - (theirs.throttle_dispense?.read?.() ?? 1) }
  push('throttle_automatic', () => theirs.throttle_automatic?.press?.())
  w.seat_bucket = { read: () => other('seat_bucket') } // the seat on its rails, where the motor has it
  w.seat_height = { read: () => 1 + Math.sign(other('seat_height')), act: (way) => theirs.seat_height?.act?.(way) } // down, middle, up
  if (theirs.seat_safety) w.seat_safety = theirs.seat_safety // SAFE, ARMED

  // the port column
  turned('arm', 'master_arm', [1, 0]) // SAFE, ARM
  push('jettison', () => game.act(s.stores_select === 0 ? 'jettison.emergency' : 'jettison.tanks')) // ST2, the lowest, throws off all; ST1 and A/A keep the missiles
  turned('gear', 'gear_handle', [1, 0]) // down, up
  push('gear_override', () => theirs.gear_handle?.pull?.())
  turned('hook', 'hook_handle', [0, 1]) // up, down
  if (theirs.lights_landing) w.light_landing = { // OFF, TAXI, ON: the game has the one lamp for both
    read: () => (other('lights_landing') === 0 ? Math.max(1, s.light_landing) : 0),
    set: (v) => {
      s.light_landing = v
      theirs.lights_landing.set?.(v ? 0 : 1)
    },
  }
  w.power = { // OFF, TEST, NORM, STBY, BATT, as the knob goes round
    read: () => (theirs.battery?.read?.() === 1 ? 0 : other('generator_left') === 1 && other('generator_right') === 1 ? 4 : s.power === 1 || s.power === 3 ? s.power : 2),
    set: (v) => {
      s.power = v
      theirs.battery?.set?.(v === 0 ? 1 : 0)
      for (const name of ['generator_left', 'generator_right']) theirs[name]?.set?.(v === 0 || v === 4 ? 1 : 0)
      if (v === 1) theirs.lights_test?.set?.(0)
    },
  }
  for (const name of ['reset_ac', 'reset_dc']) push(name, () => { for (const one of ['generator_left', 'generator_right']) if (s.power !== 0 && s.power !== 4) theirs[one]?.set?.(0) })
  button('reset_controls', 'flight_reset')
  button('reset_engines', 'master_caution')
  for (const [name, one, side] of [['engine_left', 'fire_left', 0], ['engine_right', 'fire_right', 2]] as const) // STOP, IDLE, NORM
    w[name] = {
      read: () => (other(one) === 1 ? 0 : Math.max(1, s[name] ?? 2)),
      set: (v) => {
        s[name] = v
        if ((v === 0) !== (other(one) === 1)) theirs[one]?.press?.()
        if (v !== 1) return
        theirs.auxiliary_power?.set?.(0)
        theirs.engine_crank?.set?.(side)
      },
    }

  // the port console
  turned('identification', 'identification_mode', [2, 1, 0]) // OFF, NORM, the alert too
  turned('identification_zero', 'identification_keys', [1, 2]) // NORM, ZERO under its guard
  turned('identification_emergency', 'identification_master', [1, 0]) // NORM, EMGY under its guard
  button('identify', 'upfront_identify')
  turned('symbology', 'symbology_reject', [2, 1, 0]) // the head-up display's OFF, part and all
  button('jettison_select', 'jettison_select_button')
  w.rudder_trim = { read: () => s.rudder_trim, set: (v) => { s.rudder_trim = v; if (v !== 1) theirs.trim_rudder?.act?.(v - 1) } } // left, middle, right, sprung to the middle
  turned('flight_backup', 'spin_recovery', [1, 0]) // MAIN, BACKUP
  for (const [name, one] of [
    ['light_consoles', 'lights_console'], ['light_instruments', 'lights_instrument'], ['light_flood', 'lights_flood'], ['light_exterior', 'lights_position'], ['light_formation', 'lights_formation'],
    ['bright_head', 'symbology_brightness'], ['volume_first', 'upfront_volume_1'], ['volume_second', 'upfront_volume_2'], ['volume_missile', 'volume_weapon'], ['volume_navigation', 'volume_navigation'],
  ]) if (theirs[one]) w[name] = theirs[one]
  push('mute', () => game.act('tone.silence'))

  // the starboard column
  button('caption_reset', 'master_caution')
  if (theirs.standby_altimeter_set?.act) w.standby_set = { act: theirs.standby_altimeter_set.act }
  push('standby_standard', () => void game.enter('pressure', 1013.25))
  push('standby_test', () => theirs.lights_test?.set?.(0))

  // the starboard console
  turned('laser', 'sensor_laser', [1, 0]) // OFF, ON
  if (theirs.canopy_switch) w.canopy_switch = ordered(theirs.canopy_switch, [2, 1, 0]) // shut, hold, open
  w.canopy_cut = { read: () => other('canopy_jettison'), set: (v) => { if (v) theirs.canopy_jettison?.pull?.() }, pull: () => theirs.canopy_jettison?.pull?.() }
  w.brake_parking = { read: () => (other('brake_handle_twist') === 1 ? 1 : 0), set: (v) => theirs.brake_handle_twist?.set?.(v ? 1 : 2) }
  w.probe = theirs.fuel_probe ? ordered(theirs.fuel_probe, [1, 0]) : { read: () => 0 } // shut, open: the probe is fixed, and this only readies the tanks
  push('light_red', () => theirs.lights_test?.set?.(0))
  push('light_green', () => theirs.lights_mode?.set?.(theirs.lights_mode.read?.() === 0 ? 1 : 0)) // the night goggles' lighting

  return w
}

// ---- the cockpit ----

// GLASS is the points file's name for each screen, how often it is drawn, s, the knob
// that dims it, and whether the battery keeps it.
const GLASS: Record<screens.Screen, { glass: string; every?: number; knob: string; kept?: boolean }> = {
  level: { glass: 'display_level', knob: 'bright_level' }, left: { glass: 'display_left', every: 0.04, knob: 'bright_side' }, right: { glass: 'display_right', every: 0.04, knob: 'bright_side' },
  keys: { glass: 'display_keys', every: 0.1, knob: 'bright_small' }, hold: { glass: 'display_hold', every: 0.1, knob: 'bright_small' },
  standby: { glass: 'display_standby', every: 0.04, knob: 'bright_small', kept: true }, fuel: { glass: 'display_fuel', every: 0.2, knob: 'bright_small', kept: true },
}
const TOUCHED: screens.Screen[] = ['level', 'left', 'right', 'keys', 'hold']

export function start(game: Game, points: Points): Station {
  const own = kept(points)
  let last: Flight | null = null
  const wires = wired(game, own, () => last)
  const knob = (name: string) => clamp(wires[name]?.read?.() ?? 1)
  const faces = (Object.keys(GLASS) as screens.Screen[]).map((screen): Face => {
    const { glass, every, knob: name, kept: battery } = GLASS[screen]
    return {
      glass, ...screens.SIZE[screen], ...(every !== undefined && { every }),
      bright: (f) => (f.power.main || (battery && f.power.battery) ? 0.15 + 0.85 * knob(name) : 0),
      draw: (on, f) => screens.draw(on, own.screens, f, screen),
      ...(TOUCHED.includes(screen) && {
        touch: (x: number, y: number, phase: string, way: number) => {
          if (!last?.power.main) return
          if (phase === 'wheel' && screen === 'level') {
            if (last.scan) game.act(way > 0 ? 'range.up' : 'range.down')
            else own.screens.range = Math.max(18520, Math.min(296320, own.screens.range * (way > 0 ? 2 : 0.5)))
          } else if (phase === 'wheel' && (screen === 'left' || screen === 'right')) {
            const { length } = screens.PAGES, at = screens.PAGES.indexOf(own.screens.page[screen])
            own.screens.page[screen] = screens.PAGES[(at + (way > 0 ? length - 1 : 1)) % length]
          } else if (phase === 'down') {
            const asked = screens.touch(own.screens, last, screen, x, y)
            if (asked) perform(game, own, last, asked === 'type:update' ? ['', 'type:bingo', 'type:waypoint'][own.switches.data_select ?? 2] : asked)
          }
        },
      }),
    }
  })
  return {
    wires, faces,
    symbols: { field: hud.FIELD, legible: hud.LEGIBLE, draw: (on, f, scale) => { if (f.power.main) hud.draw(on, f, scale) } },
    lamps: (f) => lit(f, Object.keys(points.cockpit.lamps ?? {})),
    step: (f, seconds) => {
      last = f
      const way = (own.switches.rudder_adjust ?? 1) - 1 // RUDDER: the pedals run while it is held
      own.feet = Math.max(-1, Math.min(1, own.feet + way * seconds * 0.3))
      own.screens.read = own.screens.read.filter((name) => f.cautions.some((one) => one.name === name))
    },
  }
}

const documents = import.meta.glob<Points>('../assets/rafale-cockpit{,-new}.json', { import: 'default', eager: true })
const document = (documents['../assets/rafale-cockpit.json'] ?? documents['../assets/rafale-cockpit-new.json']) as Points | undefined
const model = named('rafale-cockpit')
// cockpit is the jet's, once tools/rafale has built it.
export const cockpit: Cockpit | null = document && model ? { model, points: document, languages: ['english'], start: (game) => start(game, document) } : null
