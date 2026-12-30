// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The A-10C's cockpit at work (claude/plans/air-a10.md): what the game tells every
// cockpit (station.ts) put into what this one's head-up display, helmet, screens and
// dials read, its switches tied to the game's, and which lamps are lit. The jet's own
// units stay in the drawings; all is metric here.
//
// Guessed, since no source open to us says: the angle the gauge's units count from,
// how the fuel lies in the tanks once some is burnt, how long the oxygen lasts, the
// shortest range for a bomb, and what each caution stands for where the game's own
// faults and the jet's lamps do not match one for one. For the targeting pod, that its
// A-G button points it down the nose again, the words for a head turned in, and that
// the trigger fires its laser as well as the nosewheel button, whose key in the game
// lets the autopilot go: the trigger does it in every other jet here.
import { model as shape } from './a10c'
import * as dials from './a10c-dials'
import * as helmet from './a10c-helmet'
import * as hud from './a10c-hud'
import * as pages from './a10c-screens'
import { airframe, CLASS } from './airframes'
import type { Points } from './cockpit'
import litening from './litening.json'
import * as pods from './pod'
import { ORDNANCE } from './stores'
import { ordered, type Carrier, type Caution, type Cockpit, type Face, type Flight, type Game, type Load, type Station, type Vector, type Wire } from './station'

const D = Math.PI / 180, FOOT = 0.3048, KNOT = 1852 / 3600, POUND = 0.45359237, PSI = 1 / 6.894757
const EARTH = 6371008.8 // m, its mean radius
const GRAVITY = 9.80665

// ---- words ----

// NAMES are the store codes as the jet's displays write them, where they are not
// simply the code in capitals: a launcher by what it holds, its rockets' warhead or their
// own designation (dcs-a10c2-manual).
const NAMES: Record<string, string> = { '9m': 'AIM-9', '9x': 'AIM-9', bsu49: 'MK82AIR', tank: 'TK600', lau131: 'M151', 'lau131-apkws': 'AGR-20A' }
const named = (code: string) => NAMES[code] ?? code.toUpperCase()
const RACKS: Record<string, string> = { '': 'PYLON', pylon: 'PYLON', ter9a: 'TER-9', lau88: 'LAU-88', lau117: 'LAU-117', alq184: 'ALQ-184', litening: 'AAQ-28', twin: 'LAU-105' }
// use is what a store is let go as: '' for a tank and an empty station.
export function use(one: Load): pages.Store['use'] {
  const sort: string | undefined = CLASS[one.name]
  if (one.count === 0 || !sort || sort === 'fuel') return ''
  return sort === 'ground' ? (one.name.startsWith('agm65') ? 'missile' : one.name.startsWith('lau') ? 'rocket' : 'bomb') : 'air'
}
const against = (one: Load) => use(one) !== '' && use(one) !== 'air' // the ground

// LAMPS is the lamp each of the game's cautions lights.
export const LAMPS: Partial<Record<Caution, string>> = {
  engine_fire_left: 'fire_left', engine_fire_right: 'fire_right', flameout_left: 'caution_l_eng_oil_press', flameout_right: 'caution_r_eng_oil_press',
  engine_left: 'caution_l_eng_hot', engine_right: 'caution_r_eng_hot', generator_left: 'caution_l_gen', generator_right: 'caution_r_gen', generators: 'caution_l_conv', battery: 'caution_inst_inv',
  bleed_left: 'caution_bleed_air_leak', bleed_right: 'caution_bleed_air_leak', fuel_low: 'caution_l_main_fuel_low', fuel_leak: 'caution_l_r_tks_unequal', flight_controls: 'caution_pitch_sas', mechanical: 'caution_yaw_sas',
  canopy: 'canopy_unlocked', antiskid: 'caution_anti_skid', seat: 'caution_seat_not_armed', autopilot: 'caution_eac', computer_one: 'caution_cicu', computer_two: 'caution_laste', inertial: 'caution_nav',
  position: 'caution_nav', satellite: 'caution_nav', identification: 'caution_iff_mode_4', probe: 'refuel_disconnect',
}
// SILENT are those it has no lamp for: they show elsewhere, or the jet lacks the thing.
export const SILENT: readonly Caution[] = [
  'fuel_fire', 'accumulator_auxiliary', 'accumulator_brake', 'fuel_bingo', 'fuel_home', 'structure', 'gear_nose', 'gear_left', 'gear_right', 'wing_unlocked', 'brake_parking', 'helmet', 'countermeasures', 'lift',
]

// ---- what the cockpit keeps itself ----

export type Delivery = 'CCIP' | 'CCRP'
interface Place { number: number; name: string; latitude: number; longitude: number; altitude: number }
type Hand = 'left' | 'right'
const HANDS = ['left', 'right'] as const

export interface Own {
  displays: pages.Displays
  switches: Record<string, number> // where each stands that the game does not hold
  training: boolean // the master arm at TRAIN, which the game sees as safe
  air: boolean // the gun chosen against an aircraft
  delivery: Delivery
  sight: number // which of the gun's sights
  depression: number | null // mils, the ring let down by hand
  bright: Record<pages.Side, number>
  lit: number // the control display unit's screen, 0 to 1
  shifted: boolean // the up-front panel's FUNC, which gives its next key its second work
  lettered: boolean // its LTR, which has the digits write letters
  struck: { key: string; at: number; letter: number } | null // the letter key pressed last, for its next letter
  count: number // s the pilot's own count runs for
  until: number | null // when it runs out, s of the game
  watch: number | null // when the clock's was started
  program: number // the countermeasures'
  oxygen: number // l
  turn: number // rad/s
  heading: number | null // a frame ago
  dialled: { first: number | null; second: number | null; third: number } // MHz on the radios' knobs, where the game's own could not take it; the third radio's always
  beacon: number // the channels set
  landing: number
  marks: Place[] // the places marked
  mark: number | null // the one steered to
  powered: number // s the Mavericks have had power
  starting: Record<Hand, number | null> // when each engine was asked to start, s of the game
  cut: Record<Hand, boolean> // its lever at OFF a frame ago
  spun: number // when the crank is next tried
  asked: number // when the autopilot was last asked for something
  pressed: number | null // when the master mode's button went down
  source: 'steerpoint' | 'beacon' | 'landing' // what the course dial follows: whichever of its panel's buttons was pushed last
  pneumatic: boolean // the altimeter on its own capsule
  trimmed: boolean // the takeoff trim asked for
  testing: boolean // the fuel gauge's test held
  detecting: boolean // the fire detectors' test held
  flicked: { name: string; by: number; at: number } | null // the hat pushed last, for it to be seen
  aim: Aim
}
// Aim is how the hands' controls have the targeting pod, beside what its page keeps.
interface Aim {
  ready: boolean // it was running before the flight began
  steered: boolean // what it follows: the place steered to, or a line down from the nose
  resume: '' | 'area' | 'point' // what it takes up again once the slew control is let go
  boat: number | null // where the switch that chooses its camera last stood
  china: { way: number; at: number } | null // the switch that changes its field held, and since when
  squeezed: boolean // the nosewheel button held
  pulled: boolean // either of the laser's controls, a frame ago
  firing: boolean
}
const FULL = 5 // l of oxygen
const WARM = 180 // s before a Maverick is ready
const MANY = 100 // seconds of anything too long to count

// RUNNING is where the switches stand in a jet ready to fly, where the model opens
// with them off.
const RUNNING: Record<string, number> = {
  display_left_power: 2, display_right_power: 2, fire_control: 2, interface_unit: 1, tactical_radio: 1, unit_power: 1, inertial_power: 1, landing_power: 1, targeting_pod: 1, throttle_boat: 0, pitot_heat: 1, helmet_sight: 2, gun_arm: 2,
  dispenser_warning: 1, dispenser_jammer: 1, dispenser_receiver: 1, dispenser_release: 1, dispenser_mode: 2, multiband_mode: 2, beacon_mode: 0, auxiliary_generator: 0, attitude_trim: 0.5,
}

export const kept = (points: Pick<Points, 'joints'>): Own => ({
  displays: pages.fresh(),
  switches: Object.fromEntries(Object.entries(points.joints).flatMap(([name, joint]) => (joint.rest === undefined ? [] : [[name, RUNNING[name] ?? joint.rest]]))),
  training: false, air: false, delivery: 'CCIP', sight: 0, depression: null, bright: { left: 1, right: 1 }, lit: 1, shifted: false, lettered: false, struck: null, count: 120, until: null, watch: null, program: 0,
  oxygen: FULL, turn: 0, heading: null, dialled: { first: null, second: null, third: 40.5 }, beacon: 74, landing: 11, marks: [], mark: null, powered: 0,
  starting: { left: null, right: null }, cut: { left: true, right: true }, spun: -Infinity, asked: -Infinity, pressed: null, source: 'steerpoint', pneumatic: false, trimmed: false, testing: false, detecting: false, flicked: null,
  aim: { ready: false, steered: false, resume: '', boat: null, china: null, squeezed: false, pulled: false, firing: false },
})

const around = (radians: number) => Math.atan2(Math.sin(radians), Math.cos(radians))

// pass is a time gone by: the oxygen breathed, ten hours' worth, the turn worked out
// from the heading, and the Mavericks' gyros running up, which a jet met in the air
// has done already, as its targeting pod has.
export function pass(f: Flight, own: Own, seconds: number): void {
  own.oxygen = Math.max(0, own.oxygen - (seconds * FULL) / 36000)
  if (own.heading === null) {
    own.powered = f.grounded ? 0 : WARM
    own.aim.ready = !f.grounded
    if (!f.grounded) own.displays.pod.mode = 'ground'
  }
  else if (seconds > 0) own.turn += (around(f.heading - own.heading) / seconds - own.turn) * Math.min(1, seconds / 0.5)
  own.heading = f.heading
  own.powered = f.power.main && f.loads.some((one) => use(one) === 'missile') ? own.powered + seconds : 0
  if (own.until !== null && f.time > own.until) own.until = null
}

// hold has the autopilot take up what its switch says, or let go where it is on: ALT
// keeps the bank and the height, ALT/HDG the height and the heading, and PATH the way
// the jet goes, which the game's attitude hold comes nearest. The two that fly level
// take no more than ten degrees of bank, and none works without the EAC switch and the
// stability system.
export function hold(game: Game, own: Own, f: Flight): void {
  const s = own.switches, steady = ['pitch_damper_left', 'pitch_damper_right', 'yaw_damper_left', 'yaw_damper_right'].every((name) => s[name] === 1)
  if (f.autopilot.on) return game.hold('')
  if (s.attitude_control !== 1 || !steady || (s.autopilot_mode > 0 && Math.abs(f.roll) > 10 * D)) return
  own.asked = f.time
  if (s.autopilot_mode !== 1) game.hold('attitude')
  if (s.autopilot_mode < 2) game.hold('barometric')
}

const SPUN = 0.55 // the core's speed that lets the starter go
const PATIENCE = 90 // s an engine is cranked before it is given up

// tend is what goes on by itself. The first bomb is chosen against the ground when
// nothing is. An engine starts as its lever comes out of OFF, or as its switch is held
// at IGN, once the auxiliary unit gives air: the starter turns one at a time and lets
// go when it runs.
export function tend(game: Game, own: Own, f: Flight): void {
  if (f.mode === 'missile') own.air = true
  else if (f.mode !== 'gun') own.air = false
  const bomb = f.mode === 'ground' && !f.weapon && f.loads.find(against)
  if (bomb) game.select(bomb.name)

  const crank = game.wires.engine_crank
  HANDS.forEach((side, k) => {
    const cut = (f.throttles[k] ?? 0) < 0, running = (f.engines[k]?.speed ?? 0) >= SPUN, at = own.switches[`engine_operate_${side}`]
    if ((own.cut[side] && !cut) || at === 2) own.starting[side] ??= f.time
    own.cut[side] = cut
    if (running || cut || at === 0 || f.time - (own.starting[side] ?? f.time) > PATIENCE) own.starting[side] = null
  })
  const next = own.starting.left !== null ? 0 : own.starting.right !== null ? 2 : 1
  if (next === 1) {
    if (own.spun > -Infinity) crank?.set?.(1)
    own.spun = -Infinity
  } else if (f.auxiliary >= 1 && f.time >= own.spun) {
    own.spun = f.time + 1
    if (crank?.read?.() !== next) crank?.set?.(next)
  }
}

// ---- where things lie ----

const unit = (v: Vector): Vector => { const long = Math.hypot(v.x, v.y, v.z) || 1; return { x: v.x / long, y: v.y / long, z: v.z / long } }
type Height = (north: number, east: number) => number | null

// heights is the ground's height, m above the sea, so many metres from the jet.
export const heights = (game: Pick<Game, 'ground'>, f: Flight): Height => (north, east) => game.ground(f.position.latitude + north / EARTH / D, f.position.longitude + east / EARTH / D / Math.cos(f.position.latitude * D))

// steering is the place steered to: a mark of the pilot's own, or the route's.
export function steering(f: Flight, own: Own): pages.State['steer'] {
  const mark = own.marks.find((one) => one.number === own.mark)
  if (!mark) return f.steer && { number: f.steer.number, name: f.steer.name, bearing: f.steer.bearing, range: f.steer.range, time: f.steer.time, altitude: f.steer.altitude }
  const { north, east } = placed(f, mark), range = Math.hypot(north, east)
  return { number: mark.number, name: mark.name, bearing: Math.atan2(east, north), range, time: f.groundspeed > 1 ? range / f.groundspeed : null, altitude: mark.altitude }
}
function placed(f: Flight, one: Place): { north: number; east: number } {
  return { north: (one.latitude - f.position.latitude) * D * EARTH, east: around((one.longitude - f.position.longitude) * D) * EARTH * Math.cos(f.position.latitude * D) }
}
const route = (f: Flight, own: Own): pages.State['route'] => [...f.route, ...own.marks.map((one) => ({ number: one.number, name: one.name, ...placed(f, one), altitude: one.altitude }))]

// gone is where a round of the gun is, m from the jet, so long after it left: along
// the barrels at its muzzle's speed and the jet's together, slowed by the air as the
// flight core slows it, and fallen. The core fires along the jet's own line.
const LONG = 12 // s a round is followed for
function flown(f: Flight): { at: (time: number) => Vector; after: (range: number) => number } {
  const { muzzle, drag } = airframe('a10c').gun!, { forward } = f.body, path = f.path ?? forward, speed = Math.hypot(f.groundspeed, f.climb)
  const start = { x: forward.x * muzzle + path.x * speed, y: forward.y * muzzle + path.y * speed, z: forward.z * muzzle + path.z * speed }
  const fast = Math.hypot(start.x, start.y, start.z), way = unit(start), length = drag * Math.exp(Math.max(0, f.position.altitude) / 8500)
  return {
    at: (time) => {
      const far = length * Math.log1p((fast * time) / length)
      return { x: way.x * far, y: way.y * far - 0.5 * GRAVITY * time * time, z: way.z * far }
    },
    after: (range) => (length / fast) * Math.expm1(range / length),
  }
}

// struck is where the gun's rounds would meet the ground, or null where they would
// not within twelve seconds.
export function struck(f: Flight, ground: Height): hud.Impact | null {
  const { at } = flown(f)
  const above = (time: number) => { const p = at(time), under = ground(-p.z, p.x); return under === null ? null : f.position.altitude + p.y - under }
  let low = 0
  for (let time = 0.25; time <= LONG; time += 0.25) {
    const over = above(time)
    if (over === null) return null
    if (over > 0) { low = time; continue }
    let high = time
    for (let k = 0; k < 12; k++) { const middle = (low + high) / 2; if ((above(middle) ?? 0) > 0) low = middle; else high = middle }
    const p = at(high)
    return { toward: unit(p), range: Math.hypot(p.x, p.y, p.z), time: high }
  }
  return null
}

// ---- the game's state as the displays read it ----

const arm = (f: Flight, own: Own) => (f.armed ? 'ARM' : own.training ? 'TRAIN' : 'SAFE')
const heard = (f: Flight, own: Own) => (own.switches.sensor_altimeter === 1 ? f.radar : null)
const working = (f: Flight, own: Own) => f.power.main && own.switches.fire_control > 0 // the fire control computer
const seen = (f: Flight, own: Own) => (own.switches.altitude_source === 2 ? f.altitude : f.position.altitude) // BARO, or what the computers make of it
const LOAD = 'CM' // the gun's rounds: combat mix
const SPAN = 11 // m, the wing the gun's funnel is made for
const LEAST = 3000 * FOOT // the shortest range a bomb is let go from (guessed)
const RANGES = [4000, 8000, 12000].map((feet) => feet * FOOT)

export function mode(f: Flight, own: Own): hud.Mode {
  return f.mode === 'navigation' ? 'NAV' : f.mode === 'ground' ? own.delivery : f.mode === 'missile' || own.air ? 'AIR' : 'GUNS'
}
const chosen = (f: Flight) => f.loads.find((one) => one.name === f.weapon?.name && one.count > 0)
const carrying = (f: Flight, name: string) => f.loads.filter((one) => one.name === name && one.count > 0).map((one) => one.station)

function missile(f: Flight, own: Own): pages.Missile | null {
  const one = [chosen(f), ...f.loads].find((load) => load && use(load) === 'missile')
  return one ? { name: named(one.name), station: one.station, status: own.powered <= 0 ? 'OFF' : own.powered < WARM ? 'ALIGN' : 'RDY', on: own.powered } : null
}

export function glass(f: Flight, own: Own, ground: Height, pod: pages.Pointed | null = null): hud.State {
  const { weapon } = f, now = mode(f, own), radar = heard(f, own), path = f.path ?? f.body.forward, load = chosen(f), kind = load ? use(load) : ''
  const over = f.radar ?? Math.max(0, f.position.altitude - (ground(0, 0) ?? 0)), aimed = now === 'CCIP' || now === 'CCRP'
  const toward = aimed && kind !== 'missile' ? (weapon?.toward ?? null) : null
  const fall = toward && toward.y < -1e-3 && weapon?.time ? { toward, range: over / -toward.y, time: weapon.time } : null
  const steer = steering(f, own), off = steer ? around(steer.bearing - f.track) : 0, along = fall ? fall.range * Math.hypot(fall.toward.x, fall.toward.z) : 0
  const looking = pod && pods.looks(pod.state) && own.displays.pod.mode === 'ground' ? pod.state : null
  const gun = now === 'GUNS' ? flown(f) : null, eye = now === 'CCIP' && kind === 'missile' ? missile(f, own) : null
  return {
    path, heading: f.heading - f.variation, airspeed: f.airspeed, reading: '', load: f.load, altitude: seen(f, own), source: 'RDB'[own.switches.altitude_source] ?? 'B', radar, alert: f.caution, mode: now, arm: arm(f, own),
    gun: { load: LOAD, rounds: f.gun }, sight: own.sight, shot: gun && struck(f, ground), ranges: gun ? RANGES.map((range) => unit(gun.at(gun.after(range)))) : [],
    clear: f.climb < -1 ? Math.max(0, over - f.floor) / -f.climb : MANY,
    profile: aimed && weapon && load ? { name: named(weapon.name), stations: carrying(f, weapon.name).map((station) => 'X123456789AB'[station]).join(''), release: kind === 'missile' ? '' : 'SGL' } : null,
    fall, rocket: kind === 'rocket', least: LEAST, release: now === 'CCRP' && fall && steer && f.groundspeed > 1 ? { off, time: (steer.range * Math.cos(off) - along) / f.groundspeed } : null,
    missile: eye && { toward: weapon?.toward ?? null, range: f.target?.range ?? null, least: f.zone?.least ?? 0, most: f.zone?.most ?? 0, status: eye.status },
    seeker: f.mode === 'missile' ? (weapon?.toward ?? null) : null, ready: weapon?.ready ?? false, shots: f.mode === 'gun' && own.air ? f.shots.map((shot) => ({ toward: shot.toward, half: SPAN / 2 / Math.max(shot.range, 1) })) : [],
    steer: steer && { ...steer, bearing: steer.bearing - f.variation }, mark: looking && { toward: looking.look!, sound: !looking.masked }, laser: looking ? pages.laser(own.displays.pod, looking, f.clock) : '', depression: own.depression, written: own.displays.unit.typed || null, hack: own.until === null ? null : Math.max(0, own.until - f.time), clock: f.clock, time: f.time,
  }
}

const LETTERS = ['', 'X', 'M', 'S', 'A'] as const // OFF, STBY, MAN, SEMI, AUTO
const PROGRAMS = ['A', 'B', 'C', 'D']
const MEGAHERTZ = (value: number) => value.toFixed(3) // i18n-format-ok: the jet's own display

// radio is what a set shows: what its knobs were last put to where the game's own
// could not take it, else the game's, a frequency written in full.
function radio(told: string | undefined, dialled: number | null): string {
  if (dialled !== null) return MEGAHERTZ(dialled)
  const value = Number(told)
  return told?.includes('.') && Number.isFinite(value) ? MEGAHERTZ(value) : (told ?? '')
}

export function picture(f: Flight, own: Own, ground: Height | null = null, pod: pages.Pointed | null = pointing(null, own, f)): pages.State {
  const s = own.switches, kinds = new Set(f.cautions.map((c) => c.name)), jammer = f.loads.find((one) => (one.name || one.fixture).startsWith('alq')), { weapon } = f, load = chosen(f), on = f.power.main
  return {
    clock: f.clock, day: f.day, heading: f.heading, variation: f.variation, track: f.track, pitch: f.pitch, roll: f.roll, position: f.position, altitude: f.altitude, radar: heard(f, own), airspeed: f.airspeed, true: f.true, groundspeed: f.groundspeed, wind: f.wind,
    mode: mode(f, own), arm: arm(f, own), gun: { rounds: f.gun, load: LOAD, armed: f.armed && s.gun_arm !== 1 }, contacts: s.tactical_radio ? f.contacts : f.contacts.filter((one) => one.source !== 'link'),
    threats: s.dispenser_receiver ? f.threats : [],
    stores: f.loads.map((one) => ({ station: one.station, name: one.name && one.count > 0 ? named(one.name) : '', rack: RACKS[one.fixture] ?? one.fixture.toUpperCase(), count: one.count, use: use(one), status: one.jammed ? 'HUNG' : use(one) && f.armed && !ORDNANCE[one.name]?.captive ? 'RDY' : '' })), // one that cannot leave its rail is never ready; HUNG, where a hit has jammed its rack, is guessed, as the F/A-18C's
    profile: weapon && load ? { name: named(weapon.name), use: use(load), release: 'SGL', fuse: 'N/T' } : null, missile: missile(f, own),
    pod,
    route: route(f, own), steer: steering(f, own), height: ground,
    radios: { first: s.multiband_mode === 0 ? '' : radio(f.radios[0], own.dialled.first), second: s.ultra_function === 0 ? '' : radio(f.radios[1], own.dialled.second), third: s.very_mode === 0 ? '' : MEGAHERTZ(own.dialled.third) },
    beacon: s.beacon_mode === 0 ? '' : `${String(own.beacon).padStart(3, '0')}X`, landing: s.landing_power === 0 ? '' : (108.1 + 0.2 * (own.landing - 1)).toFixed(2), // i18n-format-ok: the jet's own display
    working: {
      CICU: on && s.interface_unit === 1 && !kinds.has('computer_one'), CADC: on, EGI: on && s.inertial_power === 1 && !kinds.has('inertial'), IFFCC: on && s.fire_control === 2 && !kinds.has('computer_two'), DTS: on, CDU: on && s.unit_power === 1,
      UFC: on, TGP: fed(f, own), HUD: on, HARS: on, JTRS: on && s.tactical_radio === 1, AIU: on,
    },
    countermeasures: {
      chaff: f.countermeasures.chaff, flares: f.countermeasures.flares, mode: LETTERS[s.dispenser_mode] ?? '', program: PROGRAMS[own.program], releasing: false, jamming: f.countermeasures.jamming, jammer: jammer && s.dispenser_jammer ? 'SAM1' : '',
      warning: s.dispenser_warning > 0, receiver: s.dispenser_receiver > 0, dispenser: s.dispenser_release > 0, launch: f.threats.some((one) => one.level === 'launch'),
    },
    hacked: own.watch === null ? null : f.time - own.watch,
  }
}

const way = (f: Flight, point: { north: number; east: number; altitude: number | null }) => unit({ x: point.east, y: (point.altitude ?? 0) - f.position.altitude, z: -point.north })
export function sight(f: Flight, own: Own): helmet.State {
  const at = steering(f, own)?.number
  return {
    heading: f.heading - f.variation, variation: f.variation, airspeed: f.airspeed, altitude: seen(f, own), radar: heard(f, own),
    marks: route(f, own).map((one) => ({ toward: way(f, one), name: one.name, current: one.number === at })), contacts: f.contacts,
  }
}

// UNITS is the angle of attack the gauge counts its units from, so that the approach's
// twenty stand at the flight core's own approach angle, 7.5 degrees (guessed: a unit is
// taken for a degree).
export const ONSPEED = 7.5
const UNITS = 20 - ONSPEED

// What the tanks hold, as shares of the fuel inside: the two mains in the body, and
// the two in the wings' roots, which empty first (documents.md, Fuel order; the split
// itself is a guess).
const MAINS = 0.65
const HELD: Record<string, number> = { tank: 600 * 6.7 * POUND }

// measured is the fuel gauge: the sum, and its two needles as the selector has them.
export function measured(f: Flight, own: Own): dials.State['fuel'] {
  const { inside, outside, capacity } = f.fuel, body = Math.min(inside, capacity * MAINS), total = inside + outside
  const held = f.loads.map((one) => ({ station: one.station, most: (HELD[one.name] ?? 0) * one.count })), most = held.reduce((sum, one) => sum + one.most, 0)
  const at = (station: number) => (most ? (outside * (held.find((one) => one.station === station)?.most ?? 0)) / most : 0)
  const both = (each: number) => ({ total, left: each, right: each })
  if (own.testing) return { total: 6000 * POUND, left: 3000 * POUND, right: 3000 * POUND }
  return [both(inside / 2), both(body / 2), both((inside - body) / 2), { total, left: at(4), right: at(8) }, { total, left: at(6), right: 0 }][own.switches.fuel_display] ?? both(body / 2)
}

// limit is the most the jet is let go at a height, as the air it meets reads: 450
// knots, or three quarters of the speed of sound.
function limit(altitude: number): number {
  const press = (1 - 2.25577e-5 * Math.max(0, Math.min(altitude, 11000))) ** 5.25588, mach = 0.75
  return Math.min(450 * KNOT, 340.294 * Math.sqrt(5 * ((press * ((1 + 0.2 * mach * mach) ** 3.5 - 1) + 1) ** (2 / 7) - 1)))
}

const DOT = 5 * D // off the course to one dot of the bar, and off a landing beam
const BEAM = { across: 1.25 * D, up: 0.35 * D }

export function needles(f: Flight, own: Own): dials.State {
  const s = own.switches, steer = steering(f, own), to = { steerpoint: steer, beacon: s.beacon_mode ? f.beacon : null, landing: null }[own.source], beam = own.source === 'landing' && s.landing_power ? f.landing : null
  const set = (f.selected.course ?? f.selected.heading) - f.variation, bearing = to ? to.bearing - f.variation : null, away = bearing === null ? null : around(bearing - set)
  const engine = (k: number): dials.Engine => { const e = f.engines[k]; return { fan: e?.fan ?? 0, core: e?.speed ?? 0, heat: e?.heat ?? f.outside, flow: e?.flow ?? 0, oil: (e?.oil ?? 0) * PSI } }
  const within = (value: number) => Math.max(-1, Math.min(1, value)), turn = steer && around(steer.bearing - f.track)
  return {
    powered: f.power.main, airspeed: f.airspeed, index: (50 + s.airspeed_index * 450) * KNOT, limit: limit(f.position.altitude), altitude: f.altitude, pressure: f.pressure, pneumatic: own.pneumatic || !f.power.main, climb: f.climb,
    load: f.load, most: f.most, least: f.least, units: Math.max(0, Math.min(30, f.alpha / D + UNITS)), pitch: f.pitch, roll: f.roll, heading: f.heading - f.variation, side: f.side, turn: own.turn, trim: (s.attitude_trim - 0.5) * 20 * D,
    bars: beam ? { bank: within(-beam.across / BEAM.across / 2), pitch: within(-beam.up / BEAM.up / 2) } : f.director ? { bank: within(f.director.roll / (30 * D)), pitch: within(f.director.pitch / (10 * D)) } : turn !== null && own.source === 'steerpoint' ? { bank: within((Math.max(-30 * D, Math.min(30 * D, turn)) - f.roll) / (30 * D)), pitch: 0 } : null,
    glide: beam ? beam.up / BEAM.up : null,
    course: { set, bearing, range: to?.range ?? null, off: beam ? -beam.across / BEAM.across : away === null ? null : Math.asin(Math.sin(away)) / DOT, to: away === null || Math.cos(away) >= 0 },
    steer: steer && steer.bearing - f.variation, bug: f.selected.heading - f.variation, engines: [engine(0), engine(1)], auxiliary: { speed: f.auxiliary, heat: f.outside + (450 - f.outside) * f.auxiliary },
    fuel: measured(f, own), hydraulics: [(f.hydraulics[0] ?? 0) * 3000, (f.hydraulics[1] ?? f.hydraulics[0] ?? 0) * 3000], flaps: f.drive('flap') * 20, oxygen: { left: own.oxygen, pressure: s.oxygen_supply && own.oxygen > 0 ? 65 : 0 }, cabin: f.cabin, clock: f.clock,
  }
}

// ---- lamps ----

// lit is every lamp that is on. down is where the gear's handle stands.
export function lit(f: Flight, own: Own, down: boolean, all: Iterable<string>): Set<string> {
  if (!f.power.battery) return new Set()
  if (f.lights.test) return new Set(all)
  const on = new Set<string>(), s = own.switches, when = (name: string, is: boolean) => is && on.add(name)
  const bad = new Set(f.cautions.map((c) => c.name)), alpha = f.alpha / D
  for (const name of bad) if (LAMPS[name]) on.add(LAMPS[name])
  if (bad.has('generators')) on.add('caution_r_conv')
  when('master_caution', f.caution)
  for (const [leg, name] of [['nose', 'gear_nose'], ['left', 'gear_left'], ['right', 'gear_right']] as const) when(`gear_${leg}`, f.gear > 0.99 && !bad.has(name))
  when('gear_handle', f.alarm === 'gear' || (down ? f.gear < 0.99 : f.gear > 0.01))
  if (f.gear > 0.99) { // the indexer works with the nosewheel down
    when('approach_slow', alpha > ONSPEED + 0.7)
    when('approach_right', Math.abs(alpha - ONSPEED) < 1.2)
    when('approach_fast', alpha < ONSPEED - 0.7)
  }
  for (const name of ['fire_left', 'fire_auxiliary', 'fire_right']) when(name, own.detecting)
  when('gun_ready', f.armed && s.gun_arm !== 1 && f.gun > 0)
  when('steering_engaged', f.steering)
  when('canopy_unlocked', f.drive('canopy') > 0.02)
  when('refuel_ready', f.drive('receptacle') > 0.98)
  when('takeoff_trim', f.grounded && own.trimmed && Math.abs(f.trim.pitch) + Math.abs(f.trim.roll) + Math.abs(f.trim.yaw) < 0.02)
  when('missile_launch', s.dispenser_receiver > 0 && f.threats.some((one) => one.level === 'launch') && f.time % 0.5 < 0.3)
  when('camera_recording', s.camera_power === 2 && f.power.main)
  for (const name of ['elevator', 'aileron']) {
    const at = s[`${name}_disengage`]
    when(`${name}_left`, at === 0)
    when(`${name}_right`, at === 2)
    when(name === 'elevator' ? 'caution_elev_diseng' : 'caution_ail_diseng', at !== 1)
  }
  // The caution panel, by the conditions a simulator's manual gives each light
  const { left, right } = measured(f, { ...own, testing: false, switches: { ...s, fuel_display: 1 } })
  HANDS.forEach((side, k) => {
    const engine = f.engines[k], l = side[0], turning = engine?.speed ?? 0
    when(`caution_${l}_eng_hot`, (engine?.heat ?? 0) > 880)
    when(`caution_${l}_eng_oil_press`, (engine?.oil ?? 0) * PSI < 27.5)
    when(`caution_${l}_hyd_press`, (f.hydraulics[k] ?? f.hydraulics[0] ?? 0) * 3000 < 1000)
    when(`caution_${l}_main_fuel_low`, (k ? right : left) < 500 * POUND)
    when(`caution_${l}_main_pump`, s[`pump_main_${side}`] === 0)
    when(`caution_${l}_wing_pump`, s[`pump_wing_${side}`] === 0)
    when(`caution_${l}_fuel_press`, s[`fuel_flow_${side}`] === 0 || turning < 0.1)
    when(`caution_${l}_gen`, turning < SPUN)
    when(`caution_${l}_conv`, !f.power.main)
  })
  when('caution_eng_start_cycle', own.starting.left !== null || own.starting.right !== null)
  when('caution_apu_gen', s.auxiliary_generator === 1 && f.auxiliary < 1)
  when('caution_anti_skid', f.gear > 0.99 && s.anti_skid === 0)
  when('caution_oxy_low', own.oxygen < 0.5 || s.oxygen_supply === 0)
  when('caution_seat_not_armed', s.ejection_arm === 0)
  when('caution_pitch_sas', s.pitch_damper_left === 0 || s.pitch_damper_right === 0)
  when('caution_yaw_sas', s.yaw_damper_left === 0 || s.yaw_damper_right === 0)
  when('caution_eac', s.attitude_control === 0)
  when('caution_laste', s.fire_control === 0)
  when('caution_cicu', s.interface_unit === 0)
  when('caution_nav', s.inertial_power === 0)
  when('caution_gcas', s.sensor_altimeter === 0)
  when('caution_inst_inv', s.inverter === 1)
  when('caution_gun_unsafe', f.grounded && f.armed && s.gun_arm !== 1)
  return on
}

// ---- the targeting pod ----
//
// Where it looks and what it holds is pod.ts's, shared; here is what this jet's
// switches, page and hands ask of it, as the simulator manual has them.

const SIGHTS = (litening as unknown as Record<string, Record<string, pods.Sight>>).a10c
const BESIDE: Record<number, number> = { 2: 3, 10: 9 } // the station that hides most from a pod on each
const DOWN = { ground: 0.15, air: 0.041 } // rad under the nose it looks until it is sent elsewhere: 150 mils and 41
const DRIFT = 30 // m a place followed may move by before the pod is sent after it again: less is only the frames falling between the steps of the world
const ASLEEP = pods.fresh()

const hung = (f: Flight) => f.loads.find((one) => one.fixture === 'litening' && !one.jammed && SIGHTS[one.station])
const fed = (f: Flight, own: Own) => f.power.main && own.switches.targeting_pod === 1 && hung(f) !== undefined
const powered = (f: Flight, own: Own, side: pages.Side) => f.power.main && own.switches[`display_${side}_power`] > 0
const showing = (f: Flight, own: Own, side: pages.Side) => powered(f, own, side) && pages.shown(own.displays[side]) === 'TGP'
// aimed is whether the hands' controls work the pod: its page has them, and it sees.
const aimed = (game: Game, f: Flight, own: Own) => own.displays.sensor !== null && showing(f, own, own.displays.sensor) && fed(f, own) && game.pod !== undefined && pods.looks(game.pod.state)

// stands is where the jet is in the pod's world, worked back from where the pod looks from.
function stands(f: Flight, view: pods.Sight, state: pods.Pod): Vector {
  const { eye } = state, off = pods.pivot(view, { position: { x: 0, y: 0, z: 0 }, ...f.body, laden: false, switch: 'on', shut: false, laser: 'safe', trigger: false })
  return { x: eye.x - off.x, y: eye.y - off.y, z: eye.z - off.z }
}

// pointing is the pod as its page shows it, null with none aboard. A game that has no
// pod of its own to look through leaves it on standby.
export function pointing(game: Pick<Game, 'pod'> | null, own: Own, f: Flight): pages.Pointed | null {
  const at = hung(f)
  if (!at) return null
  if (!game?.pod) return { state: { ...ASLEEP, power: fed(f, own) ? 'standby' : 'off' }, picture: null, place: null, near: false, share: 1 }
  const { state, picture: seen, ready, fix } = game.pod, view = SIGHTS[at.station], { wide, narrow } = view.fields[state.sensor], looks = pods.looks(state), spot = looks ? state.place : null
  const from = spot && stands(f, view, state), north = from ? from.z - spot.z : 0, east = from ? spot.x - from.x : 0, near = 5 * D
  return {
    state, picture: ready() && !state.masked ? seen : null, share: narrow / wide,
    place: spot && { north, east, latitude: f.position.latitude + north / EARTH / D, longitude: f.position.longitude + east / EARTH / D / Math.cos(f.position.latitude * D), altitude: fix(spot).elevation },
    near: looks && [-near, 0, near].some((x) => [-near, 0, near].some((y) => pods.hidden(view, laden(f, at), state.bearing + x, state.elevation + y))),
  }
}
const laden = (f: Flight, at: Load) => f.loads.some((one) => one.station === BESIDE[at.station] && (one.fixture !== '' || one.name !== ''))

// carrier is what the jet asks of its pod now, null with none aboard.
export function carrier(f: Flight, own: Own, arm: number): Carrier | null {
  const at = hung(f)
  if (!at) return null
  return {
    sight: SIGHTS[at.station], laden: laden(f, at), switch: !fed(f, own) ? 'off' : own.displays.pod.mode === 'standby' ? 'standby' : 'on', shut: f.grounded || f.gear > 0.02,
    laser: f.grounded ? 'safe' : ((['training', 'safe', 'armed'] as const)[arm] ?? 'safe'), trigger: own.aim.firing, shown: HANDS.some((side) => showing(f, own, side)),
  }
}

// follow is the pod's own part of a frame: its camera as the boat switch has it, its
// laser, and what it is to look at until it is slewed or given something to hold.
// pulled is the trigger, which is the laser's where it has nothing else to fire.
export function follow(game: Game, own: Own, f: Flight, pulled: boolean): void {
  const { aim, switches: s, displays } = own, look = displays.pod
  if (!game.pod) return
  const { state } = game.pod
  if (state.power === 'warming' && aim.ready) state.warmth = pods.WARM
  if (state.power !== 'off' || f.grounded) aim.ready = false
  if (s.throttle_boat !== aim.boat) pods.sense(state, s.throttle_boat === 1 ? 'television' : 'infrared', s.throttle_boat === 2 ? 'black' : 'white')
  aim.boat = s.throttle_boat

  const on = aim.squeezed || (pulled && (f.mode === 'navigation' || (f.mode === 'ground' && f.weapon?.name !== 'gun')))
  if (!pods.looks(state)) aim.firing = false
  else if (look.mode === 'ground' && look.latch) { if (on && !aim.pulled) aim.firing = !aim.firing }
  else aim.firing = on && (look.mode === 'ground' || look.live)
  aim.pulled = on

  const { forward, up } = f.body, down = look.mode === 'air' ? DOWN.air : DOWN.ground, place = aim.steered ? steered(game, own, f) : null
  pods.slave(state, place ? { place } : { toward: unit({ x: forward.x - up.x * down, y: forward.y - up.y * down, z: forward.z - up.z * down }) })
}

// steered is the place steered to in the pod's world: the game's, or a mark of the
// pilot's own, which only this cockpit knows.
function steered(game: Game, own: Own, f: Flight): Vector | null {
  const { state, steer, fix } = game.pod!, mark = own.marks.find((one) => one.number === own.mark), at = hung(f)
  if (!mark || !at) return steer()
  const from = stands(f, SIGHTS[at.station], state), { north, east } = placed(f, mark), place = { x: from.x + east, y: mark.altitude, z: from.z - north }
  place.y = 2 * mark.altitude - fix(place).elevation // the world's level falls away from the sea's
  const was = state.cue && 'place' in state.cue ? state.cue.place : null
  return was && Math.hypot(was.x - place.x, was.y - place.y, was.z - place.z) < DRIFT ? was : place
}

// send has the pod follow again: the place steered to, or the line down from the nose.
function send(game: Game, own: Own, to: boolean): void {
  own.aim.steered = to
  own.aim.resume = ''
  if (game.pod) pods.hold(game.pod.state, 'slave', game.pod.world)
}

// keep is the target management switch over the pod: forward takes the thing under the
// cross, or where there is none or one is held the area; aft leaves it on the place.
function keep(game: Game, own: Own, by: number): void {
  const { state, world } = game.pod!, air = own.displays.pod.mode === 'air', held = state.hold === 'point'
  own.aim.resume = ''
  if (by < 0) pods.hold(state, air ? 'rates' : 'place', world)
  else if ((held || !pods.hold(state, 'point', world)) && !air) pods.hold(state, 'area', world)
}

// slewed is the throttle's slew control over the pod: true where the pod had it. An
// area or a thing held is let go meanwhile, and taken up again after.
export function slewed(game: Game, own: Own, f: Flight | null, x: number, y: number): boolean {
  if (!game.pod || !f) return false
  const { state, world } = game.pod, { aim } = own, mine = aimed(game, f, own), moving = mine && (x !== 0 || y !== 0), free = own.displays.pod.mode === 'air' ? 'rates' : 'place'
  if (moving && (state.hold === 'area' || state.hold === 'point')) {
    aim.resume = state.hold
    pods.hold(state, free, world)
  }
  pods.slew(state, mine ? x : 0, mine ? y : 0)
  if (moving && state.hold === 'place') pods.hold(state, free, world)
  if (aim.resume && !moving) {
    if (!pods.hold(state, aim.resume, world) && free === 'place') pods.hold(state, 'area', world)
    aim.resume = ''
  }
  return mine
}

// HATS is the push of a hat that each of the game's keys for a radar's makes here.
const HATS: Partial<Record<string, readonly [string, number]>> = {
  'sensor.left': ['coolie_lateral', -1], 'sensor.right': ['coolie_lateral', 1], 'sensor.forward': ['coolie_vertical', 1], 'sensor.aft': ['coolie_vertical', -1],
  acquire: ['target_management_vertical', 1], 'tdc.designate': ['target_management_vertical', 1], 'radar.undesignate': ['target_management_vertical', -1],
  'range.up': ['display_management_vertical', -1], 'range.down': ['display_management_vertical', 1],
}
// keyed is one of those keys, true where the cockpit had it: the coolie always, the
// others where they work the pod, and the range keys the map's too.
export function keyed(game: Game, own: Own, f: Flight | null, wires: Record<string, Wire>, action: string): boolean {
  const { sensor } = own.displays, pushed = HATS[action]
  if (!f || !pushed) return false
  const [name, by] = pushed
  const map = name === 'display_management_vertical' && sensor !== null && powered(f, own, sensor) && pages.shown(own.displays[sensor]) === 'TAD'
  if (!name.startsWith('coolie') && !map && !aimed(game, f, own)) return false
  wires[name].set!(by)
  return true
}

// order is what a button of the pod's page asks of the pod.
function order(game: Game, own: Own, ask: string): void {
  const look = own.displays.pod, { state } = game.pod!
  if (ask === 'more' || ask === 'less') {
    const which = look.knob === 'LVL' ? 'level' : 'gain'
    state[which] = clamp((Math.round((state[which] ?? MIDDLE) * pages.STEPS) + (ask === 'more' ? 1 : -1)) / pages.STEPS)
  } else if (ask === 'automatic') state.gain = state.level = state.gain === null ? MIDDLE : null
  else {
    look.mode = ask as pages.Looking['mode']
    if (ask !== 'standby') send(game, own, false)
  }
}
const MIDDLE = 4 / pages.STEPS // the step nearest neither way

// ---- controls ----

// change goes from one mode to another by the game's own two keys.
export function change(game: Game, own: Own, f: Flight, to: hud.Mode): void {
  own.air = to === 'AIR'
  if (to === 'CCIP' || to === 'CCRP') {
    own.delivery = to
    if (f.mode !== 'ground') game.act('mode.ground')
  } else if (to === 'GUNS') game.select('gun')
  else if (to === 'AIR') game.select(f.loads.find((one) => use(one) === 'air')?.name ?? 'gun')
  else if (f.mode === 'ground') game.act('mode.ground')
  else if (f.mode !== 'navigation') game.act('mode.air')
}

// ORDER is the way round the master mode's button goes; without anything to drop it
// leaves out the two for bombs, which the game has not then either.
const ORDER: readonly hud.Mode[] = ['NAV', 'GUNS', 'CCIP', 'CCRP']
export function after(f: Flight, own: Own): hud.Mode {
  const list = f.loads.some(against) ? ORDER : ORDER.slice(0, 2)
  return list[(list.indexOf(mode(f, own)) + 1) % list.length]
}

// perform does what a key of the displays asks of the jet, and says whether it could.
export function perform(game: Game, own: Own, f: Flight, ask: string): boolean {
  const [what, value = ''] = ask.split(' ')
  if (what === 'station') {
    const load = f.loads.find((one) => one.station === Number(value))
    if (!load || !use(load)) return false
    game.select(load.name)
  } else if (what === 'jettison') game.act('jettison.tanks') // its page drops the tanks and no weapon
  else if (what === 'steer') {
    if (own.marks.some((one) => one.number === Number(value))) {
      own.mark = Number(value)
      own.switches.steer_source = 1
      return true
    }
    if (!f.route.some((one) => one.number === Number(value))) return false
    own.mark = null
    if (own.switches.steer_source === 1) own.switches.steer_source = 2
    game.steer(Number(value))
  } else if (what === 'mark') {
    const { latitude, longitude } = f.position
    return remember(own, { latitude, longitude, altitude: game.ground(latitude, longitude) ?? 0 })
  } else if (what === 'pod' && game.pod) order(game, own, value)
  else if (what === 'code' && game.pod) game.pod.state.laser.code = Number(value)
  else return false
  return true
}

// remember marks a place, unless all the letters are taken.
function remember(own: Own, { latitude, longitude, altitude }: { latitude: number; longitude: number; altitude: number }): boolean {
  const number = 51 + (own.marks.length ? own.marks[own.marks.length - 1].number - 50 : 0)
  if (number > 75) return false
  own.marks.push({ number, name: `MARK ${String.fromCharCode(65 + number - 51)}`, latitude, longitude, altitude })
  return true
}

// step goes to the next steerpoint of the list the panel's knob names, or the last.
export function step(game: Game, own: Own, f: Flight, by: number): void {
  const marks = own.switches.steer_source === 1 && own.marks.length > 0, list = marks ? own.marks : f.route
  if (!list.length) return
  const at = list.findIndex((one) => one.number === steering(f, own)?.number)
  perform(game, own, f, `steer ${list[(Math.max(at, by > 0 ? -1 : 0) + by + list.length) % list.length].number}`)
}

const clamp = (value: number) => Math.max(0, Math.min(1, value))
const SHEETS = ['POSITION', 'STEER', 'WAYPOINT'] as const // the panel's page knob, past OTHER
const PADS: Record<string, string> = { 1: 'ABC', 2: 'DEF', 3: 'GHI', 4: 'JKL', 5: 'MNO', 6: 'PQR', 7: 'STU', 8: 'VWX', 9: 'YZ' }

// turned is a frequency with one of its digits a step on or back, which carries no
// other with it, as the sets' knobs do; place is what the digit counts, kHz.
export function stepped(frequency: number, place: number, by: number, positions = 10): number {
  const whole = Math.round(frequency * 1000), digit = Math.floor(whole / place) % positions
  return (whole + ((((digit + by) % positions) + positions) % positions - digit) * place) / 1000
}

// wired ties the switches to the game. A lever runs from its lowest position, or its
// leftmost, a knob clockwise. now gives the last frame's state.
export function wired(game: Game, own: Own, now: () => Flight | null): Record<string, Wire> {
  const w: Record<string, Wire> = {}, theirs = game.wires, s = own.switches
  const held = (name: string): Wire => ({ read: () => s[name], set: (v) => void (s[name] = v) })
  for (const name of Object.keys(s)) w[name] = held(name)

  // same is a knob or a button the game has; tied a switch whose every position is one
  // of the game's, several of them perhaps the same, so it stays where it was put.
  const same = (name: string, other: string) => {
    if (theirs[other]) w[name] = theirs[other]
  }
  const tied = (name: string, other: string, order: readonly number[]) => {
    const wire = theirs[other]
    if (!wire?.read || !wire.set) return
    const { read, set } = wire
    w[name] = {
      read: () => {
        const at = read(), off = (v: number) => Math.abs(order[v] - at)
        if (!(off(s[name]) < 0.01)) s[name] = order.reduce((best, _, v) => (off(v) < off(best) ? v : best), 0)
        return s[name]
      },
      set: (v) => {
        s[name] = v
        set(order[v])
      },
    }
  }
  const push = (name: string, press: (f: Flight) => void) => void (w[name] = { press: () => { const f = now(); if (f) press(f) } })
  const button = (name: string, other: string) => void (w[name] = { press: () => (theirs[other]?.press ?? theirs[other]?.pull)?.() })
  // rocker is a control sprung to its middle, which works as it is moved off it
  const rocker = (name: string, work: (f: Flight, by: number) => void) => void (w[name] = { set: (v) => { const f = now(); if (f && v) work(f, v) } })
  // hat is one of those that a key of the game's pushes too: it is seen to move for either
  const FLICK = 0.15 // s
  const hat = (name: string, work: (f: Flight, by: number) => void, read = () => 0) =>
    void (w[name] = {
      read: () => { const f = now(), last = own.flicked; return f && last?.name === name && f.time - last.at < FLICK ? last.by : read() },
      set: (v) => { const f = now(); if (f && v) { own.flicked = { name, by: v, at: f.time }; work(f, v) } },
    })
  const shows = (name: string, read: (f: Flight) => number) => void (w[name] = { read: () => { const f = now(); return f ? read(f) : 0 } })
  const endless = (name: string, act: (f: Flight, by: number) => void) => void (w[name] = { act: (by) => { const f = now(); if (f) act(f, by) } })
  const other = (name: string) => theirs[name]?.read?.() ?? 0

  // the hands and feet
  shows('stick_pitch', (f) => f.stick.aft)
  shows('stick_roll', (f) => f.stick.right)
  HANDS.forEach((side, k) => shows(`throttle_${side}`, (f) => Math.max(-0.1, Math.min(1, f.throttles[k] ?? 0))))
  for (const name of ['pedal_left', 'pedal_right']) shows(name, (f) => f.stick.yaw)
  shows('canopy', (f) => f.drive('canopy'))
  for (const [name, one] of [['weapon_release', 'stick_release'], ['seat_bucket', 'seat_bucket'], ['slew_lateral', 'throttle_designator_lateral'], ['slew_vertical', 'throttle_designator_longitudinal'], ['trim_lateral', 'stick_trim_lateral'], ['throttle_speedbrake', 'throttle_speedbrake'], ['flaps', 'flap'], ['yaw_trim', 'trim_rudder'], ['ejection_arm', 'seat_safety'], ['eject_left', 'seat_ejection'], ['eject_right', 'seat_ejection']]) same(name, one)
  w.seat_adjust = { read: () => 1 + Math.sign(other('seat_height')), act: (way) => theirs.seat_height?.act?.(way) } // down, hold, up
  w.trigger = { read: () => 2 * other('stick_trigger') } // through its first stop to its second
  w.trim_vertical = { read: () => -other('stick_trim_longitudinal') } // forward is +1 here and -1 there
  w.nosewheel_steering = { read: () => Math.max(other('stick_paddle'), own.aim.squeezed ? 1 : 0), press: () => void (own.aim.squeezed = true), release: () => void (own.aim.squeezed = false) } // steers on the ground, and in the air fires the laser
  hat('target_management_vertical', (f, by) => { if (aimed(game, f, own)) keep(game, own, by) }, () => other('throttle_designator_press') - other('stick_undesignate'))
  hat('target_management_lateral', (f, by) => { // right, a mark at the place under the pod's cross
    const place = by > 0 && aimed(game, f, own) && pods.mark(game.pod!.state) ? pointing(game, own, f)?.place : null
    if (place) remember(own, place)
  })
  w.throttle_china = { // forward changes the pod's field, and held either way sends it to the place steered to
    read: () => own.aim.china?.way ?? 0,
    press: (way = 1) => { const f = now(); own.aim.china = f && { way, at: f.time } },
    release: () => {
      const f = now(), { china } = own.aim
      own.aim.china = null
      if (!f || !china || !game.pod) return
      if (f.time - china.at > 0.5) { if (own.displays.pod.mode === 'ground') send(game, own, true) }
      else if (china.way > 0 && aimed(game, f, own)) pods.field(game.pod.state, !game.pod.state.narrow)
    },
  }
  w.countermeasures_vertical = { read: () => 1 - (theirs.throttle_dispense?.read?.() ?? 1) } // forward, none, aft
  w.master_mode = {
    press: () => void (own.pressed = now()?.time ?? null),
    release: () => {
      const f = now(), since = own.pressed
      own.pressed = null
      if (f && since !== null) change(game, own, f, f.time - since > 0.5 ? 'AIR' : after(f, own))
    },
  }
  hat('coolie_vertical', (_, by) => { // to the head-up display; the two displays' pages change over
    const d = own.displays
    if (by > 0) d.sensor = null
    else [d.left, d.right] = [d.right, d.left]
  })
  hat('coolie_lateral', (_, by) => { // to that display, and on it already, to its next page
    const side = by < 0 ? 'left' : 'right', d = own.displays
    if (d.sensor === side) d[side].chosen = (d[side].chosen + 1) % 4
    d.sensor = side
  })
  const weapons = (f: Flight) => [...new Set(f.loads.filter(against).map((one) => one.name))]
  const cycle = (f: Flight, by: number) => { // the weapon chosen against the ground
    const list = weapons(f), at = list.indexOf(f.weapon?.name ?? '')
    if (list.length) game.select(list[(Math.max(at, by > 0 ? -1 : 0) + by + list.length) % list.length])
  }
  hat('display_management_vertical', (f, by) => {
    const d = own.displays
    if (d.sensor === null) step(game, own, f, by)
    else if (aimed(game, f, own)) pods.zoom(game.pod!.state, 1 + ((pages.magnified(game.pod!.state) + by) * (pods.ZOOM - 1)) / pages.ZOOMS)
    else if (pages.shown(d[d.sensor]) === 'TAD') pages.zoom(d, by)
  })
  hat('display_management_lateral', (f, by) => {
    const look = own.displays.pod
    if (own.displays.sensor === null) cycle(f, by)
    else if (by > 0 && look.mode === 'ground' && aimed(game, f, own)) look.beam = pages.cycled(pages.BEAMS, look.beam)
  })

  // the autopilot
  for (const name of ['autopilot_engage', 'throttle_button']) push(name, (f) => hold(game, own, f))
  for (const name of ['attitude_control', 'pitch_damper_left', 'pitch_damper_right', 'yaw_damper_left', 'yaw_damper_right'])
    w[name] = { read: () => s[name], set: (v) => { s[name] = v; if (!v && now()?.autopilot.on) game.hold('') } }

  // the instrument panel's lower half
  if (theirs.master_arm) w.master_arm = { // TRAIN, SAFE, ARM
    read: () => (other('master_arm') === 0 ? 2 : own.training ? 0 : 1),
    set: (v) => {
      own.training = v === 0
      theirs.master_arm.set?.(v === 2 ? 0 : 1)
    },
  }
  tied('laser_arm', 'sensor_laser', [1, 1, 0]) // TRAIN, SAFE, ARM
  tied('display_night', 'symbology_mode', [1, 0]) // NIGHT, DAY
  if (theirs.gear_handle) w.gear = ordered(theirs.gear_handle, [1, 0]) // down, up
  tied('anti_skid', 'brake_skid', [1, 0])
  tied('landing_light', 'lights_landing', [0, 1, 0]) // TAXI, OFF, LAND
  button('gear_silence', 'gear_silence')
  button('emergency_jettison', 'jettison_emergency')
  button('master_caution', 'master_caution')
  w.lamp_test = { press: () => theirs.lights_test?.set?.(0) }
  endless('heading_set', (_, by) => game.act(by > 0 ? 'heading.right' : 'heading.left'))
  endless('course_set', (_, by) => game.act(by > 0 ? 'course.right' : 'course.left'))
  endless('accelerometer_reset', () => game.clear())
  if (theirs.standby_altimeter_set?.act) w.altimeter_pressure = { act: theirs.standby_altimeter_set.act }
  w.altimeter_mode = { read: () => s.altimeter_mode, set: (v) => { s.altimeter_mode = v; if (v !== 1) own.pneumatic = v === 2 } } // ELECT, sprung to the middle, PNEU
  w.fire_test = { press: () => void (own.detecting = true), release: () => void (own.detecting = false) }
  w.fuel_test = { press: () => void (own.testing = true), release: () => void (own.testing = false) }
  for (const side of HANDS) { const wire = theirs[`fire_${side}`]; if (wire?.press) w[`fire_${side}`] = { read: wire.read, set: (v) => { if (v !== (wire.read?.() ?? 0)) wire.press!() } } }
  rocker('fire_extinguisher', () => theirs.extinguisher?.press?.())
  if (theirs.canopy_jettison) w.canopy_jettison = { read: theirs.canopy_jettison.read, set: (v) => { if (v) (theirs.canopy_jettison.pull ?? theirs.canopy_jettison.press)?.() } }
  w.gear_auxiliary = { read: () => s.gear_auxiliary, set: (v) => { s.gear_auxiliary = v; if (v) game.act('gear.emergency') } }
  same('brake_emergency', 'brake_handle')
  button('threat_separate', 'threat_offset')
  tied('dispenser_mode', 'dispenser_mode', [2, 2, 1, 1, 1]) // OFF, STBY, MAN, SEMI, AUTO
  tied('dispenser_jammer', 'jammer_mode', [0, 3, 3])
  push('dispenser_next', () => void (own.program = (own.program + 1) % PROGRAMS.length))
  push('clock_control', (f) => void (own.watch = own.watch === null ? f.time : null))
  for (const [name, source] of [['navigate_steerpoint', 'steerpoint'], ['navigate_beacon', 'beacon'], ['navigate_landing', 'landing']] as const) push(name, () => void (own.source = source))

  // the consoles
  tied('battery', 'battery', [1, 0])
  for (const side of HANDS) tied(`generator_${side}`, `generator_${side}`, [1, 0])
  tied('auxiliary_power', 'auxiliary_power', [1, 0])
  tied('external_wing', 'fuel_external_wing', [2, 1]) // off stops the wing tanks' fuel, on lets it come
  tied('external_body', 'fuel_external_centre', [2, 1])
  tied('inertial_power', 'sensor_inertial', [0, 3])
  tied('bleed_air', 'bleed_air', [0, 2])
  if (theirs.fuel_probe) w.receiver_door = ordered(theirs.fuel_probe, [1, 0]) // CLOSE, OPEN
  if (theirs.canopy_switch) w.canopy_switch = ordered(theirs.canopy_switch, [2, 1, 0]) // CLOSE, hold, OPEN
  for (const name of ['antenna_radio', 'antenna_identification']) if (theirs[name]) w[name] = ordered(theirs[name], [2, 1, 0]) // LOWER, both, UPPER
  tied('position_lights', 'lights_position', [1, 0, 1]) // STEADY, OFF, FLASH
  tied('collision_lights', 'lights_strobe', [1, 0])
  for (const [name, one] of [['formation_lights', 'lights_formation'], ['flight_light', 'lights_instrument'], ['console_light', 'lights_console'], ['flood_light', 'lights_flood'], ['intercom_amplitude', 'upfront_volume_1'], ['ultra_volume', 'upfront_volume_2'], ['intercom_missile', 'volume_weapon'], ['intercom_tacan', 'volume_navigation'], ['intercom_volume', 'volume_warning']]) same(name, one)
  w.signal_lights = { read: () => s.signal_lights, set: (v) => { s.signal_lights = v; theirs.lights_warning?.set?.(v ? 1 : 0.35) } } // DIM, BRT
  w.takeoff_trim = { press: () => { own.trimmed = true; theirs.trim_takeoff?.press?.() } }
  w.identify_position = { read: () => s.identify_position, set: (v) => { s.identify_position = v; if (v === 2) theirs.upfront_identify?.press?.() } }
  w.brake_retract = { read: () => s.brake_retract, set: (v) => { s.brake_retract = v; if (v) theirs.throttle_speedbrake?.set?.(0) } }
  w.flap_retract = { read: () => s.flap_retract, set: (v) => { s.flap_retract = v; if (v) theirs.flap?.set?.(0) } }
  ;['thousands', 'hundreds', 'tens', 'units'].forEach((name, k) => { // the transponder's code, a wheel a digit
    const read = () => Number(now()?.code[k] ?? 0)
    w[`identify_third_${name}`] = { read: () => read() / 7, set: (v) => { const f = now(); if (f) game.enter('code', Number([...f.code.padStart(4, '0')].map((digit, j) => (j === k ? Math.round(clamp(v) * 7) : digit)).join(''))) } }
  })

  // the radios' knobs, each a digit
  const sets = { first: 'radio_one', second: 'radio_two' } as const
  const tuned = (which: 'first' | 'second') => own.dialled[which] ?? (Number(now()?.radios[which === 'first' ? 0 : 1]) || (which === 'first' ? 135.1 : 305))
  const tune = (which: 'first' | 'second', value: number) => void (own.dialled[which] = game.enter(sets[which], value) ? null : value)
  for (const [name, place, positions] of [['hundreds', 100000, 4], ['tens', 10000, 10], ['units', 1000, 10], ['tenths', 100, 10]] as const) endless(`multiband_${name}`, (_, by) => tune('first', stepped(tuned('first'), place, by, positions)))
  for (const [name, place] of [['tens', 10000], ['units', 1000], ['tenths', 100]] as const) endless(`ultra_${name}`, (_, by) => tune('second', stepped(tuned('second'), place, by)))
  endless('ultra_fractions', (_, by) => tune('second', stepped(tuned('second'), 25, by, 4)))
  w.ultra_hundreds = { read: () => (tuned('second') >= 300 ? 1 : 0), set: (v) => tune('second', (tuned('second') % 100) + 200 + 100 * v) }
  // the game turns its set on as a channel is entered, so with the mode at OFF, where the
  // jet starts, a channel only waits on the dial for the switch to leave it
  const channel = (value: number) => { if (value >= 1 && value <= 126 && (!s.beacon_mode || game.enter('beacon', value))) own.beacon = value }
  w.beacon_mode = { read: () => s.beacon_mode, set: (v) => { if (v && !s.beacon_mode) game.enter('beacon', own.beacon); s.beacon_mode = v } }
  endless('beacon_units', (_, by) => channel(own.beacon - (own.beacon % 10) + (((own.beacon % 10) + by + 10) % 10)))
  endless('beacon_tens', (_, by) => channel(own.beacon + 10 * by))
  endless('landing_frequency', (_, by) => { const value = Math.max(1, Math.min(20, own.landing + by)); if (game.enter('landing', value)) own.landing = value })

  // the displays' keys, the control display unit's and the up-front panel's
  const state = (f: Flight) => picture(f, own, null, pointing(game, own, f))
  const strike = (f: Flight, key: string) => {
    const ask = pages.strike(own.displays, state(f), key)
    if (ask && !perform(game, own, f, ask)) own.displays.unit.wrong = true
  }
  for (const side of ['left', 'right'] as const) {
    for (const edge of ['top', 'right', 'bottom', 'left'] as const)
      for (let number = 1; number <= 5; number++)
        push(`display_${side}_${edge}_${number}`, (f) => {
          if (!powered(f, own, side)) return
          const ask = pages.press(own.displays, state(f), side, edge, number)
          if (ask) perform(game, own, f, ask)
        })
    rocker(`display_${side}_bright`, (_, by) => void (own.bright[side] = clamp(own.bright[side] + by * 0.1)))
  }
  const unit_on = (f: Flight) => f.power.main && s.unit_power === 1
  for (const key of [...'0123456789abcdefghijklmnopqrstuvwxyz', 'spc', 'slash', 'clr', 'bck', 'prev', 'sys', 'nav', 'wp', 'oset', 'fpm', 'mk', ...[1, 2, 3, 4].flatMap((n) => [`line_left_${n}`, `line_right_${n}`])]) push(`unit_${key}`, (f) => unit_on(f) && strike(f, key))
  push('unit_brighter', () => void (own.lit = clamp(own.lit + 0.1)))
  push('unit_dimmer', () => void (own.lit = clamp(own.lit - 0.1)))
  w.unit_page = { read: () => s.unit_page, set: (v) => { s.unit_page = v; if (v) pages.turn(own.displays.unit, SHEETS[v - 1]) } } // OTHER, POSITION, STEER, WAYPT
  w.steer_source = { // FLT PLAN, MARK, MISSION
    read: () => s.steer_source,
    set: (v) => {
      s.steer_source = v
      own.mark = v === 1 ? (own.marks[own.marks.length - 1]?.number ?? null) : null
    },
  }
  rocker('up_front_steer', (f, by) => step(game, own, f, by))
  w.steer_step = { read: () => s.steer_step, set: (v) => { const f = now(); s.steer_step = v; if (f && v !== 1) step(game, own, f, v - 1) } }
  rocker('up_front_select', (f, by) => { if (f.mode === 'gun') own.sight = (own.sight + by + hud.SIGHTS) % hud.SIGHTS; else cycle(f, by) })
  rocker('up_front_page', (f, by) => strike(f, by > 0 ? 'more' : 'less'))
  rocker('up_front_depress', (_, by) => void (own.depression = Math.max(-300, Math.min(10, (own.depression ?? 0) - by))))
  if (theirs.symbology_brightness?.set) rocker('up_front_intensity', (_, by) => theirs.symbology_brightness.set!(clamp((theirs.symbology_brightness.read?.() ?? 1) + by * 0.1)))

  const u = own.displays.unit
  const typed = () => { const value = Number(u.typed); return u.typed && Number.isFinite(value) ? value : null }
  const taken = (could: boolean) => { u.wrong = !could; if (could) u.typed = '' }
  // SECOND is each key's other work, after FUNC
  const SECOND: Record<string, (f: Flight) => void> = {
    1: (f) => strike(f, 'sys'), 2: (f) => strike(f, 'nav'), 3: (f) => strike(f, 'wp'), 4: (f) => strike(f, 'oset'), 5: (f) => strike(f, 'fpm'), 6: (f) => strike(f, 'prev'),
    7: () => w.steer_source.set!(0), 8: () => w.steer_source.set!(1), 9: () => w.steer_source.set!(2), hack: () => w.unit_page.set!(1), 0: () => w.unit_page.set!(2), space: () => w.unit_page.set!(3),
  }
  const panel = (key: string, work: (f: Flight) => void) => push(`up_front_${key}`, (f) => {
    if (!f.power.main) return
    if (!own.shifted) return work(f)
    own.shifted = false
    SECOND[key]?.(f)
  })
  for (const digit of '0123456789') panel(digit, (f) => {
    const letters = own.lettered && PADS[digit], last = own.struck
    if (!letters) return strike(f, digit)
    const again = last?.key === digit && f.time - last.at < 1, letter = again ? (last.letter + 1) % letters.length : 0
    if (again) strike(f, 'bck')
    strike(f, letters[letter].toLowerCase())
    own.struck = { key: digit, at: f.time, letter }
  })
  panel('space', (f) => strike(f, 'spc'))
  panel('clear', (f) => { strike(f, 'clr'); own.depression = null })
  panel('mark', (f) => strike(f, 'mk'))
  panel('hack', (f) => {
    const value = typed()
    if (value !== null) taken(value % 100 < 60 && value < 10000)
    if (value !== null && !u.wrong) own.count = Math.floor(value / 100) * 60 + (value % 100)
    own.until = own.until === null || value !== null ? f.time + own.count : null
  })
  push('up_front_letter', () => void (own.lettered = !own.lettered))
  push('up_front_function', () => void (own.shifted = !own.shifted))
  panel('alert', () => { const value = typed(); if (value !== null) taken(game.enter('floor', value * FOOT)) })
  panel('enter', (f) => { const value = typed(); if (value !== null) taken(perform(game, own, f, `steer ${value}`)) })
  // A frequency is typed without its point: 305 or 305000
  const megahertz = (value: number) => { while (value >= 1000) value /= 10; return Math.round(value * 1000) / 1000 }
  for (const [name, which] of [['com', 'first'], ['com_2', 'second'], ['com_3', 'third']] as const) panel(name, () => {
    const value = typed()
    if (value === null) return
    const frequency = megahertz(value)
    if (which === 'third') {
      const could = frequency >= 30 && frequency < 88
      if (could) own.dialled.third = frequency
      return taken(could)
    }
    const could = game.enter(sets[which], frequency)
    if (could) own.dialled[which] = null
    taken(could)
  })
  return w
}

// ---- the whole ----

const SLOW = new Set<dials.Dial>(['auxiliary_speed', 'auxiliary_temperature', 'cabin_altitude', 'fuel', 'hydraulic_left', 'hydraulic_right', 'oxygen_pressure', 'oxygen_quantity', 'oil_left', 'oil_right', 'flaps'])
const RADIOS: readonly pages.Window[] = ['radio_repeater', 'radio_multiband', 'radio_ultra', 'radio_very', 'beacon', 'landing_system']

export function start(game: Game, points: Points): Station {
  const own = kept(points)
  let last: Flight | null = null, frame = 0
  // once keeps what a frame's state came to, for the several faces that read it.
  const once = <T>(make: (f: Flight, own: Own) => T) => {
    let at = -1, value: T
    return (f: Flight): T => {
      if (at !== frame) [at, value] = [frame, make(f, own)]
      return value
    }
  }
  const target = once((f) => pointing(game, own, f)), screen = once((f) => picture(f, own, heights(game, f), target(f))), dial = once(needles), wires = wired(game, own, () => last), s = own.switches
  const knob = (name: string) => clamp(wires[name]?.read?.() ?? 1)
  const { display, control_display, threat_scope, clock } = pages.SIZE
  const window = (name: pages.Window, bright: (f: Flight) => number, every = 0.2): Face => ({ glass: name, ...pages.SIZE[name], every, bright: (f) => (f.power.main ? bright(f) : 0), draw: (on, f) => pages.show(on, name, own.displays, screen(f)) })
  const DIM = 0.35 // of its light, a display's knob at NT
  const faces: Face[] = [
    ...(['left', 'right'] as const).map((side): Face => ({ glass: `display_${side}`, ...display, every: 0.05, bright: (f) => (f.power.main ? own.bright[side] * [0, DIM, 1][s[`display_${side}_power`]] : 0), draw: (on, f) => pages.draw(on, side, own.displays, screen(f)) })),
    { ...window('control_display', () => (s.unit_power ? own.lit : 0), 0.1), ...control_display },
    { ...window('threat_scope', () => (s.dispenser_receiver ? knob('threat_intensity') : 0), 0.05), ...threat_scope },
    { ...window('clock', () => 1), ...clock },
    ...(['dispenser_program', 'dispenser_status', 'jammer_status', 'warning_status'] as const).map((name) => window(name, () => (s.dispenser_mode ? 1 : 0))),
    ...RADIOS.map((name) => window(name, () => (name === 'radio_repeater' ? knob('repeater_brightness') : 1))),
    ...dials.DIALS.map((name): Face => ({ glass: name, width: dials.ROUND, height: dials.ROUND, round: true, reflective: true, every: SLOW.has(name) ? 0.25 : 0.04, draw: (on, f) => dials.draw(on, name, dial(f)) })),
    ...(Object.keys(dials.SIZE) as dials.Window[]).map((name): Face => ({ glass: name, ...dials.SIZE[name], reflective: true, every: 0.04, draw: (on, f) => dials.show(on, name, dial(f)) })),
  ]
  return {
    wires,
    faces,
    symbols: { field: hud.FIELD, legible: hud.LEGIBLE, draw: (on, f, scale) => { if (working(f, own)) hud.draw(on, glass(f, own, heights(game, f), target(f)), f.body, scale) } },
    visor: { field: helmet.FIELD, bright: (f) => ((s.helmet_sight === 0 || (s.helmet_sight === 2 && f.power.main)) && !(working(f, own) && hud.near(f.body, f.head.forward, helmet.REACH)) ? 1 : 0), draw: (on, f) => helmet.draw(on, sight(f, own), f.head) }, // BAT, OFF, ON; dark through the head-up display, a guess, where the two would lie over each other
    safe: () => s.gun_arm === 1,
    lamps: (f) => lit(f, own, wires.gear?.read ? wires.gear.read() === 0 : f.gear > 0.5, Object.keys(points.cockpit.lamps ?? {})),
    step: (f, seconds) => {
      last = f
      frame++
      pass(f, own, seconds)
      tend(game, own, f)
      follow(game, own, f, (game.wires.stick_trigger?.read?.() ?? 0) > 0)
    },
    pod: () => (last ? carrier(last, own, wires.laser_arm?.read?.() ?? s.laser_arm) : null),
    key: (action) => keyed(game, own, last, wires, action),
    slew: (x, y) => slewed(game, own, last, x, y),
  }
}

const documents = import.meta.glob<Points>('../assets/a10c-cockpit{,-new}.json', { import: 'default', eager: true })
const document = (documents['../assets/a10c-cockpit.json'] ?? documents['../assets/a10c-cockpit-new.json']) as Points | undefined
const model = shape('a10c-cockpit')
// cockpit is null until tools/a10 has built it.
export const cockpit: Cockpit | null = document && model ? { model, points: document, languages: ['english'], start: (game) => start(game, document) } : null
