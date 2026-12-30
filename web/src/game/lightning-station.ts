// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-35's cockpit at work (claude/plans/air-f35.md), one for the A, C and B: what
// the game tells every cockpit (station.ts) put into what this one's large display,
// standby display and helmet read, its switches tied to the game's, and which lamps
// are lit. The jet's own units stay in the drawings; all is metric here.
//
// Guessed, since no source open to us says: the words of the cautions, how dim the
// displays' and the helmet's night settings are, how the start runs by itself, and
// which button shows the world through the jet.
import type { Points } from './cockpit'
import { built } from './lightning'
import * as panorama from './panorama'
import * as standby from './standby'
import { ordered, type Caution, type Cockpit, type Face, type Flight, type Game, type Station, type Wire } from './station'
import * as visor from './visor'

const PSI = 1 / 6.894757, MILES = 1 / 1852

// ---- words ----

// NAMES are the store codes as the displays write them.
const NAMES: Record<string, string> = { gun: 'GUN', '9m': 'AIM-9M', '9x': 'AIM-9X', '120c': 'AIM-120' }
const named = (code: string) => NAMES[code] ?? code.toUpperCase()
const MODES: Record<Flight['mode'], string> = { navigation: 'NAV', missile: 'AA', gun: 'GUN', ground: 'AG' }

// WORDS are the cautions' on the display and the visor. One engine has one set.
export const WORDS: Readonly<Record<Caution, string>> = {
  engine_fire_left: 'ENGINE FIRE', engine_fire_right: 'ENGINE FIRE', fuel_fire: 'FUEL FIRE', flameout_left: 'FLAMEOUT', flameout_right: 'FLAMEOUT', engine_left: 'ENGINE', engine_right: 'ENGINE',
  generator_left: 'GENERATOR', generator_right: 'GENERATOR', generators: 'GENERATOR', battery: 'BATTERY', bleed_left: 'BLEED AIR', bleed_right: 'BLEED AIR', accumulator_auxiliary: 'IPP', accumulator_brake: 'BRAKE ACCUM',
  fuel_low: 'FUEL LOW', fuel_bingo: 'BINGO', fuel_home: 'HOME FUEL', fuel_leak: 'FUEL LEAK', flight_controls: 'FLT CONTROL', mechanical: 'FLT CONTROL', structure: 'STRUCTURE', gear_nose: 'NOSE GEAR', gear_left: 'LEFT GEAR', gear_right: 'RIGHT GEAR',
  wing_unlocked: 'WING UNLOCK', canopy: 'CANOPY', probe: 'PROBE', brake_parking: 'PARK BRAKE', antiskid: 'ANTISKID', seat: 'SEAT SAFE', autopilot: 'AUTOPILOT', computer_one: 'PROCESSOR 1', computer_two: 'PROCESSOR 2',
  inertial: 'INS', position: 'POSITION', satellite: 'GPS', identification: 'IFF', helmet: 'HMD', countermeasures: 'EXPENDABLES', lift: 'LIFT FAN',
}

// told is what is wrong, each word once at the gravest level it came at.
export function told(f: Flight): panorama.State['cautions'] {
  const order = ['warning', 'caution', 'advisory'], rows: panorama.State['cautions'] = []
  for (const { name, level } of f.cautions) {
    const words = WORDS[name], row = rows.find((one) => one.words === words)
    if (!row) rows.push({ words, level })
    else if (order.indexOf(level) < order.indexOf(row.level)) row.level = level
  }
  return rows
}

// ---- what the cockpit keeps itself ----

export interface Own {
  panel: panorama.Panorama
  switches: Record<string, number> // where each stands that the game does not hold
  simulate: boolean // the master arm at SIM, which the game sees as safe
  bright: { display: number; helmet: number }
  through: boolean // the helmet shows the world through the jet
  settled: boolean // the key that asks for it has been heard once
  pedals: number // how far aft they are set, 0 to 1
  cranked: number // when the starter was last asked for, s of the game
}
export const kept = (points: Pick<Points, 'joints'>): Own => ({
  panel: panorama.fresh(),
  switches: Object.fromEntries(Object.entries(points.joints).flatMap(([name, joint]) => (joint.rest === undefined ? [] : [[name, joint.rest]]))),
  simulate: false, bright: { display: 1, helmet: 1 }, through: false, settled: false, pedals: 0, cranked: -Infinity,
})

// ---- the game's state as the displays read it ----

const slope = (f: Flight) => (f.path ? Math.asin(Math.max(-1, Math.min(1, f.path.y))) : 0)
const shown = (f: Flight) => f.steer && { name: f.steer.name || String(f.steer.number), bearing: f.steer.bearing - f.variation, range: f.steer.range, time: f.steer.time ?? 0 }

export function picture(f: Flight): panorama.State {
  const engine = f.engines[0], drive = f.drive
  return {
    mode: MODES[f.mode], clock: f.clock, heading: f.heading - f.variation, pitch: f.pitch, roll: f.roll, path: slope(f), airspeed: f.airspeed, groundspeed: f.groundspeed, mach: f.mach, load: f.load, alpha: f.alpha,
    altitude: f.altitude, radar: f.radar, climb: f.climb, weight: f.weight,
    engine: { thrust: engine?.thrust ?? 0, heat: engine?.heat ?? 0, nozzle: engine?.nozzle ?? 0, fan: engine?.fan ?? 0, core: engine?.speed ?? 0, oil: (engine?.oil ?? 0) * PSI, flow: engine?.flow ?? 0 },
    hydraulics: [(f.hydraulics[0] ?? 0) * 4000, (f.hydraulics[1] ?? f.hydraulics[0] ?? 0) * 4000],
    fuel: { inside: f.fuel.inside, capacity: f.fuel.capacity, outside: f.fuel.outside, joker: f.fuel.joker, bingo: f.fuel.bingo, dump: f.fuel.dump, refuel: drive('receptacle') > 0.02 || drive('probe') > 0.02 },
    surfaces: { flaperon: [drive('trailing.left'), drive('trailing.right')], tail: [drive('stabilator.left'), drive('stabilator.right')], rudder: [drive('rudder.left'), drive('rudder.right')], slat: drive('slat') },
    stick: [f.stick.right, f.stick.aft], gear: f.gear, autopilot: f.autopilot.on, throttle: f.autopilot.throttle,
    rounds: f.loads.filter((one) => one.name && one.count > 0).map((one) => ({ station: one.station, name: named(one.name), count: one.count })), gun: f.gun, weapon: f.weapon ? named(f.weapon.name) : '', armed: f.armed,
    cautions: told(f), contacts: f.contacts, route: f.route.map((one) => ({ north: one.north, east: one.east, next: one.number === f.steer?.number })), steer: shown(f), radios: [f.radios[0] ?? '', f.radios[1] ?? ''],
  }
}

export function sight(f: Flight): visor.State {
  const { weapon } = f, grave = told(f).find((one) => one.level === 'warning')
  return {
    nose: f.body.forward, path: f.path ?? f.body.forward, heading: f.heading - f.variation, airspeed: f.airspeed, groundspeed: f.groundspeed, mach: f.mach, load: f.load, peak: f.most, alpha: f.alpha, altitude: f.altitude, radar: f.radar, climb: f.climb,
    acceleration: f.acceleration, thrust: f.engines[0]?.thrust ?? 0, landing: f.gear > 0.99,
    weapon: weapon && f.mode !== 'navigation' ? { name: named(weapon.name), count: weapon.count, armed: f.armed, ready: weapon.ready, toward: weapon.toward } : null,
    contacts: f.contacts, steer: shown(f), warning: f.alarm === 'terrain' ? 'PULL UP' : (grave?.words ?? ''),
  }
}

// ---- lamps ----

// lit is every lamp that is on. The hook's control is the B's conversion lever.
export function lit(f: Flight, wires: Readonly<Record<string, Wire>>, jump: boolean, all: Iterable<string>): Set<string> {
  if (!f.power.battery) return new Set()
  if (f.lights.test) return new Set(all)
  const at = (name: string) => wires[name]?.read?.() ?? 0, down = wires.gear_handle?.read ? at('gear_handle') === 1 : f.gear > 0.5
  const on: Record<string, boolean> = {
    brake_applied: at('parking_brake') === 1,
    [jump ? 'conversion_button' : 'hook_button']: at('lever') === 1,
    gear_handle: f.alarm === 'gear' || (down ? f.gear < 0.99 : f.gear > 0.01),
  }
  return new Set([...all].filter((name) => on[name]))
}

// ---- controls ----

const clamp = (value: number) => Math.max(0, Math.min(1, value))
const RUN = 0.55 // the engine's speed at which it needs the starter no more

// ask does what a touch of the large display wants of the jet.
export function ask(game: Game, f: Flight, wanted: string): void {
  const at = wanted.indexOf(':'), what = at < 0 ? wanted : wanted.slice(0, at), which = at < 0 ? '' : wanted.slice(at + 1)
  if (what === 'dump') game.act('dump')
  else if (what === 'refuel') game.act('probe')
  else if (what === 'arm') game.wires.master_arm?.set?.(f.armed ? 1 : 0)
  else if (what === 'reset') game.wires.flight_reset?.press?.()
  else if (what === 'autopilot') game.hold(f.autopilot.on ? '' : 'attitude')
  else if (what === 'throttle') game.act('atc')
  else if (what === 'contact') game.choose(which)
  else if (what === 'weapon') {
    const code = which === 'GUN' ? 'gun' : f.loads.find((one) => one.count > 0 && named(one.name) === which)?.name
    if (code) game.select(code)
  }
}

// touch is a finger on one half of the large display, or the wheel over it.
export function touch(game: Game, own: Own, f: Flight, half: 0 | 1, x: number, y: number, phase: string, way: number): void {
  if (phase === 'wheel') game.act(way > 0 ? 'range.up' : 'range.down')
  if (phase !== 'down') return
  const before = own.panel.range, wanted = panorama.press(own.panel, picture(f), half, x, y)
  if (own.panel.range !== before) game.act(own.panel.range > before ? 'range.up' : 'range.down') // the game's range, which the page follows
  else if (wanted) ask(game, f, wanted)
}

// wired ties the controls to the game. A lever runs from its lowest or its rearmost
// position, a knob clockwise. seen gives the last frame's state. One without a wire
// moves only itself. `lever` is the hook's or the conversion's, under no joint's name.
export function wired(game: Game, own: Own, seen: () => Flight | null): Record<string, Wire> {
  const w: Record<string, Wire> = {}, theirs = game.wires, s = own.switches
  const other = (name: string) => theirs[name]?.read?.() ?? 0
  const same = (name: string, one = name) => { if (theirs[one]) w[name] = theirs[one] }
  const turned = (name: string, one: string, order: readonly number[]) => { if (theirs[one]) w[name] = ordered(theirs[one], order) }
  const held = (name: string, then?: (value: number) => void) => void (w[name] = { read: () => s[name] ?? 0, set: (v) => { s[name] = v; then?.(v) } })
  const shows = (name: string, read: (f: Flight) => number) => void (w[name] = { read: () => { const f = seen(); return f ? read(f) : 0 } })
  const push = (name: string, press: () => void) => void (w[name] = { press })
  const rocker = (name: string, step: (way: number) => void) => void (w[name] = { set: (v) => { if (v) step(v) } })

  // what the hands, the feet and the seat's motor move
  shows('stick_pitch', (f) => f.stick.aft)
  shows('stick_roll', (f) => f.stick.right)
  shows('throttle', (f) => { const at = f.throttles[0] ?? 0; return at <= 1 ? 0.75 * Math.max(0, at) : 0.75 + 0.25 * Math.min(at - 1, 1) }) // idle, full dry, full reheat
  for (const name of ['pedal_left', 'pedal_right']) shows(name, (f) => f.stick.yaw)
  shows('canopy_frame', (f) => f.drive('canopy'))
  w.pedal_adjust = { read: () => own.pedals }
  w.canopy_gone = { read: () => other('canopy_jettison') }
  w.stick_trigger = { read: () => 2 * other('stick_trigger') }
  w.stick_weapon_longitudinal = { read: () => (theirs.stick_weapon ? other('stick_weapon') - 1 : 0) }
  for (const name of ['throttle_speedbrake', 'throttle_dispense']) w[name] = { read: () => (theirs[name] ? other(name) - 1 : 0) }
  w.throttle_elevation = { read: () => (theirs.throttle_elevation ? 2 * other('throttle_elevation') - 1 : 0) }
  for (const name of ['stick_paddle', 'stick_release', 'stick_undesignate', 'stick_trim_longitudinal', 'stick_trim_lateral', 'stick_sensor_longitudinal', 'stick_sensor_lateral', 'throttle_cage', 'throttle_designator_longitudinal', 'throttle_designator_lateral', 'seat_bucket', 'seat_ejection', 'seat_height', 'seat_safety']) same(name)
  push('stick_event', () => { own.through = !own.through })

  // the panel left of the display
  const jump = game.type === 'f35b', lever = { read: () => other('hook_handle') }
  w.lever = lever
  w.hook_button_gone = { read: () => (jump ? 1 : 0) }
  w.conversion_button_gone = { read: () => (jump ? 0 : 1) }
  for (const name of ['hook_button', 'conversion_button']) push(name, () => game.act('hook'))
  same('gear_handle')
  held('gear_extension', (v) => { if (v === 1) game.act('gear.emergency') })
  turned('lights_landing', 'lights_landing', [1, 0]) // off, on
  held('jettison_emergency', (v) => { if (v === 1) theirs.jettison_emergency?.press?.() })
  w.parking_brake = { read: () => (other('brake_handle_twist') === 1 ? 1 : 0), set: (v) => (v ? theirs.brake_handle_twist?.set?.(1) : theirs.brake_handle?.set?.(0)) }

  // right of it, and on the pedestal
  if (theirs.master_arm) w.master_arm = { // SIM, SAFE, ARM
    read: () => (other('master_arm') === 0 ? 2 : own.simulate ? 0 : 1),
    set: (v) => {
      own.simulate = v === 0
      theirs.master_arm.set?.(v === 2 ? 0 : 1)
    },
  }
  held('helmet_mode')
  held('display_mode')
  rocker('helmet_brightness', (way) => { own.bright.helmet = clamp(own.bright.helmet + way * 0.1) })
  rocker('display_brightness', (way) => { own.bright.display = clamp(own.bright.display + way * 0.1) })
  if (theirs.upfront_volume_1) w.volume_voice = { read: theirs.upfront_volume_1.read, set: (v) => { theirs.upfront_volume_1.set?.(v); theirs.upfront_volume_2?.set?.(v) } }
  same('volume_weapon')
  same('volume_warning')
  same('standby_knob', 'standby_altimeter_set')
  push('standby_button_1', () => void game.enter('pressure', 1013.25))
  rocker('pedal_adjust_handle', (way) => { own.pedals = clamp(own.pedals - way * 0.2) }) // up lets them away

  // the left console
  w.trim_rudder = { set: (v) => { if (v !== 1) theirs.trim_rudder?.act?.(v - 1) } } // left, still, right
  w.flight_reset = { set: (v) => { if (v !== 1) theirs.flight_reset?.press?.() } } // the engine's, still, the flight controls'
  turned('battery', 'battery', [1, 0]) // OFF, BATT
  w.power_package = { // OFF, on, START, held there while it runs up
    read: () => (other('auxiliary_power') === 0 && theirs.auxiliary_power && (seen()?.auxiliary ?? 0) < 1 ? 2 : (s.power_package ?? 1)),
    set: (v) => {
      s.power_package = Math.min(v, 1)
      if (v !== 1) theirs.auxiliary_power?.set?.(v === 2 ? 0 : 1)
    },
  }
  w.engine_start = { read: () => 1 - other('fire_left'), set: (v) => { if (v === other('fire_left')) theirs.fire_left?.press?.() } } // OFF, RUN
  turned('canopy_switch', 'canopy_switch', [2, 1, 0]) // CLOSE, still, OPEN
  if (theirs.canopy_crank) w.canopy_crank = { read: () => ((seen()?.drive('canopy') ?? 0) * 8) % 1, act: theirs.canopy_crank.act } // eight turns to open it

  // the right console
  same('lights_console')
  same('lights_flood')
  w.lights_position = { // OFF, EXT
    read: () => (other('lights_position') > 0 ? 1 : 0),
    set: (v) => {
      for (const name of ['lights_position', 'lights_formation']) theirs[name]?.set?.(v)
      theirs.lights_strobe?.set?.(v ? 0 : 1)
    },
  }
  turned('ice_engine', 'ice_engine', [1, 0]) // AUTO, on
  turned('cipher_fill', 'identification_keys', [1, 2]) // kept, ZEROIZE
  return w
}

// tend is what the jet does by itself: with the power package run up and the engine
// at RUN, it turns the engine until it runs, then lets the starter and the package go.
export function tend(game: Game, own: Own, f: Flight): void {
  const { auxiliary_power: unit, engine_crank: crank, fire_left: cut } = game.wires
  if (unit?.read?.() !== 0) return
  if ((f.engines[0]?.speed ?? 0) >= RUN) {
    crank?.set?.(1)
    unit.set?.(1)
  } else if (cut?.read?.() !== 1 && f.auxiliary >= 1 && !(f.time - own.cranked < 1)) {
    own.cranked = f.time
    if (crank?.read?.() !== 0) crank?.set?.(0)
  }
}

// heard is the cockpit view's option key, which steps the F/A-18C's head-up display's
// reject switch: a press here shows the world through the jet, or the jet again.
export function heard(game: Game, own: Own): void {
  const key = game.wires.symbology_reject
  if (key?.read?.()) {
    if (own.settled) own.through = !own.through
    key.set?.(0)
  }
  own.settled = true
}

// ---- the whole ----

// NIGHT is how bright the night settings are beside the day's.
const NIGHT = 0.3
export const displayed = (f: Flight, own: Own) => (f.power.main ? ([0, NIGHT, 1][own.switches.display_mode ?? 2] ?? 1) * own.bright.display : 0) // OFF, NIGHT, DAY
export const worn = (f: Flight, own: Own) => (f.power.main && !f.cautions.some((one) => one.name === 'helmet') ? ([0, NIGHT, f.lights.night ? NIGHT : 1, 1][own.switches.helmet_mode ?? 2] ?? 1) * own.bright.helmet : 0) // OFF, NIGHT, AUTO, DAY

export function start(game: Game, points: Points): Station {
  const own = kept(points), { variants } = points.cockpit as Points['cockpit'] & { variants?: Record<string, string[]> }
  const jump = game.type === 'f35b', letter = game.type.slice(-1), lamps = Object.keys(points.cockpit.lamps ?? {})
  let last: Flight | null = null, frame = 0, drawn = -1, state: panorama.State
  const wires = wired(game, own, () => last)
  const whole = (f: Flight) => { // one picture a frame for the faces that read it
    if (drawn !== frame) [drawn, state] = [frame, picture(f)]
    return state
  }
  const { lever: _, ...tied } = wires
  const faces: Face[] = [
    ...(['display_left', 'display_right'] as const).map((glass, half): Face => ({
      glass, ...panorama.SIZE, every: 0.04, bright: (f) => displayed(f, own),
      draw: (on, f) => panorama.draw(on, own.panel, whole(f), half as 0 | 1),
      touch: (x, y, phase, way) => { if (last) touch(game, own, last, half as 0 | 1, x, y, phase, way) },
    })),
    { glass: 'standby', ...standby.SIZE, every: 0.04, bright: (f) => (f.power.battery ? 1 : 0), draw: (on, f) => standby.draw(on, { ...whole(f), pressure: f.pressure }) },
  ]
  return {
    wires: tied, faces,
    visor: { field: { left: -visor.FIELD.x, right: visor.FIELD.x, bottom: -visor.FIELD.y, top: visor.FIELD.y }, bright: (f) => worn(f, own), draw: (on, f) => visor.draw(on, sight(f), f.head) },
    lamps: (f) => lit(f, wires, jump, lamps),
    hidden: Object.entries(variants ?? {}).filter(([, list]) => !list.includes(letter)).map(([name]) => name),
    through: () => own.through && !!last && worn(last, own) > 0,
    step: (f) => {
      last = f
      frame++
      if (f.scan) own.panel.range = Math.round(f.scan.range * MILES)
      heard(game, own)
      tend(game, own, f)
    },
  }
}

const [document] = Object.values(import.meta.glob<Points>('../assets/f35-cockpit-new.json', { import: 'default', eager: true })) as (Points | undefined)[]
const model = built['f35-cockpit-new.glb']
// cockpit is all three jets', once tools/f35 has built it.
export const cockpit: Cockpit | null = document && model ? { model, points: document, languages: ['english'], start: (game) => start(game, document) } : null

// within is the cockpit as it stands in a jet whose model has its design eye at eye: the F-35C's origin lies 1.1 in
// (28 mm) ahead of the A's and B's.
export const within = (eye: number[]): Cockpit | null => cockpit && { ...cockpit, offset: eye[0] - cockpit.points.cockpit.eye![0] }
