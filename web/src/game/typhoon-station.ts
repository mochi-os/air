// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Typhoon's cockpit at work (claude/plans/air-typhoon.md, Decided 4): what the
// game tells every cockpit (station.ts) put into what this one's displays, small
// screens and head-up display read, what its keys ask carried out, its switches tied
// to the game's, and which lamps are lit. All is metric and off true north; the
// displays turn what they show into the jet's own units.
//
// Guessed, since no public source says: how a phase of flight follows from the last,
// what each switch does beyond its legend, how the fuel lies in the tanks and which
// goes first, the hydraulics' quantity and heat, how likely a shot is to hit, and the
// load the jet can reach at a speed.

import { airframe } from './airframes'
import type { Points } from './cockpit'
import * as combiner from './combiner'
import * as formats from './formats'
import * as indicators from './indicators'
import { outside } from './j15t-hud'
import type { Pit } from './j15t-station'
import { shores, type Shores } from './shores'
import { ordered, pen, type Caution, type Cockpit, type Contact, type Entry, type Face, type Flight, type Game, type Part, type Station, type Vector, type Wire } from './station'
import { model as finished } from './typhoon'
import * as visor from './visor'
import type { Context } from './panorama'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852
const clamp = (value: number, least = 0, most = 1) => Math.max(least, Math.min(most, value))
const wrapped = (angle: number) => Math.atan2(Math.sin(angle), Math.cos(angle))
const whole = (value: number) => String(Math.round(value) + 0)
const fixed = (value: number, figures: number) => value.toFixed(figures) // i18n-format-ok: the jet's own display

// NAMES is what the displays call each store the game hangs, and KIND what the
// head-up display calls the missiles.
const NAMES: Record<string, string> = { meteor: 'Meteor', asraam: 'ASRAAM', '120c': 'AIM-120C', paveway4: 'Paveway IV', litening: 'LDP', tank: '1000L', gun: 'GUN' }
const KIND: Record<string, 'medium' | 'short' | 'gun'> = { meteor: 'medium', '120c': 'medium', asraam: 'short', gun: 'gun' }
const CALLED = { medium: 'MRAAM', short: 'SRAAM', gun: 'GUN' }
const named = (code: string) => NAMES[code] ?? code.toUpperCase()

// CAUTIONS is each of the game's by the failure whose page it brings up (formats.ts)
// and the words of its lamp on the warning panel (indicators.ts).
export const CAUTIONS: Record<Caution, readonly [string, string]> = {
  engine_fire_left: ['fire', 'L FIRE'], engine_fire_right: ['fire', 'R FIRE'], fuel_fire: ['fire', 'F FIRE'],
  flameout_left: ['flame', 'L FLAME'], flameout_right: ['flame', 'R FLAME'], engine_left: ['engine', 'L ENG'], engine_right: ['engine', 'R ENG'],
  generator_left: ['electrics', 'L GEN'], generator_right: ['electrics', 'R GEN'], generators: ['electrics', 'AC'], battery: ['electrics', 'BATT'],
  bleed_left: ['cabin', 'L BLEED'], bleed_right: ['cabin', 'R BLEED'], accumulator_auxiliary: ['hydraulics', 'APU ACC'], accumulator_brake: ['brakes', 'BRK ACC'],
  fuel_low: ['fuel', 'FUEL LO'], fuel_bingo: ['fuel', 'BINGO'], fuel_home: ['fuel', 'JOKER'], fuel_leak: ['leak', 'F LEAK'],
  flight_controls: ['controls', 'FCS'], mechanical: ['controls', 'FCS REV'], structure: ['structure', 'OVER G'],
  gear_nose: ['gear', 'N GEAR'], gear_left: ['gear', 'L GEAR'], gear_right: ['gear', 'R GEAR'], wing_unlocked: ['wing', 'WING'],
  canopy: ['canopy', 'CANOPY'], probe: ['refuelling', 'IFR OUT'], brake_parking: ['brakes', 'BRAKES'], antiskid: ['brakes', 'SKID'], seat: ['seat', 'SEAT'],
  autopilot: ['autopilot', 'AP'], computer_one: ['computers', 'CMPTR 1'], computer_two: ['computers', 'CMPTR 2'],
  inertial: ['navigation', 'INS'], position: ['navigation', 'NAV'], satellite: ['navigation', 'GPS'], identification: ['identification', 'IFF'], helmet: ['helmet', 'HELMET'],
  countermeasures: ['defences', 'DASS'], lift: ['engine', 'LIFT'],
}

// ---- what the cockpit keeps itself ----

type Side = 'left' | 'right'
const SIDES: Side[] = ['left', 'right']
type Follow = 'attack' | 'approach'

export interface Own {
  formats: formats.Formats
  panel: indicators.Panel
  switches: Record<string, number> // where each stands that the game does not hold
  letters: Map<string, { letter: string; seen: number }> // what each track is called, and when it was last held, s
  seen: Set<string> // the warnings acknowledged, by their words
  held: Set<string> // those that stood last frame
  messages: string[] // the newest last
  pointer: { display: formats.Display; x: number; y: number } | null // where a hand is on a display
  lanes: [1 | 2, 1 | 2]
  manual: [boolean, boolean] // the hydraulics' valves left to the pilot
  valves: [boolean, boolean] // open
  automatic: boolean // the defences act for themselves
  released: number // when they last did, s
  answering: boolean
  link: boolean
  net: string
  channel: string
  joker: number | null // kg, over the game's own
  follow: Follow | null // what the autopilot's heading is led by
  climbing: boolean // it holds the climb and not the height
  tested: number // when the flight controls' test ends, s
  starting: boolean
  ladder: boolean
  thrown: boolean // the emergency jettison has been worked
  standby: boolean // the standby display lit
  sight: { glass: boolean; helmet: boolean }
  widest: number // rad, the most the radar has swept: its automatic scan
  mode: Flight['mode']
  airborne: boolean // it has flown since its wheels were last down for long
  lamp: number // the landing lights' last place that is not off
  settled: boolean
}

// RUNNING are the switches that stand on in a jet ready to fly.
const RUNNING = ['pump_left', 'pump_right', 'hydraulic_left', 'hydraulic_right', 'fuel_cock', 'probe_heat', 'windscreen_heat', 'ground_warning', 'voice_warning']
export const kept = (points: Pick<Points, 'joints'>): Own => ({
  formats: formats.fresh('standby'), panel: indicators.fresh(),
  switches: Object.fromEntries(
    Object.entries(points.joints).flatMap(([name, joint]) => (joint.positions || joint.smooth ? [[name, RUNNING.includes(name) ? 1 : (joint.rest ?? 0)]] : []))
  ),
  letters: new Map(), seen: new Set(), held: new Set(), messages: [], pointer: null,
  lanes: [1, 1], manual: [false, false], valves: [true, true], automatic: true, released: -Infinity, answering: true, link: true, net: '012', channel: '',
  joker: null, follow: null, climbing: false, tested: -Infinity, starting: false, ladder: false, thrown: false, standby: true,
  sight: { glass: true, helmet: true }, widest: 0, mode: 'navigation', airborne: false, lamp: 2, settled: false,
})
const note = (own: Own, words: string) => {
  own.messages.push(words)
  if (own.messages.length > 60) own.messages.splice(0, own.messages.length - 60)
}

// LETTERS are what a track can be called, but those that read as figures.
const LETTERS = [...'ABCDEFGHJKLMNPQRSTUVWXYZ']
const HOLD = 60 // s a lost track keeps its letter
function lettering(own: Own, f: Flight): void {
  for (const [name, one] of own.letters) if (f.time - one.seen > HOLD || f.time < one.seen) own.letters.delete(name)
  for (const { name } of f.contacts) {
    const one = own.letters.get(name)
    if (one) one.seen = f.time
    else {
      const used = new Set([...own.letters.values()].map(({ letter }) => letter))
      let letter = LETTERS.find((l) => !used.has(l))
      for (let k = 2; !letter; k++) letter = LETTERS.map((l) => `${l}${k}`).find((l) => !used.has(l))
      own.letters.set(name, { letter, seen: f.time })
    }
  }
}

// ---- the game's state as the displays read it ----

// WINGS is each wing's share of what the jet holds and outside the most a tank under
// it does, kg. The wings empty first and the two groups in the body together.
const WINGS = 0.14, OUTSIDE = 800
const PRESSURE = 280 // bar
const CABIN = 3050 // m: the height of its air at which the pilot is told

type Told = { name: string; words: string; level: 'warning' | 'caution' | 'advisory' }

// told is every warning that stands: the game's, and what else this jet knows of itself.
export function told(f: Flight): Told[] {
  const list: Told[] = f.cautions.map(({ name, level }) => ({ name: CAUTIONS[name][0], words: CAUTIONS[name][1], level }))
  const add = (name: string, words: string, level: Told['level'], on: boolean) => { if (on && !list.some((one) => one.words === words)) list.push({ name, words, level }) }
  SIDES.forEach((_, k) => add('hydraulics', k ? 'R HYD' : 'L HYD', 'caution', (f.hydraulics[k] ?? 1) < 0.5))
  add('cabin', 'CABIN', 'warning', f.cabin > CABIN && f.altitude > CABIN)
  add('gear', 'GEAR', 'warning', f.alarm === 'gear')
  add('hook', 'HOOK', 'advisory', f.drive('hook') > 0.02)
  add('airbrake', 'A/BRAKE', 'advisory', f.drive('speedbrake') > 0.02)
  return list
}

function fuel(f: Flight, own: Own): formats.State['fuel'] {
  const most = f.fuel.capacity, wing = most * WINGS, body = most - 2 * wing
  const held = clamp((f.fuel.inside - body) / 2, 0, wing), rest = Math.max(0, f.fuel.inside - 2 * held)
  const hung = [6, 5].map((station) => f.loads.some((one) => one.station === station && one.name === 'tank')), many = Number(hung[0]) + Number(hung[1])
  const share = (on: boolean) => (on ? f.fuel.outside / many : 0)
  return {
    forward: rest / 2, rear: rest / 2, wings: [held, held], outside: [share(hung[0]), share(hung[1])],
    capacity: { forward: body / 2, rear: body / 2, wing, outside: OUTSIDE }, joker: own.joker ?? f.fuel.joker, bingo: f.fuel.bingo,
  }
}

// near is how close a threat stands on the defences' picture: by its distance where a
// sensor has it, else by what it is doing.
function near(one: Flight['threats'][number]): number {
  if (one.place) return clamp(1 - Math.hypot(one.place.north, one.place.east) / 110000, 0.05, 1)
  return { search: 0.3, lock: 0.6, launch: 0.9 }[one.level]
}

// tracks is what the sensors hold, the chosen one first and then the nearest that are
// no friends, numbered. One the infrared sensor alone sees has no distance.
function tracks(f: Flight, own: Own): (Contact & { letter: string; order: number })[] {
  const held = f.contacts.filter((one) => own.link || one.source !== 'link')
  const next = held.filter((one) => !one.chosen && one.kind !== 'friend').sort((a, b) => a.range - b.range).slice(0, 5).map((one) => one.name)
  return held.map((one) => ({ ...one, letter: own.letters.get(one.name)?.letter ?? '?', order: one.chosen ? 1 : next.includes(one.name) ? next.indexOf(one.name) + 2 : 0 }))
}

// FIELD is how far the infrared sensor sees each way, rad, from the world server's own catalogue.
const FIELD = airframe('typhoon').infrared?.[0] ?? { left: 75 * D, right: 75 * D, up: 50 * D, down: 15 * D }

const RADAR = ['search', 'track', 'single', 'close', 'ground'].reduce<Record<string, string>>((all, mode, k) => ({ ...all, [mode]: ['VS', 'TWS', 'STT', 'ACM', 'GND'][k] }), {})

export function picture(f: Flight, own: Own, wires: Readonly<Record<string, Wire>> = {}, land: formats.State['land'] = []): indicators.State {
  const at = (name: string) => wires[name]?.read?.(), scan = f.scan, warnings = told(f), testing = f.time < own.tested
  const cowl = f.drive('intake'), tanks = fuel(f, own), sum = f.fuel.inside + f.fuel.outside, chosen = f.weapon ? named(f.weapon.name) : ''
  const hydraulics = (k: 0 | 1): formats.Hydraulics => {
    const share = f.hydraulics[k] ?? 0, open = !own.manual[k] || own.valves[k]
    return { quantity: 17, heat: 20 + 40 * share, control: share * PRESSURE, utility: open ? share * PRESSURE : 0, manual: own.manual[k], open }
  }
  const state: indicators.State = {
    clock: f.clock, heading: f.heading, variation: f.variation, track: f.track, pitch: f.pitch, roll: f.roll,
    airspeed: f.airspeed, groundspeed: f.groundspeed, mach: f.mach, altitude: f.altitude, climb: f.climb, cabin: f.cabin,
    engines: ([0, 1] as const).map((k) => {
      const one = f.engines[k]
      return { fan: one?.fan ?? 0, core: one?.speed ?? 0, area: one?.nozzle ?? 0, heat: one?.heat ?? 0, flow: one?.flow ?? 0, reheat: one?.reheat ? clamp((one.thrust - 1) / 0.58) : 0, lane: own.lanes[k], cowl }
    }) as [formats.Engine, formats.Engine],
    hydraulics: [hydraulics(0), hydraulics(1)], fuel: tanks,
    rounds: f.loads.flatMap((one) => (one.name ? { station: one.station, name: named(one.name), count: one.count } : one.fixture === 'litening' ? { station: one.station, name: named(one.fixture), count: 1 } : [])), gun: f.gun, weapon: chosen, armed: f.armed,
    defences: { chaff: f.countermeasures.chaff, flares: f.countermeasures.flares, decoys: 0, programme: own.automatic ? 'automatic' : 'manual', jamming: f.countermeasures.jamming, towed: false },
    threats: f.threats.map((one) => ({ bearing: one.bearing, words: one.letters, state: ({ search: 'search', lock: 'track', launch: 'missile' } as const)[one.level], near: near(one) })),
    radar: {
      on: !!scan?.on, velocity: scan?.mode === 'search', automatic: !!scan && scan.half > own.widest - 0.02, azimuth: scan?.middle ?? 0, width: scan?.half ?? 0, elevation: scan?.elevation ?? 0,
      height: ((scan?.bars ?? 1) * 0.65 + 1.5) * D,
    },
    infrared: { on: f.power.main && (at('sensor_infrared') ?? 0) === 0, ...FIELD },
    cursor: own.pointer,
    contacts: tracks(f, own).map((one) => ({
      name: one.name, letter: one.letter, north: one.north, east: one.east, altitude: one.altitude, heading: one.heading, speed: one.speed, kind: one.kind, chosen: one.order,
      radar: one.source === 'radar', infrared: one.infrared ?? one.source === 'infrared', link: one.source === 'link', ranged: one.ranged ?? one.source !== 'infrared', age: 0,
    })),
    route: f.route.map((one) => ({ name: one.name || String(one.number), north: one.north, east: one.east, altitude: one.altitude ?? 0, next: one.number === f.steer?.number })),
    course: f.selected.course ?? f.steer?.bearing ?? f.track, land,
    radios: [{ name: 'V/UHF 1', words: f.radios[0] ?? '' }, { name: 'V/UHF 2', words: f.radios[1] ?? '' }], gear: f.gear,
    parts: {
      canopy: f.drive('canopy'), ladder: own.ladder, brake: at('brake_handle_twist') === 1, airbrake: f.drive('speedbrake'), probe: f.drive('probe'), hook: f.drive('hook'),
      ready: f.power.main && !testing && !warnings.some((one) => one.name === 'controls'), seat: (at('seat_safety') ?? 1) === 1, align: 0,
    },
    warnings,
    slip: f.slip, pressure: f.pressure, low: f.floor,
    entered: {
      ...(f.autopilot.speed !== null && { speed: whole(f.autopilot.speed * KNOTS) }), ...(f.autopilot.altitude !== null && { height: whole(f.autopilot.altitude * FEET) }),
      radio_one: f.radios[0] ?? '', radio_two: f.radios[1] ?? '', ...(f.steer && { waypoint: String(f.steer.number) }), joker: whole(tanks.joker), bingo: whole(tanks.bingo), low: whole(f.floor * FEET),
      code: f.code, ...(own.channel && { channel: own.channel }), net: own.net,
    },
    modes: {
      autopilot: f.autopilot.on, autothrottle: f.autopilot.throttle, heading: f.autopilot.heading !== null && !own.follow, track: f.autopilot.on && !!f.director, altitude: f.autopilot.altitude !== null,
      climb: f.autopilot.on && own.climbing, attack: f.autopilot.on && own.follow === 'attack', approach: f.autopilot.on && own.follow === 'approach',
    },
    silent: !scan?.on, messages: own.messages,
    flight: [
      `RADAR ${scan?.on ? RADAR[scan.mode] : 'SILENT'}`, `WEAPON ${chosen || 'NONE'}`, `FUEL ${whole(sum)} KG`, f.fuel.flow > 0 ? `TIME ${whole(Math.max(0, sum - tanks.bingo) / f.fuel.flow / 60)} MIN` : 'TIME -',
      f.steer ? `${f.steer.name} ${fixed(f.steer.range * MILES, 1)} NM` : 'NO WAYPOINT', `G ${fixed(f.load, 1)} MOST ${fixed(f.most, 1)}`, `MASS ${whole(f.weight)} KG`, `WIND ${whole(((wrapped(f.wind.from - f.variation) / D) + 360) % 360)} ${whole(f.wind.speed * KNOTS)} KT`,
    ],
    codes: { interrogator: { mode: '4', code: 'A1', number: '0001' }, transponder: { mode: '3', code: '3A', number: f.code } },
    answering: own.answering && f.power.battery, link: { on: own.link && f.power.main, nets: [own.net, '020', '031'], modes: ['A', 'C'] }, channel: own.channel && `${own.channel}X`,
  }
  if (!state.cursor && f.cursor) state.cursor = formats.pointed(own.formats, state, f.cursor)
  return state
}

// ---- the head-up display ----

// toward is the direction at a bearing and an elevation.
const toward = (bearing: number, up: number): Vector => ({ x: Math.sin(bearing) * Math.cos(up), y: Math.sin(up), z: -Math.cos(bearing) * Math.cos(up) })
const dot = (a: Vector, b: Vector) => a.x * b.x + a.y * b.y + a.z * b.z

// drift is which way a contact moves over the glass, or null where it hardly does.
function drift(f: Flight, one: Contact): number | null {
  const path = f.path ?? f.body.forward, its = toward(one.heading, 0)
  const rate = { x: its.x * one.speed - path.x * f.true, y: -path.y * f.true, z: its.z * one.speed - path.z * f.true }
  const right = dot(rate, f.body.right), up = dot(rate, f.body.up)
  return Math.hypot(right, up) < 5 ? null : Math.atan2(up, right)
}
// aspect is how far off its tail the jet stands, + where its right side shows.
function aspect(one: Contact): number {
  const from = wrapped(Math.atan2(one.east, one.north) + Math.PI - one.heading)
  return Math.sign(from || 1) * (Math.PI - Math.abs(from))
}
// LIMIT is the most it pulls, and STALL where one g is all it can, m/s calibrated.
const LIMIT = 9, STALL = 58
// chance is how likely a shot now is to hit, guessed from where the target stands in
// the missile's reach.
function chance(f: Flight): number | null {
  const range = f.target?.range, zone = f.zone
  if (!zone || range === undefined) return null
  if (range < zone.least || range > zone.most) return 0
  return range <= zone.sure ? 0.9 : 0.9 - 0.7 * ((range - zone.sure) / Math.max(1, zone.most - zone.sure))
}
const ALARMS: Record<Flight['alarm'], string> = { '': '', terrain: 'PULL UP', missile: 'MISSILE', gear: 'GEAR', stall: 'LOW SPEED' }

export function sight(f: Flight, own: Own): combiner.State {
  const w = f.weapon, kind = w && KIND[w.name], fighting = f.mode === 'missile' || f.mode === 'gun'
  const count = (sort: 'medium' | 'short') => f.loads.reduce((sum, one) => sum + (KIND[one.name] === sort ? one.count : 0), 0)
  const grave = told(f).find((one) => one.level === 'warning' && !own.seen.has(one.words)), landing = f.gear > 0.02 || own.formats.phase === 'landing'
  const course = f.selected.course ?? f.beacon?.bearing ?? f.track, wanted = f.autopilot.speed
  return {
    nose: f.body.forward, path: f.path ?? f.body.forward, heading: f.heading - f.variation, airspeed: f.airspeed, mach: f.mach, load: f.load,
    available: clamp((f.airspeed / STALL) ** 2, 0, LIMIT), altitude: f.altitude, radar: f.radar, slip: f.slip, landing,
    approach: landing && f.landing ? toward(course - clamp(3 * f.landing.across, -20 * D, 20 * D), -3 * D - clamp(3 * f.landing.up, -5 * D, 5 * D)) : null,
    throttle: wanted === null ? null : { now: clamp((f.throttles[0] ?? 0) / 2), wanted: clamp((f.throttles[0] ?? 0) / 2 + (wanted - f.airspeed) / 60) },
    steer: f.steer && { name: f.steer.name || String(f.steer.number), bearing: f.steer.bearing - f.variation, range: f.steer.range },
    rounds: fighting ? { medium: count('medium'), short: count('short'), gun: f.gun } : null,
    weapon: w && kind && fighting ? {
      name: CALLED[kind], kind, count: w.count, armed: f.armed, ready: w.ready, toward: w.toward, shots: kind === 'gun' ? f.shots : [], aim: kind === 'gun' ? w.toward : (f.target?.toward ?? null),
      least: f.zone?.least ?? 0, sure: f.zone?.sure ?? 0, most: f.zone?.most ?? 0, chance: kind === 'gun' ? null : chance(f),
    } : null,
    contacts: tracks(f, own).map((one) => ({
      letter: one.letter, toward: one.toward, kind: one.kind, chosen: one.order, ranged: one.ranged ?? one.source !== 'infrared', range: one.range, closure: one.closure, aspect: aspect(one), drift: drift(f, one),
    })),
    warning: ALARMS[f.alarm] || (grave?.words ?? ''),
  }
}

// AWAY is how far the head turns off the jet's own line before the helmet shows
// anything: nearer, the pilot looks through the glass. It goes dark again over the
// instruments, under the sill the cockpit's build measures.
const AWAY = Math.cos(22 * D)
const glancing = (f: Flight, points: Pit) => dot(f.head.forward, f.body.forward) < AWAY && outside(f, points.cockpit.sill ?? [])
export function glance(f: Flight, own: Own): visor.State {
  const w = f.weapon, view = sight(f, own), kind = w && KIND[w.name]
  return {
    nose: view.nose, path: view.path, heading: view.heading, airspeed: f.airspeed, groundspeed: f.groundspeed, mach: f.mach, load: f.load, peak: f.most, alpha: f.alpha, altitude: f.altitude, radar: f.radar, climb: f.climb,
    acceleration: f.acceleration, thrust: f.engines[0]?.thrust ?? 0, landing: f.gear > 0.99,
    weapon: w && kind && view.weapon ? { name: CALLED[kind], count: w.count, armed: f.armed, ready: w.ready, toward: w.toward } : null,
    contacts: f.contacts.filter((one) => own.link || one.source !== 'link'), steer: view.steer && { ...view.steer, time: f.steer?.time ?? 0 }, warning: view.warning,
  }
}

// ---- lamps ----

export function lit(f: Flight, own: Own, wires: Readonly<Record<string, Wire>>, all: Iterable<string>): Set<string> {
  if (!f.power.battery && !f.power.main) return new Set()
  if (f.lights.test) return new Set(all)
  const { red, green } = indicators.attention({ warnings: told(f) }, own.seen), flash = red && f.time % 0.5 < 0.3
  const down = (leg: Caution) => f.gear > 0.98 && !f.cautions.some((one) => one.name === leg), phase = own.formats.phase
  const on: Record<string, boolean> = {
    attention_left: flash, attention_right: flash, attention_left_clear: green, attention_right_clear: green,
    gear_nose: down('gear_nose'), gear_left: down('gear_left'), gear_right: down('gear_right'),
    master_arm: f.armed, selective_jettison: f.armed && f.loads.some((one) => one.name === 'tank'), emergency_jettison: own.thrown,
    mode_standby: phase === 'standby', mode_takeoff: phase === 'takeoff', mode_navigation: phase === 'navigation', mode_air: phase === 'air', mode_landing: phase === 'landing',
    display_change_left: f.power.main, display_change_across: f.power.main, display_change_right: f.power.main,
    ladder: own.ladder, parachute: wires.parachute_handle?.read?.() === 1, recover: f.autopilot.on && f.autopilot.altitude !== null && f.autopilot.heading !== null && !own.follow,
    sensor_1: (wires.sensor_infrared?.read?.() ?? 2) === 0, sensor_3: own.sight.glass, sensor_4: own.sight.helmet, standby_key: own.standby,
  }
  return new Set([...all].filter((name) => on[name]))
}

// ---- what the keys ask ----

// phase has the displays and the weapons take up a phase of flight.
export function phase(game: Game, own: Own, f: Flight, next: formats.Phase): void {
  formats.enter(own.formats, next)
  if (next === 'air') {
    const code = ['meteor', '120c', 'asraam'].find((name) => f.loads.some((one) => one.name === name && one.count > 0)) ?? 'gun'
    if (f.mode === 'navigation' || f.mode === 'ground') game.select(code)
  } else if (f.mode !== 'navigation') game.act(f.mode === 'ground' ? 'mode.ground' : 'mode.air') // the mode in use, pressed again, falls back to it
  own.mode = next === 'air' ? 'missile' : 'navigation'
}

// steer has the autopilot fly a way: its own words for what the panel's keys name.
function steer(game: Game, own: Own, f: Flight, mode: string): void {
  const engaged = f.autopilot.on
  const lead = (follow: Follow | null) => { own.follow = follow; own.climbing = false }
  switch (mode) {
    case 'autopilot':
      game.hold(engaged ? '' : 'attitude')
      lead(null)
      break
    case 'autothrottle': game.act('atc'); break
    case 'heading':
      lead(null)
      if (engaged && f.autopilot.heading !== null) { game.hold('attitude'); break }
      game.enter('heading', f.heading)
      game.hold('select')
      break
    case 'track':
      if (!f.steer) return note(own, 'NO WAYPOINT')
      lead(null)
      game.hold(f.director ? 'attitude' : 'coupled')
      break
    case 'altitude':
      own.climbing = false
      game.hold(f.autopilot.altitude === null ? 'barometric' : 'attitude')
      break
    case 'climb':
      own.climbing = !own.climbing
      game.hold('attitude')
      break
    case 'attack':
      if (own.follow === 'attack') { lead(null); game.hold('attitude') }
      else if (!f.target) note(own, 'NO TARGET')
      else { lead('attack'); game.hold('select') }
      break
    case 'approach':
      if (own.follow === 'approach') { lead(null); game.hold('attitude') }
      else if (!f.landing) note(own, 'NO LANDING BEAM')
      else { lead('approach'); game.hold('select') }
  }
}

// SET is what a number entered on the glareshield sets of the game's, and how its
// units stand to the game's.
const SET: Partial<Record<indicators.Field, [Entry, number]>> = {
  speed: ['speed', 1 / KNOTS], height: ['altitude', 1 / FEET], radio_one: ['radio_one', 1], radio_two: ['radio_two', 1], bingo: ['bingo', 1], low: ['floor', 1 / FEET], code: ['code', 1], channel: ['beacon', 1],
}
function entered(game: Game, own: Own, f: Flight, field: indicators.Field, words: string): void {
  const value = Number(words), set = SET[field]
  let taken = true
  if (field === 'waypoint') {
    taken = f.route.some((one) => one.number === value)
    if (taken) game.steer(value)
  } else if (field === 'joker') own.joker = value
  else if (field === 'net') own.net = words.padStart(3, '0')
  else if (set) taken = game.enter(set[0], value * set[1])
  if (taken && field === 'channel') own.channel = words
  if (!taken) note(own, `${indicators.FIELDS[field].words} NOT SET`)
}

// perform does what a display's key or one of the glareshield's asks of the jet.
export function perform(game: Game, own: Own, f: Flight, wanted: string): void {
  if (!wanted) return
  const at = wanted.indexOf(':'), what = at < 0 ? wanted : wanted.slice(0, at), which = at < 0 ? '' : wanted.slice(at + 1), side = which === 'right' ? 1 : 0, { wires } = game
  switch (what) {
    case 'velocity': game.act('radar.mode'); break
    case 'scan': game.act('radar.width'); break
    case 'undo': game.act('radar.undesignate'); break
    case 'visual': game.act('acquire'); break
    case 'infrared': wires.sensor_infrared?.set?.(wires.sensor_infrared.read?.() === 0 ? 2 : 0); break
    case 'lane': own.lanes[side] = own.lanes[side] === 1 ? 2 : 1; break
    case 'manual': own.manual[side] = !own.manual[side]; own.valves[side] = true; break
    case 'valve': own.valves[side] = !own.valves[side]; break
    case 'weapon': {
      const code = Object.keys(NAMES).find((one) => NAMES[one] === which)
      if (code) game.select(code)
      break
    }
    case 'programme': own.automatic = !own.automatic; break
    case 'jam': wires.jammer_mode?.set?.(f.countermeasures.jamming ? 0 : 4); break
    case 'decoy': note(own, 'NO DECOY LOADED'); break
    case 'waypoint': {
      if (/\d/.test(which)) { entered(game, own, f, 'waypoint', which); break } // typed; the arrows step along the route
      const now = f.route.findIndex((one) => one.number === f.steer?.number), step = which === 'next' ? 1 : -1
      const next = f.route[(now + step + f.route.length) % Math.max(1, f.route.length)]
      if (next) game.steer(next.number)
      break
    }
    case 'silent': wires.sensor_radar?.set?.(f.scan?.on ? 1 : 2); break
    case 'transponder': own.answering = !own.answering; break
    case 'link': own.link = !own.link; break
    case 'interrogate': {
      const one = f.target, letter = one && own.letters.get(one.name)?.letter
      note(own, one ? `${letter} ${{ friend: 'FRIEND', hostile: 'NO REPLY, HOSTILE', unknown: 'NO REPLY' }[one.kind]}` : 'NO TARGET')
      break
    }
    case 'identify': wires.upfront_identify?.press?.(); note(own, 'IDENT SENT'); break
    case 'swap': {
      const [one, two] = f.radios.map(Number)
      if (one > 0 && two > 0) { game.enter('radio_one', two); game.enter('radio_two', one) }
      break
    }
    case 'pressure': game.enter('pressure', Number(which)); break
    default:
      if (what === 'speed' && which === 'hold') steer(game, own, f, 'autothrottle')
      else if (what in indicators.FIELDS && which) entered(game, own, f, what as indicators.Field, which)
      else steer(game, own, f, what)
  }
}

// ---- a frame gone by ----

const DISPENSE = 1.5 // s between two of the defences' own releases

export function pass(game: Game, own: Own, f: Flight): void {
  lettering(own, f)
  if (f.scan) own.widest = Math.max(own.widest, f.scan.half)

  // what comes up is told, and one that has gone is news again when it comes back
  const now = new Set(told(f).filter((one) => one.level !== 'advisory').map((one) => one.words))
  for (const words of now) if (!own.held.has(words)) note(own, words)
  for (const words of own.seen) if (!now.has(words)) own.seen.delete(words)
  own.held = now

  // the phase follows the jet, and the weapons the game has in use, whatever chose them
  const parked = f.grounded && f.gear > 0.98, turning = f.engines.some((one) => one.speed > 0.5), { phase: at } = own.formats
  const enter = (next: formats.Phase) => { if (next !== own.formats.phase) formats.enter(own.formats, next) }
  if (!own.settled) {
    own.settled = true
    own.mode = f.mode
    own.airborne = !f.grounded
    enter(parked ? (turning ? 'takeoff' : 'standby') : f.gear > 0.5 ? 'landing' : f.mode === 'navigation' ? 'navigation' : 'air')
  } else if (f.mode !== own.mode) {
    const armed = f.mode !== 'navigation', before = own.mode !== 'navigation'
    own.mode = f.mode
    if (armed !== before && !f.grounded) enter(armed ? 'air' : 'navigation')
  } else if (at === 'standby' && turning) enter('takeoff')
  else if (at === 'takeoff' && !f.grounded && f.gear < 0.02) enter(f.mode === 'navigation' ? 'navigation' : 'air')
  else if ((at === 'navigation' || at === 'air') && own.airborne && !f.grounded && f.gear > 0.02) enter('landing')
  else if (at === 'landing' && !f.grounded && f.gear < 0.02) enter(f.mode === 'navigation' ? 'navigation' : 'air')
  else if (at === 'landing' && f.grounded && f.groundspeed < 5) enter('takeoff')
  own.airborne = !f.grounded

  // the autopilot led to the target or down the beam, by the heading it holds
  if (own.follow && (!f.autopilot.on || (own.follow === 'attack' ? !f.target : !f.landing))) {
    if (f.autopilot.on) note(own, own.follow === 'attack' ? 'TARGET LOST' : 'BEAM LOST')
    own.follow = null
  }
  if (own.follow === 'attack' && f.target) game.enter('heading', Math.atan2(f.target.east, f.target.north))
  if (own.follow === 'approach' && f.landing) game.enter('heading', (f.selected.course ?? f.beacon?.bearing ?? f.track) - clamp(6 * f.landing.across, -30 * D, 30 * D))
  if (!f.autopilot.on) own.climbing = false

  // the defences throw out chaff and flares for themselves while a missile comes
  if (own.automatic && f.alarm === 'missile' && !f.grounded && f.power.main && f.countermeasures.chaff + f.countermeasures.flares > 0 && (f.time - own.released > DISPENSE || f.time < own.released)) {
    own.released = f.time
    game.act('dispense')
  }

  // the starter turns the right engine and then the left, once the auxiliary power unit is up
  if (own.starting) {
    const crank = game.wires.engine_crank, idle = (k: number) => (f.engines[k]?.speed ?? 1) > 0.55
    if (idle(0) && idle(1)) { own.starting = false; crank?.set?.(1) }
    else if (f.auxiliary > 0.95) crank?.set?.(idle(1) ? 0 : 2)
  }
  if (!f.grounded || f.groundspeed > 1) own.ladder = false
}

// ---- controls ----

// SWITCHES are the jet's own that are one of the game's under another name, each
// position with the one of the game's it stands for.
const SWITCHES: Record<string, [string, readonly number[]]> = {
  battery: ['battery', [1, 0]], generator_left: ['generator_left', [1, 0]], generator_right: ['generator_right', [1, 0]], auxiliary_power: ['auxiliary_power', [1, 0]],
  fuel_dump: ['fuel_dump', [1, 0]], refuel_probe: ['fuel_probe', [1, 0]], fuel_transfer: ['fuel_external_wing', [2, 1, 0]], strobe_light: ['lights_strobe', [1, 0]],
  gear_handle: ['gear_handle', [0, 1]], seat_safety: ['seat_safety', [0, 1]],
}
// SHARED are the knobs that are one of the game's.
const SHARED: Record<string, string> = {
  panel_light: 'lights_instrument', key_light: 'lights_console', flood_light: 'lights_flood', formation_light: 'lights_formation',
  volume_a: 'upfront_volume_1', volume_b: 'upfront_volume_2', volume_missile: 'volume_weapon', volume_voice: 'volume_warning', volume_tone: 'volume_navigation',
}
// MOVED are what the hands on the stick and the throttles work, shown as the game has them.
const MOVED: Record<string, [string, number]> = {
  stick_trigger: ['stick_trigger', 2], stick_release: ['stick_release', 1], stick_disconnect: ['stick_paddle', 1], stick_uncage: ['throttle_cage', 1],
  stick_trim_vertical: ['stick_trim_longitudinal', -1], stick_trim_lateral: ['stick_trim_lateral', 1], stick_sensor_vertical: ['stick_sensor_longitudinal', -1], stick_sensor_lateral: ['stick_sensor_lateral', 1],
  throttle_cursor_lateral: ['throttle_designator_lateral', 1], throttle_cursor_vertical: ['throttle_designator_longitudinal', 1], throttle_airbrake: ['throttle_speedbrake', 1],
  throttle_left_lift: ['throttle_left_lift', 1], throttle_right_lift: ['throttle_right_lift', 1], seat_ejection: ['seat_ejection', 1],
}
// IDLE are the controls that move and do nothing: their legend or their place says
// nothing, or the game has nothing for them to work.
export const IDLE = [
  'autopilot_spare', ...formats.DISPLAYS.map((display) => `display_${display}_gain`), ...['1_1', '1_2', '1_3', '1_4', '2_1', '3_1', '4_1', '5_3'].map((key) => `keypad_${key}`), 'stick_event', 'stick_mark', 'stick_view_lateral', 'stick_view_vertical',
  'throttle_communication', 'throttle_mode_lateral', 'throttle_mode_vertical', 'throttle_target_lateral', 'throttle_target_vertical',
]
const TESTED = 12 // s the flight controls' own test runs
const CHANNELS = 21 // the last of a radio's places

export function wired(game: Game, own: Own, points: Pick<Points, 'joints'>, seen: () => Flight | null, state: () => indicators.State | null): Record<string, Wire> {
  const w: Record<string, Wire> = {}, theirs = game.wires, s = own.switches
  for (const name of Object.keys(s)) w[name] = { read: () => s[name], set: (value) => void (s[name] = value) }
  const other = (name: string) => theirs[name]?.read?.() ?? 0
  const push = (name: string, press: (f: Flight) => void) => void (w[name] = { press: () => { const f = seen(); if (f) press(f) } })
  const shows = (name: string, read: (f: Flight) => number) => void (w[name] = { read: () => { const f = seen(); return f ? read(f) : 0 } })
  const steps = (name: string, act: (f: Flight, way: number) => void) => void (w[name] = { act: (way) => { const f = seen(); if (f) act(f, way) } })

  for (const [name, [one, order]] of Object.entries(SWITCHES)) if (theirs[one]) w[name] = ordered(theirs[one], order)
  for (const [name, one] of Object.entries(SHARED)) if (theirs[one]) w[name] = theirs[one]
  for (const [name, [one, times]] of Object.entries(MOVED)) w[name] = { read: () => times * other(one) }

  // the hands, the feet and what they carry
  shows('stick_pitch', (f) => f.stick.aft)
  shows('stick_roll', (f) => f.stick.right)
  SIDES.forEach((side, k) => {
    shows(`throttle_${side}`, (f) => { const at = f.throttles[k] ?? 0; return at < 0 ? -0.1 : at <= 1 ? 0.75 * at : 0.75 + 0.25 * Math.min(at - 1, 1) }) // the build's: cut off, idle, full dry, full reheat
    shows(`pedal_${side}`, (f) => f.stick.yaw)
    // the cover over an engine's fuel cock, which shuts it and lets its bottle go
    w[`engine_shut_${side}`] = {
      read: () => other(`fire_${side}`),
      set: (value) => {
        if (value === other(`fire_${side}`)) return
        theirs[`fire_${side}`]?.press?.()
        if (value) theirs.extinguisher?.press?.()
      },
    }
  })
  for (const name of ['canopy', 'canopy_jack', 'canopy_jack_rod']) shows(name, (f) => f.drive('canopy'))
  w.seat_bucket = { read: () => other('seat_bucket') }
  w.seat_height = { read: () => 1 + Math.sign(other('seat_height')), act: (way) => theirs.seat_height?.act?.(way) } // down, still, up: thrown while its motor runs
  w.stick_weapon = { read: () => (theirs.stick_weapon?.read?.() === 0 ? 2 : 1), set: (value) => { if (value !== 1) game.act('select') } }

  // the left console and quarter
  w.canopy_jettison = { read: () => other('canopy_jettison'), set: (value) => { if (value) theirs.canopy_jettison?.pull?.() }, pull: () => theirs.canopy_jettison?.pull?.() }
  w.parking_brake = { read: () => (other('brake_handle_twist') === 1 ? 1 : 0), set: (value) => theirs.brake_handle_twist?.set?.(value ? 1 : 2) }
  const lamps: Wire = { // taxi, off, landing
    read: () => (theirs.lights_landing?.read?.() === 0 ? own.lamp : 1),
    set: (value) => {
      if (value !== 1) own.lamp = value
      theirs.lights_landing?.set?.(value === 1 ? 1 : 0)
    },
  }
  w.landing_light = w.light_landing = lamps
  w.engine_start_left = { // start, and automatic above it, to which it springs back as the start is done
    read: () => (own.starting ? 0 : 1),
    set: (value) => {
      own.starting = value === 0
      if (own.starting && seen()!.auxiliary < 0.95) theirs.auxiliary_power?.set?.(0)
      if (!own.starting) theirs.engine_crank?.set?.(1)
    },
  }
  const pull = () => theirs.gear_handle?.pull?.()
  w.emergency_gear = { read: () => s.emergency_gear, set: (value) => { s.emergency_gear = value; if (value === 0) pull() } } // down, normal, override
  w.emergency_gear_handle = { read: () => s.emergency_gear_handle, set: (value) => { s.emergency_gear_handle = value; if (value) pull() }, pull: () => { s.emergency_gear_handle = 1; pull() } }
  push('emergency_jettison', () => { own.thrown = true; theirs.jettison_emergency?.press?.() })
  push('selective_jettison', (f) => { if (!f.armed) note(own, 'JETT: ARM FIRST'); else if (s.selective_jettison_mode) theirs.jettison_emergency?.press?.(); else game.act('jettison.tanks') }) // in part the tanks, by programme all
  push('arrest_hook', () => game.act('hook'))
  w.flight_control_test = { read: () => ((seen()?.time ?? 0) < own.tested ? 1 : 0), set: (value) => { const f = seen(); if (f) own.tested = value && f.grounded ? f.time + TESTED : -Infinity } }
  w.flight_control_reset = { set: (value) => { if (value) theirs.flight_reset?.press?.() } }

  // the lights outside
  w.navigation_light = { read: () => { const at = other('lights_position'); return at < 0.05 ? 0 : at < 0.7 ? 1 : 2 }, set: (value) => theirs.lights_position?.set?.([0, 0.4, 1][value] ?? 0) }
  w.exterior_light = { // off, covert, normal
    read: () => (other('throttle_lights') ? s.exterior_light || 2 : 0),
    set: (value) => {
      s.exterior_light = value
      theirs.throttle_lights?.set?.(value ? 1 : 0)
      if (value === 1) { theirs.lights_position?.set?.(0); theirs.lights_strobe?.set?.(1) }
    },
  }
  w.intake_heat = { read: () => (other('ice_engine') === 0 ? 2 : Math.min(1, s.intake_heat)), set: (value) => { s.intake_heat = value; theirs.ice_engine?.set?.(value === 2 ? 0 : 1) } } // off, automatic, on

  // the knobs the game steps
  w.pressure_set = { read: () => clamp(((seen()?.pressure ?? 1013) - 951) / 99), act: (way) => theirs.standby_altimeter_set?.act?.(way) }
  w.low_height_set = { read: () => other('radar_altimeter_set'), act: (way) => theirs.radar_altimeter_set?.act?.(way) }
  for (const [name, one] of [['radio_one_set', 'upfront_channel_1'], ['radio_two_set', 'upfront_channel_2']])
    w[name] = { read: () => clamp(other(one) / CHANNELS), act: (way) => theirs[one]?.set?.(clamp(other(one) + Math.sign(way), 0, CHANNELS)) }

  // the glareshield, the keys round the head-up display and the standby display's
  for (const name of Object.keys(points.joints))
    if (name in indicators.SYSTEMS || /^(entry|head|head_left|head_right)_\d+$|^keypad_(\d|clear|enter|command|swap)$|^standby_(left|right)$|^(autopilot|heading|track|altitude|climb|attack|approach)$/.test(name))
      push(name, (f) => { const now = state(); if (now && f.power.battery) perform(game, own, f, indicators.press(own.panel, now, name)) })
  push('warning_reset', (f) => {
    for (const one of told(f)) own.seen.add(one.words)
    if (f.caution) theirs.master_caution?.press?.()
  })
  push('crew_test', () => theirs.lights_test?.set?.(0))
  push('standby_key', () => { own.standby = !own.standby })
  push('master_arm', (f) => theirs.master_arm?.set?.(f.armed ? 1 : 0))
  push('ladder', (f) => { if (f.grounded && f.groundspeed < 1) own.ladder = !own.ladder; else note(own, 'LADDER: STOP FIRST') })
  push('parachute', (f) => {
    const handle = theirs.parachute_handle, at = handle?.read?.()
    if (at === 2) note(own, 'PARACHUTE USED')
    else handle?.press?.()
    if (at === 0 && !f.grounded) note(own, 'PARACHUTE ARMED') // it streams as the wheels take the weight
  })
  // the way out of a height or an attitude the pilot has lost: wings level on the heading, the height held
  push('recover', (f) => {
    own.follow = null
    own.climbing = false
    game.enter('heading', f.heading)
    game.hold('select')
    game.hold('barometric')
  })
  push('sensor_1', (f) => perform(game, own, f, 'infrared'))
  push('sensor_2', () => note(own, 'NIGHT VISION NOT FITTED'))
  push('sensor_3', () => { own.sight.glass = !own.sight.glass })
  push('sensor_4', () => { own.sight.helmet = !own.sight.helmet })
  for (const [name, next] of [['standby', 'standby'], ['takeoff', 'takeoff'], ['navigation', 'navigation'], ['air', 'air'], ['landing', 'landing']] as const) push(`mode_${name}`, (f) => phase(game, own, f, next))

  // the three displays: the keys round each, the rocker beside it and the change keys
  for (const display of formats.DISPLAYS) {
    for (const place of PLACES) push(`display_${display}_${place}`, (f) => { const now = state(); if (now && alight(f, own, display) > 0) perform(game, own, f, formats.press(own.formats, now, display, place)) })
    steps(`display_${display}_scale`, (_, way) => formats.scale(own.formats, display, way > 0))
  }
  push('display_change_left', () => formats.swap(own.formats, 'left', 'middle'))
  push('display_change_right', () => formats.swap(own.formats, 'middle', 'right'))
  push('display_change_across', () => formats.swap(own.formats, 'left', 'right'))
  return w
}

// ---- the screens ----

const PLACES: formats.Place[] = [...SIDES.flatMap((side) => ([1, 2, 3, 4, 5, 6] as const).map((n) => `${side}_${n}` as const)), ...([1, 2, 3, 4, 5] as const).map((n) => `foot_${n}` as const)]

// alight is how brightly a display shows, by its switch and its two knobs.
function alight(f: Flight, own: Own, display: formats.Display): number {
  const s = own.switches, at = (what: string) => s[`display_${display}_${what}`] ?? 1
  return f.power.main && at('power') ? clamp(at('brightness') * 1.6) * (0.8 + 0.2 * at('contrast')) : 0
}

// KEY is a key's dots each way on its sheet, and ACROSS how many stand in a row.
const KEY = 112, ACROSS = 6
// sheet is a face spread over small glasses, each drawn in its own piece.
function sheet(name: string, pieces: { glass: string; width: number; height: number; draw: (on: Context, f: Flight) => void }[], how: Pick<Face, 'every' | 'bright'>): Face {
  const parts: Part[] = []
  let x = 0, y = 0, high = 0, width = 0
  pieces.forEach((one, k) => {
    if (k && k % ACROSS === 0) [x, y, high] = [0, y + high + GAP, 0]
    parts.push({ glass: one.glass, x, y, width: one.width, height: one.height })
    x += one.width + GAP
    high = Math.max(high, one.height)
    width = Math.max(width, x)
  })
  return {
    glass: name, width, height: y + high + GAP, parts, ...how,
    draw: (on, f) => pieces.forEach((one, k) => {
      on.save()
      on.beginPath()
      on.rect(parts[k].x, parts[k].y, one.width, one.height)
      on.clip()
      on.translate(parts[k].x, parts[k].y)
      one.draw(on, f)
      on.restore()
    }),
  }
}
const GAP = 4 // dots, that no glass shows its neighbour's edge

// LARGE are the small screens that are drawn each on a sheet of its own; the others,
// windows of a word or a few figures, share one.
const LARGE: readonly indicators.Screen[] = ['warnings', 'standby', 'head_screen', 'keypad', 'engine_left', 'engine_right']

export function start(game: Game, points: Pit): Station {
  const own = kept(points), glasses = (points.cockpit as { screens?: Record<string, unknown> }).screens ?? {}, lamps = Object.keys(points.cockpit.lamps ?? {})
  const coasts: Shores = shores(game.ground)
  let last: Flight | null = null, frame = 0, drawn = -1, state: indicators.State | null = null, land: formats.State['land'] = [], charted = -Infinity
  // whole is a frame's state, made once for all that read it
  const whole = (f: Flight): indicators.State => {
    if (drawn !== frame || !state) {
      if (Math.abs(f.time - charted) > 0.5) [charted, land] = [f.time, coasts.lines(f.position)]
      ;[drawn, state] = [frame, picture(f, own, game.wires, land)]
    }
    return state
  }
  const wires = wired(game, own, points, () => last, () => last && whole(last))
  if (game.wires.sensor_infrared?.read?.() !== 0) game.wires.sensor_infrared?.set?.(0)
  const knob = (name: string) => clamp((own.switches[name] ?? 0.6) * 1.6)
  const essential = (name = '') => (f: Flight) => (f.power.battery || f.power.main ? (name ? knob(name) : 1) : 0)

  const faces: Face[] = formats.DISPLAYS.map((display): Face => ({
    glass: `display_${display}`, width: formats.SIZE, height: formats.SIZE, every: 0.05, bright: (f) => alight(f, own, display),
    draw: (on, f) => {
      formats.draw(on, own.formats, whole(f), display)
      if (own.formats.shown[display] !== 'repeater') return
      const { x, low, high } = combiner.FIELD, scale = (formats.SIZE / 2 / x) * 0.94
      on.strokeStyle = on.fillStyle = formats.C.green
      on.lineWidth = 3
      combiner.draw(pen(on, { left: -x, right: x, bottom: low, top: high }, { x: formats.SIZE / 2, y: formats.SIZE / 2 + ((low + high) / 2) * scale, scale }, 'Hornet Display'), sight(f, own), f.body)
    },
    touch: (x, y, touch) => {
      const [across, down] = formats.paged(x, y)
      if (touch === 'up') own.pointer = null
      else if (touch !== 'wheel') own.pointer = { display, x: across, y: down }
      if (touch !== 'down' || !last) return
      const name = formats.touch(own.formats, { ...whole(last), cursor: own.pointer })
      if (name) game.choose(name)
    },
  }))
  for (const screen of LARGE) {
    const [width, height] = indicators.SCREENS[screen], light = { warnings: '', standby: '', head_screen: 'symbol_brightness', keypad: 'keypad_brightness' }[screen as string] ?? 'engine_contrast'
    const bright = essential(light)
    faces.push({ glass: screen, width, height, every: 0.1, bright: screen === 'standby' ? (f) => (own.standby ? bright(f) : 0) : bright, draw: (on, f) => indicators.draw(on, screen, own.panel, whole(f)) })
  }
  const small = (Object.keys(indicators.SCREENS) as indicators.Screen[]).filter((screen) => !LARGE.includes(screen))
  faces.push(sheet('windows', small.map((screen) => ({
    glass: screen, width: indicators.SCREENS[screen][0], height: indicators.SCREENS[screen][1], draw: (on, f) => indicators.draw(on, screen, own.panel, whole(f)),
  })), { every: 0.2, bright: essential() }))

  // the keys that are little screens
  const key = (glass: string, legend: (f: Flight) => formats.Key | undefined) => ({ glass, width: KEY, height: KEY, draw: (on: Context, f: Flight) => formats.legend(on, legend(f), KEY, KEY) })
  const has = (glass: string) => glass in glasses
  for (const display of formats.DISPLAYS)
    faces.push(sheet(`display_${display}_keys`, PLACES.map((place) => key(`display_${display}_${place}`, (f) => formats.keys(own.formats, whole(f), display)[place])).filter((one) => has(one.glass)), { every: 0.1, bright: (f) => alight(f, own, display) }))
  faces.push(sheet('entry_keys', Array.from({ length: 12 }, (_, k) => key(`entry_${k + 1}`, (f) => indicators.entries(own.panel, whole(f))[k])).filter((one) => has(one.glass)), { every: 0.1, bright: essential('keypad_brightness') }))
  const round = [...['head_1', 'head_2', 'head_3', 'head_4', 'head_5'], ...SIDES.flatMap((side) => [1, 2, 3].map((n) => `head_${side}_${n}`)), 'standby_left', 'standby_right']
  faces.push(sheet('head_keys', round.map((name) => key(name, () => (name.startsWith('standby') ? indicators.standbys(own.panel) : indicators.heads(own.panel))[name])).filter((one) => has(one.glass)), { every: 0.1, bright: essential('symbol_brightness') }))

  const { x, low, high } = combiner.FIELD
  return {
    wires, faces: faces.filter((face) => !face.parts || face.parts.length),
    symbols: {
      field: { left: -x, right: x, bottom: low, top: high }, bright: (f) => (f.power.main && own.sight.glass && own.switches.head_power !== 0 ? knob('symbol_brightness') : 0),
      legible: combiner.LEGIBLE, draw: (on, f, scale) => combiner.draw(on, sight(f, own), f.body, scale),
    },
    visor: {
      field: { left: -visor.FIELD.x, right: visor.FIELD.x, bottom: -visor.FIELD.y, top: visor.FIELD.y }, bright: (f) => (f.power.main && own.sight.helmet && glancing(f, points) ? 1 : 0),
      draw: (on, f) => visor.draw(on, glance(f, own), f.head),
    },
    lamps: (f) => lit(f, own, game.wires, lamps),
    step: (f) => {
      last = f
      frame++
      pass(game, own, f)
      coasts.step(f.position, 150)
    },
  }
}

const documents = import.meta.glob<Pit>('../assets/typhoon-cockpit{,-new}.json', { import: 'default', eager: true })
const document = (documents['../assets/typhoon-cockpit.json'] ?? documents['../assets/typhoon-cockpit-new.json']) as Pit | undefined
const model = finished('typhoon-cockpit')
// cockpit is the jet's, once tools/typhoon has built it.
export const cockpit: Cockpit | null = document && model ? { model, points: document, languages: ['english'], start: (game) => start(game, document) } : null
