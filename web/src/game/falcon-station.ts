// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-16C's cockpit at work (claude/plans/air-f16.md, Displays), one for both
// versions: what the game tells every cockpit (station.ts) put into what this one's
// head-up display, screens and dials read, its switches tied to the game's, and
// which lamps are lit. The jet's own units stay in the drawings; all is metric here.
//
// Guessed, since no source open to us says: how the fuel lies in the tanks, how
// long the oxygen and the emergency unit's fuel last, the angles the approach
// lights change at, what makes the stores' and the cabin's cautions light, and
// which way the engine's and the seat's switches run.
import { CLASS } from './airframes'
import type { Points } from './cockpit'
import { built, sight } from './falcon'
import * as dials from './falcon-dials'
import * as hud from './falcon-hud'
import * as pages from './falcon-screens'
import * as pods from './pod'
import { ordered, type Carrier, type Caution, type Cockpit, type Face, type Flight, type Game, type Load, type Scan, type Station, type Wire } from './station'

const D = Math.PI / 180, FOOT = 0.3048, FEET = 1 / FOOT, MILES = 1 / 1852
const POUND = 0.45359237, PSI = 1 / 6.894757

// ---- words ----

// NAMES are the store codes as the jet's displays write them.
const NAMES: Record<string, string> = { '9m': 'A-9M', '9x': 'A-9X', '120c': '120C', tank: 'TK370', belly: 'TK300', gbu10: 'GB10', gbu12: 'GB12', gbu31: 'GB31', gbu38: 'GB38', cbu87: 'CB87', cbu105: 'CB105', agm65g: 'AG65G', agm88: pages.HARM }
const named = (code: string) => NAMES[code] ?? code.toUpperCase()
const RAILS: Record<string, string> = { rail: 'MRL', launcher: 'LAU118', lau117: 'LAU117', ter9a: 'TER' }
const RACK = 'MAU' // the pylon's own, written over a bomb (guessed)
// use is what a store is let go at: '' for a tank and an empty station.
const use = (one: Load): pages.Store['use'] => (one.count === 0 || !CLASS[one.name] ? '' : CLASS[one.name] === 'ground' ? 'ground' : CLASS[one.name] === 'heater' || CLASS[one.name] === 'radar' ? 'air' : '')
export const SCANNED: Record<Scan, pages.State['radar']['mode']> = { search: 'RWS', track: 'TWS', single: 'STT', close: 'ACM', ground: 'GM' }
const MODES: Record<Flight['mode'], pages.State['mode']> = { navigation: 'NAV', missile: 'MSL', gun: 'GUN', ground: 'AG' }

// LAMPS is the lamp each of the game's cautions lights. One engine is the port one.
export const LAMPS: Partial<Record<Caution, string>> = {
  engine_fire_left: 'engine_fire', engine_fire_right: 'engine_fire', fuel_fire: 'caution_overheat', flameout_left: 'engine', flameout_right: 'engine',
  engine_left: 'caution_engine_fault', engine_right: 'caution_engine_fault', generator_left: 'caution_elec_sys', generator_right: 'caution_elec_sys', generators: 'caution_elec_sys',
  battery: 'electrics_battery', bleed_left: 'caution_equip_hot', bleed_right: 'caution_equip_hot', flight_controls: 'flight_control', mechanical: 'backup', canopy: 'canopy',
  antiskid: 'caution_anti_skid', seat: 'caution_seat_not_armed', computer_one: 'caution_avionics_fault', computer_two: 'caution_avionics_fault', inertial: 'caution_avionics_fault',
  position: 'caution_avionics_fault', satellite: 'caution_avionics_fault', helmet: 'caution_avionics_fault', identification: 'caution_iff', countermeasures: 'dispenser_fail',
}
// SILENT are those it has no lamp for: they show elsewhere, or the jet lacks the thing.
export const SILENT: readonly Caution[] = [
  'accumulator_auxiliary', 'accumulator_brake', 'fuel_low', 'fuel_bingo', 'fuel_home', 'fuel_leak', 'structure', 'gear_nose', 'gear_left', 'gear_right', 'wing_unlocked', 'probe', 'brake_parking', 'autopilot', 'lift',
]

// ---- what the cockpit keeps itself ----

export interface Own {
  displays: pages.Displays
  switches: Record<string, number> // where each stands that the game does not hold
  simulate: boolean // the master arm at SIMULATE, which the game sees as safe
  light: Record<pages.Side, pages.Light> // what the rockers at each display's corners have set
  oxygen: number // l
  emergency: number // share of the emergency unit's fuel
  running: boolean // that unit is
  boom: { held: number; weighed: number; flowed: number; latched: boolean; parted: number } // a tanker's, by the fuel it gives: what was aboard, kg, and when that was read, when fuel last came in, and when the boom let go, s of the game
  emitter: string // the one chosen on the targeting system's page or HARM's
  asked: number // when the autopilot was last asked for something, s of the game
  spun: number // when the starter's crank is next tried
  cautioned: Set<string> // the caution lights lit last
  alert: boolean // MASTER CAUTION, lit for one of them
  sniper: Sniper
  ranging: boolean // the game's range is being stepped for the radar's page, whatever the hands' controls work
}
// Sniper is what this jet keeps of its targeting pod beside the pod's own state
// (pod.ts), which the game steps: null where it has none to give.
export interface Sniper {
  pod: NonNullable<Game['pod']> | null
  air: boolean // its A-A mode
  fighting: boolean // the jet was last ready to fight in the air, which sets that mode
  resume: '' | 'area' | 'point' // what it held before the cursor took it off, to hold again
  drawn: number // when a display last drew its page, s of the game
}
const FULL = 5 // l of oxygen
// Its displays offer the page of HARM's own targeting pod to a jet that carries one
// (`hunter`), which neither Korea's nor Pakistan's does.
export const kept = (points: Pick<Points, 'joints'>, hunter = false): Own => ({
  displays: pages.fresh(hunter),
  switches: Object.fromEntries(Object.entries(points.joints).flatMap(([name, joint]) => (joint.rest === undefined ? [] : [[name, joint.rest]]))),
  simulate: false, light: { left: { ...pages.LIGHT }, right: { ...pages.LIGHT } }, oxygen: FULL, emergency: 1, running: false, boom: { held: 0, weighed: Infinity, flowed: -Infinity, latched: false, parted: -Infinity }, emitter: '', asked: -Infinity, spun: -Infinity,
  cautioned: new Set(), alert: false, sniper: { pod: null, air: false, fighting: false, resume: '', drawn: -Infinity }, ranging: false,
})

// pass is a time gone by: the oxygen breathed, five hours' worth, and the emergency
// unit, which runs by itself in the air when the generator is lost and has ten
// minutes' fuel.
export function pass(f: Flight, own: Own, seconds: number): void {
  own.oxygen = Math.max(0, own.oxygen - (seconds * FULL) / 18000)
  own.running = own.emergency > 0 && (own.switches.emergency_power === 1 || (!f.grounded && !f.power.main))
  if (own.running) own.emergency = Math.max(0, own.emergency - seconds / 600)
}

// fill tells a tanker's boom by the fuel aboard, since the game does not say when one
// is latched: with the receptacle open in the air, fuel coming in is the boom latched,
// and its stopping the boom let go. Slower than a boom's is a match's correction, and
// faster a jet made ready again.
const BOOM = [3, 100] // kg/s
export function fill(f: Flight, own: Own): void {
  const b = own.boom, held = f.fuel.inside + f.fuel.outside, passed = f.time - b.weighed
  if (f.grounded || f.drive('receptacle') < 0.98 || passed < 0) {
    own.boom = { held, weighed: f.time, flowed: -Infinity, latched: false, parted: -Infinity }
    return
  }
  if (passed >= 0.5) {
    const rate = (held - b.held) / passed
    if (rate > BOOM[0] && rate < BOOM[1]) b.flowed = f.time
    b.held = held
    b.weighed = f.time
  }
  const latched = f.time - b.flowed < 1
  if (b.latched && !latched) b.parted = f.time
  b.latched = latched
}

// hold has the autopilot do what its two switches say: the pitch one ATT HOLD, off or
// ALT HOLD, the roll one the steering, the attitude or the heading marked.
export function hold(game: Game, own: Own, now: number): void {
  const { autopilot_pitch: pitch, autopilot_roll: roll } = own.switches
  own.asked = now
  game.hold('')
  if (pitch === 1) return
  game.hold((['coupled', 'attitude', 'select'] as const)[roll] ?? 'attitude')
  if (pitch === 2) game.hold('barometric')
}

const SPUN = 0.55 // the engine's speed that lets the starter's switch go

// tend is what the held switches do by themselves: the autopilot's falls back to off
// when it lets go, and the starter, the game's auxiliary power unit and the port
// engine's crank, turns the engine once it has air and stops when that runs by itself
// or the unit will not. Against the ground with none chosen, the first bomb is.
export function tend(game: Game, own: Own, f: Flight): void {
  const s = own.switches, { auxiliary_power: unit, engine_crank: crank } = game.wires
  if (!f.autopilot.on && f.time - own.asked > 0.5) s.autopilot_pitch = 1
  const bomb = f.mode === 'ground' && !f.weapon && f.loads.find((one) => use(one) === 'ground')
  if (bomb) game.select(bomb.name)
  if (s.starter === 1) return
  if ((f.engines[0]?.speed ?? 0) >= SPUN || unit?.read?.() !== 0) {
    s.starter = 1
    unit?.set?.(1)
    crank?.set?.(1)
  } else if (f.auxiliary >= 1 && f.time >= own.spun) {
    own.spun = f.time + 1
    if (crank?.read?.() !== 0) crank?.set?.(0)
  }
}

// ---- the game's state as the displays read it ----

const arm = (f: Flight, own: Own) => (f.armed ? 'ARM' : own.simulate ? 'SIM' : 'OFF')
const heard = (f: Flight, own: Own) => (own.switches.sensor_altimeter === 2 ? f.radar : null) // OFF, STBY, on

// SPAN is the wing the gun's funnel is made for, m.
const SPAN = 11
const LOW = 1500 * FOOT // under this the height's AUTO reads the one over the ground (guessed)
const DEEP = 0.26 // rad, the most the sighting ring is let down

// faults is the list of what is wrong as the head-up display writes it, by the
// words on the lamps, five rows at most.
export function faults(f: Flight): string[] {
  const words = new Set(f.cautions.map((c) => LAMPS[c.name]?.replace('caution_', '').replace(/_/g, ' ').toUpperCase()).filter((word) => word !== undefined))
  return ['FAULTS', ...words].slice(0, 5)
}

export function glass(f: Flight, own: Own): hud.State {
  const { weapon } = f, gun = f.mode === 'gun'
  const s = own.switches, reading = (['G', 'T', 'C'] as const)[s.head_speed] ?? 'C', radar = heard(f, own)
  return {
    shown: {
      scales: s.head_scales, marker: s.head_marker, ground: s.head_altitude === 2 || (s.head_altitude === 0 && radar !== null && radar < LOW), // AUTO, BARO, ALT RADAR
      reticle: s.head_reticle ? s.reticle_depression * DEEP : null, test: s.head_test > 0,
    },
    climb: f.climb,
    path: f.path ?? f.body.forward, heading: f.heading - f.variation, airspeed: { G: f.groundspeed, T: f.true, C: f.airspeed }[reading], reading, mach: f.mach, load: f.load, peak: f.most, alpha: f.alpha,
    altitude: f.altitude, radar, floor: f.floor, arm: arm(f, own), mode: MODES[f.mode],
    weapon: weapon && f.mode !== 'navigation' ? { name: gun ? 'GUN' : named(weapon.name), count: weapon.count } : null,
    landing: f.gear > 0.99, target: f.target, zone: f.mode === 'missile' ? f.zone : null, seeker: f.mode === 'missile' ? (weapon?.toward ?? null) : null,
    shots: gun ? f.shots.map((shot) => ({ toward: shot.toward, half: SPAN / 2 / Math.max(shot.range, 1) })) : [], aim: gun || f.mode === 'ground' ? (weapon?.toward ?? null) : null, ready: weapon?.ready ?? false,
    steer: f.steer && { bearing: f.steer.bearing - f.variation, range: f.steer.range, time: f.steer.time ?? 0, number: f.steer.number },
    pull: f.alarm === 'terrain', warning: f.cautions.some((c) => c.level === 'warning') ? 'WARN' : f.cautions.some((c) => c.name === 'fuel_bingo') ? 'FUEL' : '',
    entry: s.head_data === 2 ? pages.entry(own.displays, picture(f, own)) : s.head_data === 1 ? faults(f) : null, time: f.time,
  }
}

// carried tells whether the jet has its targeting pod, powered from its own switch.
const carried = (f: Flight) => f.loads.some((one) => one.fixture === 'sniper')
const fed = (f: Flight, own: Own) => carried(f) && f.power.main && own.switches.sensor_right === 1

// watched is the pod as its page shows it, null with none aboard or its power off.
export function watched(f: Flight, own: Own): pages.Pod | null {
  const { sniper } = own, game = sniper.pod, p = game?.state
  if (!game || !p || p.power === 'off' || !fed(f, own)) return null
  const looks = pods.looks(p)
  return {
    power: p.power, mode: sniper.air ? 'A-A' : 'A-G', looks, masked: p.masked, picture: looks && !p.masked && game.ready() ? game.picture : null,
    narrow: p.narrow, zoom: p.zoom, polarity: p.sensor === 'television' ? 'TV' : p.polarity === 'black' ? 'BHOT' : 'WHOT',
    track: p.hold === 'slave' ? '' : p.hold === 'area' && !p.coasting ? 'AREA' : p.hold === 'point' && !p.coasting ? 'POINT' : 'INR',
    gain: p.gain !== null && p.level !== null ? { gain: p.gain, level: p.level } : null,
    laser: { armed: p.laser.armed, firing: p.laser.firing, code: p.laser.code }, range: p.range, measured: p.measured, bearing: p.bearing, elevation: p.elevation, half: p.half,
  }
}

const BAR = 2.2 * D, BEAM = 1.6 * D // the step from bar to bar, and half the beam's height

export function picture(f: Flight, own: Own): pages.State {
  const { scan, cursor } = f, silent = !scan?.on || !f.power.main
  const high = scan ? ((scan.bars - 1) * BAR) / 2 + BEAM : 0
  const reach = (up: number) => Math.max(0, f.position.altitude + (cursor?.range ?? 0) * Math.tan((scan?.elevation ?? 0) + up))
  own.displays.range.radar = Math.round((scan?.range ?? 40 / MILES) * MILES)
  return {
    clock: f.clock, heading: f.heading, pitch: f.pitch, roll: f.roll, altitude: f.altitude, groundspeed: f.groundspeed, mode: MODES[f.mode], arm: arm(f, own),
    radar: { mode: SCANNED[scan?.mode ?? 'search'], silent, half: scan?.half ?? 0, bars: scan?.bars ?? 0, azimuth: scan?.sweep ?? 0, elevation: scan?.tilt ?? 0 },
    cursor: cursor && !silent ? { azimuth: cursor.bearing, range: cursor.range, low: reach(-high), high: reach(high) } : null,
    contacts: f.contacts.map((one) => ({ ...one, source: one.source === 'radar' ? 'radar' : 'link' })), zone: f.zone,
    stores: f.loads.map((one) => ({ station: one.station, launcher: RAILS[one.fixture] ?? (use(one) === 'ground' ? RACK : ''), name: one.name ? named(one.name) : '', count: one.count, use: use(one) })),
    gun: f.gun, weapon: f.weapon ? (f.weapon.name === 'gun' ? 'gun' : named(f.weapon.name)) : '', station: f.weapon?.station ?? 0,
    emitters: own.switches.system_warning === 0 ? [] : f.threats.map((one) => ({ ...one, chosen: one.name === own.emitter })),
    pod: watched(f, own),
    route: f.route, steer: f.steer && { ...f.steer, time: f.steer.time ?? 0, altitude: f.steer.altitude ?? 0 }, floor: f.floor,
    fuel: { left: f.fuel.inside + f.fuel.outside, flow: f.fuel.flow, bingo: f.fuel.bingo }, radios: [f.radios[0] ?? '', f.radios[1] ?? ''], code: f.code,
    countermeasures: { ...f.countermeasures, low: 10, on: f.power.main && own.switches.system_dispenser === 1 && own.switches.dispenser_mode > 0 },
  }
}

// What each thing hung outside holds, kg, as the flight core has them.
const HELD: Record<string, number> = { tank: 2472 * POUND, belly: 2004 * POUND, conformal: 3050 * POUND }
const WINGS = 0.15 // the wings' share of the fuel inside, burnt before the fuselage's

// measured is the fuel gauge: the sum, and its two needles as the selector has them.
export function measured(f: Flight, own: Own): dials.State['fuel'] {
  const { inside, outside, capacity } = f.fuel, body = Math.min(inside, capacity * (1 - WINGS)), total = inside + outside
  const held = f.loads.map((one) => ({ station: one.station, most: HELD[one.name] ?? HELD[one.fixture] ?? 0 })), most = held.reduce((sum, one) => sum + one.most, 0)
  const at = (station: number) => (most ? (outside * (held.find((one) => one.station === station)?.most ?? 0)) / most : 0)
  const both = (each: number) => ({ total, forward: each, aft: each })
  switch (own.switches.fuel_select) {
    case 0: return { total: 6000 * POUND, forward: 2000 * POUND, aft: 2000 * POUND } // its test
    case 2: return both(Math.min(body / 2, 200)) // the reservoirs that feed the engine
    case 3: return both((inside - body) / 2)
    case 4: return { total, forward: at(6), aft: at(4) }
    case 5: return { total, forward: at(5), aft: 0 }
    default: return both(body / 2)
  }
}

const DOT = 5 // degrees off the course to one dot

export function needles(f: Flight, own: Own): dials.State {
  const mode = own.switches.instrument_mode // ILS/TCN, TCN, NAV, ILS/NAV
  const to = mode <= 1 ? f.beacon : f.steer
  const set = (f.selected.course ?? f.selected.heading) - f.variation, bearing = to ? to.bearing - f.variation : null
  const away = bearing === null ? null : bearing - set
  const engine = f.engines[0], preset = Number(f.radios[0])
  return {
    powered: f.power.main, clock: f.clock, airspeed: f.airspeed, mach: f.mach, altitude: f.altitude, pressure: f.pressure, pitch: f.pitch, roll: f.roll, heading: f.heading - f.variation, alpha: f.alpha, climb: f.climb,
    course: { set, bearing, range: to?.range ?? null, off: away === null ? null : Math.asin(Math.sin(away)) / D / DOT, to: away === null || Math.cos(away) >= 0 }, bug: f.selected.heading - f.variation,
    engine: { speed: engine?.speed ?? 0, heat: engine?.heat ?? 0, nozzle: engine?.nozzle ?? 0, oil: (engine?.oil ?? 0) * PSI, flow: engine?.flow ?? 0 }, fuel: measured(f, own),
    hydraulics: [(f.hydraulics[0] ?? 0) * 3000, (f.hydraulics[1] ?? f.hydraulics[0] ?? 0) * 3000], oxygen: own.oxygen, emergency: own.emergency, cabin: f.cabin,
    channel: Number.isInteger(preset) && preset > 0 && preset <= 20 ? preset : 0, speedbrake: f.drive('speedbrake'),
  }
}

// ---- lamps ----

// lit is every lamp that is on. down is where the gear's handle stands.
export function lit(f: Flight, own: Own, down: boolean, all: Iterable<string>): Set<string> {
  if (!f.power.battery) return new Set()
  if (f.lights.test) return new Set(all)
  const on = new Set<string>(), s = own.switches, when = (name: string, is: boolean) => is && on.add(name)
  const bad = new Set(f.cautions.map((c) => c.name)), alpha = f.alpha / D, engine = f.engines[0]
  for (const name of bad) if (LAMPS[name]) on.add(LAMPS[name])
  when('master_caution', f.caution)
  if (down) {
    when('approach_slow', alpha > 13.5)
    when('approach_right', alpha > 11.5 && alpha < 14.5)
    when('approach_fast', alpha < 12.5)
  }
  for (const [leg, name] of [['nose', 'gear_nose'], ['left', 'gear_left'], ['right', 'gear_right']] as const) when(`wheel_${leg}`, f.gear > 0.99 && !bad.has(name))
  when('gear_handle', down ? f.gear < 0.99 : f.gear > 0.01)
  when('landing_configuration', f.alarm === 'gear')
  // the door open is READY, the boom latched AR/NWS, as the nosewheel's steering is, and
  // its letting go DISC for three seconds (the Falcon BMS training manual)
  const open = f.drive('receptacle') > 0.98, parted = open && f.time - own.boom.parted < 3
  when('refuel_ready', open && !own.boom.latched && !parted)
  when('refuel_latched', f.steering || own.boom.latched)
  when('refuel_disconnect', parted)
  const low = (engine?.oil ?? 0) * PSI < 10 || f.hydraulics.some((share) => share < 1 / 3)
  when('hydraulic', low)
  when('oil', low)
  const { forward, aft } = measured(f, { ...own, switches: { ...s, fuel_select: 1 } })
  when('caution_fwd_fuel_low', forward < 400 * POUND)
  when('caution_aft_fuel_low', aft < 400 * POUND)
  when('caution_hook', f.drive('hook') > 0.02)
  when('caution_sec', s.engine_control === 0)
  when('caution_radar_alt', s.sensor_altimeter !== 2)
  when('caution_cabin_press', f.cabin * FEET > 27000)
  when('caution_elec_sys', !f.power.main)
  when('caution_stores_config', (s.stores_category === 1) === f.loads.some((one) => one.name in HELD)) // CAT I with a tank on, or CAT III without
  when('oxygen_low', own.oxygen < 0.5)
  when('electrics_main', !f.power.main)
  when('emergency_power_run', own.running)
  if (!f.power.main) return on
  const { chaff, flares } = f.countermeasures, ready = s.system_dispenser === 1 && s.dispenser_mode > 0
  when('dispenser_go', ready && chaff + flares > 0)
  when('dispenser_fail', ready && chaff + flares === 0)
  if (s.system_warning === 1) {
    when('threat_power', true)
    when('threat_activity', f.threats.some((one) => one.level !== 'search'))
    when('threat_launch', f.threats.some((one) => one.level === 'launch') && f.time % 0.5 < 0.3)
  }
  return on
}

// heed lights MASTER CAUTION when a caution light comes on, until it is pressed or
// none is lit. The game's own follows the F/A-18C's captions, which leave out this
// jet's engine fault and stores among others.
export function heed(own: Own, on: Set<string>): Set<string> {
  const now = new Set([...on].filter((name) => name.startsWith('caution_')))
  if ([...now].some((name) => !own.cautioned.has(name))) own.alert = true
  if (!now.size) own.alert = false
  own.cautioned = now
  return own.alert ? on.add('master_caution') : on
}

// ---- the targeting pod ----
//
// What works it is as a guide to a simulation of the jet has it (chucks-f16): the
// target switch up tracks the thing under the cross, right the area round it, left
// steps the camera, down lets go; the expand button changes the field, the trigger
// fires the laser with its switch at ARM. Guessed: that it follows the steerpoint in
// either master mode that is not against aircraft, that the head turns in on the
// ground and with the gear down, as the Litening's, and that an area or a thing held
// is taken up again once the cursor is let go. The point it holds is not yet handed to
// the weapons.

// aimed is the pod's state while the hands' controls work it: its page has them and
// its power is on.
const aimed = (f: Flight | null, own: Own): pods.Pod | null => (f && own.sniper.pod && fed(f, own) && pages.aimed(own.displays) ? own.sniper.pod.state : null)

// manage is the target management switch, pushed one of its four ways over the pod.
export type Way = 'up' | 'right' | 'down' | 'left'
export function manage(own: Own, way: Way): void {
  const { pod: game } = own.sniper
  if (!game) return
  const { state: p, world } = game
  if (way === 'left') camera(p)
  else {
    own.sniper.resume = ''
    if (way === 'down') pods.hold(p, 'slave', world)
    else if (way === 'right' || !pods.hold(p, 'point', world)) pods.hold(p, 'area', world)
  }
}
// camera steps from white hot to black hot to the television and round.
function camera(p: pods.Pod): void {
  if (p.sensor === 'television') pods.sense(p, 'infrared', 'white')
  else if (p.polarity === 'white') pods.sense(p, 'infrared', 'black')
  else pods.sense(p, 'television', 'white')
}
const ZOOMS = 5 // presses from the field's own picture to the largest

// slewed is the cursor control over the pod: true where the pod had it.
export function slewed(f: Flight | null, own: Own, x: number, y: number): boolean {
  const p = aimed(f, own), { sniper } = own, moving = x !== 0 || y !== 0
  if (!sniper.pod) return false
  const { state, world } = sniper.pod
  if (p && moving && (p.hold === 'area' || p.hold === 'point')) {
    sniper.resume = p.hold
    pods.hold(p, 'place', world)
  }
  pods.slew(state, p ? x : 0, p ? y : 0)
  if (sniper.resume && !(p && moving)) {
    if (!pods.hold(state, sniper.resume, world)) pods.hold(state, 'area', world)
    sniper.resume = ''
  }
  return p !== null
}

// PUSHED is the way the target switch goes for each of the game's keys.
const PUSHED: Record<string, Way> = { acquire: 'up', 'tdc.designate': 'up', 'sensor.forward': 'up', 'radar.undesignate': 'down', 'sensor.aft': 'down' }

// keyed is one of the game's keys for the radar, by its name in keys.ts: true where
// the pod or the displays had it. Left and right give a display the hands' controls,
// and pushed again toward the pod's page hold the area under its cross.
export function keyed(f: Flight | null, own: Own, action: string): boolean {
  const d = own.displays, p = aimed(f, own)
  if (action === 'sensor.left' || action === 'sensor.right') {
    const side = action === 'sensor.left' ? 'left' : 'right'
    if (f?.scan?.mode === 'close') return false // the radar's own, in a dogfight
    if (d.sensor !== side) d.sensor = side
    else if (p) manage(own, 'right')
    return true
  }
  if (!p || own.ranging) return false
  if (action === 'range.up' || action === 'range.down') pods.zoom(p, p.zoom + ((action === 'range.down' ? 1 : -1) * (pods.ZOOM - 1)) / ZOOMS)
  else if (PUSHED[action]) manage(own, PUSHED[action])
  else return false
  return true
}

// follow is the pod's own part of a frame: its mode goes with the jet's, and it is
// told what to look at until it is slewed or given something to hold.
export function follow(f: Flight, own: Own): void {
  const { sniper } = own, fighting = f.mode === 'missile' || f.mode === 'gun'
  if (!sniper.pod) return
  if (fighting !== sniper.fighting) {
    sniper.fighting = fighting
    if (fighting !== sniper.air) turn(own, fighting)
  }
  const target = sniper.air ? f.target?.toward : null, place = sniper.air ? null : sniper.pod.steer()
  pods.slave(sniper.pod.state, place ? { place } : { toward: target ?? f.path ?? f.body.forward })
}
// turn puts the pod in its A-A mode or its A-G, following afresh.
function turn(own: Own, air: boolean): void {
  own.sniper.air = air
  manage(own, 'down')
}

const RECENT = 0.5 // s: how long after its page was last drawn a display still counts as showing it

// carrier is what the jet asks of its pod now.
export function carrier(f: Flight, own: Own, type: string, wires: Record<string, Wire>): Carrier | null {
  const view = sight(type), at = (name: string) => wires[name]?.read?.() ?? 0
  if (!view || !carried(f)) return null
  return {
    sight: view, switch: fed(f, own) ? 'on' : 'off', shut: f.grounded || f.gear > 0.02,
    laden: f.loads.some((one) => one.station > 2 && one.station < 8 && (one.fixture !== '' || one.name !== '')), // under the wings and the belly
    laser: at('laser_arm') === 1 && !f.grounded ? 'armed' : 'safe', trigger: at('trigger') > 0 && f.mode !== 'gun' && f.weapon?.name !== 'gun',
    shown: f.time - own.sniper.drawn < RECENT,
  }
}

// ---- controls ----

// perform does what a key of the displays asks of the jet, and says whether it could.
export function perform(game: Game, own: Own, f: Flight, ask: string): boolean {
  const [what, ...rest] = ask.split(' '), value = rest.join(' ')
  const codes = f.loads.filter((one) => use(one)).map((one) => one.name), missile = f.loads.find((one) => use(one) === 'air')
  if (what === 'pod') {
    const p = own.sniper.pod?.state
    if (!p) return false
    if (value === 'mode') turn(own, !own.sniper.air)
    else if (value === 'field') pods.field(p, !p.narrow)
    else if (value === 'camera') camera(p)
    else if (value === 'gain') p.gain = p.level = p.gain === null ? 0.5 : null
    else if (p.level !== null) p.level = clamp(p.level + (value === 'level up' ? 1 : -1) / pages.NINE)
  } else if (what === 'radar') game.act(`radar.${value}`)
  else if (what === 'weapon') {
    const code = value === 'gun' ? 'gun' : codes.find((one) => named(one) === value)
    if (!code) return false
    game.select(code)
  } else if (what === 'mode') {
    if (value === 'AG' || (value === 'NAV' && f.mode === 'ground')) game.act('mode.ground')
    else if (value === 'MSL' && f.mode === 'gun') {
      if (!missile) return false
      game.select(missile.name)
    } else game.act('mode.air')
  } else if (what === 'steer') {
    const at = f.route.findIndex((one) => one.number === f.steer?.number), many = f.route.length
    const next = value === 'next' ? f.route[(at + 1) % many] : value === 'previous' ? f.route[(Math.max(at, 0) - 1 + many) % many] : f.route.find((one) => one.number === Number(value))
    if (!next) return false
    game.steer(next.number)
  } else if (what === 'floor') return game.enter('floor', Number(value) * FOOT)
  else if (what === 'code') return game.enter('code', Number(value))
  else if (what === 'radio') return game.enter(rest[0] === '1' ? 'radio_one' : 'radio_two', Number(rest[1]))
  else if (what === 'emitter') own.emitter = own.emitter === value ? '' : value
  else if (what === 'jettison') game.act('jettison.tanks') // its page drops the tanks and no missile
  return true
}

const clamp = (value: number) => Math.max(0, Math.min(1, value))

// wired ties the switches to the game. A lever runs from its lowest position, or its
// leftmost, a knob clockwise. seen gives the last frame's state.
export function wired(game: Game, own: Own, seen: () => Flight | null): Record<string, Wire> {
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
        const now = read(), off = (v: number) => Math.abs(order[v] - now)
        if (!(off(s[name]) < 0.01)) s[name] = order.reduce((best, _, v) => (off(v) < off(best) ? v : best), 0)
        return s[name]
      },
      set: (v) => {
        s[name] = v
        set(order[v])
      },
    }
  }
  const push = (name: string, press: () => void) => void (w[name] = { press })
  const button = (name: string, other: string) => push(name, () => theirs[other]?.press?.())
  const shows = (name: string, read: (f: Flight) => number) => void (w[name] = { read: () => { const f = seen(); return f ? read(f) : 0 } })
  const turned = (name: string, up: string, down: string) => void (w[name] = { act: (way) => game.act(way > 0 ? up : down) })

  // the hands and feet
  shows('stick_pitch', (f) => f.stick.aft)
  shows('stick_roll', (f) => f.stick.right)
  shows('throttle', (f) => { const at = f.throttles[0] ?? 0; return at < 0 ? -0.1 : at <= 1 ? 0.75 * at : 0.75 + 0.25 * Math.min(at - 1, 1) }) // the build's: cut off, idle, full dry, full reheat
  for (const name of ['pedal_left', 'pedal_right']) shows(name, (f) => f.stick.yaw)
  shows('canopy', (f) => f.drive('canopy'))
  shows('trim_pitch', (f) => (f.trim.pitch + 1) / 2)
  shows('trim_roll', (f) => (f.trim.roll + 1) / 2)
  for (const [name, other] of [['trigger', 'stick_trigger'], ['weapon_release', 'stick_release'], ['paddle', 'stick_paddle'], ['seat_bucket', 'seat_bucket'], ['throttle_cursor_lateral', 'throttle_designator_lateral'], ['throttle_cursor_vertical', 'throttle_designator_longitudinal'], ['trim_lateral', 'stick_trim_lateral'], ['throttle_cutoff', 'throttle_left_lift'], ['eject', 'seat_ejection'], ['ejection_arm', 'seat_safety']]) same(name, other)
  const other = (name: string) => theirs[name]?.read?.() ?? 0
  w.pitch_override = { read: () => 1 - other('stick_paddle'), set: (v) => game.act('override', v ? -1 : 1) } // sprung to NORM; the key holds it at OVRD
  w.trim_vertical = { read: () => -other('stick_trim_longitudinal') } // forward is +1 here and -1 there
  w.throttle_speedbrake = { read: () => other('throttle_speedbrake') - 1 }
  // the target management switch does what the game's keys do that lock and let go,
  // which the pod has first while its page has the controls
  let thumb = 0
  w.target_management_vertical = {
    read: () => thumb || other('throttle_designator_press') - other('stick_undesignate'),
    set: (v) => {
      thumb = v
      if (v) game.act(v > 0 ? 'acquire' : 'radar.undesignate')
    },
  }
  push('expand', () => {
    const p = aimed(seen(), own)
    if (p) pods.field(p, !p.narrow)
  })
  w.countermeasures_vertical = { read: () => 1 - (theirs.throttle_dispense?.read?.() ?? 1) } // forward, none, aft
  w.throttle_elevation = { read: () => other('throttle_elevation'), act: (way) => game.act(way > 0 ? 'antenna.up' : 'antenna.down') }
  w.throttle_dogfight = { // guns, none, missiles
    read: () => s.throttle_dogfight,
    set: (v) => {
      const f = seen()
      s.throttle_dogfight = v
      if (!f) return
      if (v === 0) perform(game, own, f, 'weapon gun')
      else if (v === 2 && f.mode !== 'missile') perform(game, own, f, 'mode MSL')
      else if (v === 1 && f.mode !== 'navigation') perform(game, own, f, 'mode NAV')
    },
  }
  w.display_management_vertical = { set: (v) => { if (v) own.displays.sensor = own.displays.sensor === 'left' ? 'right' : 'left' } }
  w.canopy_handle = { read: () => ((seen()?.drive('canopy') ?? 0) > 0.02 ? 1 : 0), set: (v) => theirs.canopy_switch?.set?.(v ? 0 : 2) }

  w.seat_height = { read: () => 1 + Math.sign(other('seat_height')), act: (way) => theirs.seat_height?.act?.(way), set: (v) => { if (v !== 1) theirs.seat_height?.act?.(v - 1) } } // down, hold, up

  // the panel's lower half
  if (theirs.master_arm) w.master_arm = { // SIMULATE, OFF, MASTER ARM
    read: () => (other('master_arm') === 0 ? 2 : own.simulate ? 0 : 1),
    set: (v) => {
      own.simulate = v === 0
      theirs.master_arm.set?.(v === 2 ? 0 : 1)
    },
  }
  if (theirs.gear_handle) w.gear = ordered(theirs.gear_handle, [1, 0]) // down, up
  if (theirs.hook_handle) w.hook = ordered(theirs.hook_handle, [1, 0])
  if (theirs.sensor_laser) w.laser_arm = ordered(theirs.sensor_laser, [1, 0]) // OFF, ARM
  w.brake_parking = { // OFF, ANTI-SKID, PARKING BRAKE
    read: () => (other('brake_handle_twist') === 1 ? 2 : other('brake_skid') === 0 ? 1 : 0),
    set: (v) => {
      theirs.brake_skid?.set?.(v === 0 ? 1 : 0)
      if (v === 2) theirs.brake_handle_twist?.set?.(1)
      else theirs.brake_handle?.set?.(0)
    },
  }
  tied('light_landing', 'lights_landing', [0, 1, 0]) // TAXI, OFF, LANDING
  turned('heading_set', 'heading.right', 'heading.left')
  turned('course_set', 'course.right', 'course.left')
  if (theirs.standby_altimeter_set?.act) w.altitude_pressure = { act: theirs.standby_altimeter_set.act }
  push('master_caution_reset', () => { own.alert = false; theirs.master_caution?.press?.() })
  button('horn_silence', 'gear_silence')
  button('stores_jettison', 'jettison_emergency')
  button('identify_key', 'upfront_identify') // IFF IDENT on the glare shield; the up-front panel's IFF is `identify`
  push('caution_test', () => theirs.lights_test?.set?.(0))
  for (const [name, one] of [['threat_power', 'threat_power'], ['threat_systest', 'threat_test'], ['threat_separate', 'threat_offset']]) button(name, one)
  tied('dispenser_mode', 'dispenser_mode', [2, 2, 1, 1, 1]) // OFF, STBY, MAN, SEMI, AUTO
  tied('system_jammer', 'jammer_mode', [0, 3])

  // the side panels
  w.power_main = { // OFF, BATT, MAIN PWR
    read: () => (theirs.battery?.read?.() === 1 ? 0 : other('generator_left') === 0 ? 2 : 1),
    set: (v) => {
      theirs.battery?.set?.(v === 0 ? 1 : 0)
      theirs.generator_left?.set?.(v === 2 ? 0 : 1)
      theirs.generator_right?.set?.(v === 2 ? 0 : 1)
    },
  }
  w.fuel_master = { read: () => other('fire_left'), set: (v) => { if (v !== other('fire_left')) theirs.fire_left?.press?.() } } // on, off
  if (theirs.fuel_probe) w.refuel_door = ordered(theirs.fuel_probe, [1, 0]) // CLOSE, OPEN
  tied('sensor_radar', 'sensor_radar', [1, 2])
  tied('power_inertial', 'sensor_inertial', [0, 2, 2, 3, 4]) // off, two ways to align, navigate, align in flight
  for (const name of ['antenna_radio', 'antenna_identification']) if (theirs[name]) w[name] = ordered(theirs[name], [2, 1, 0]) // LOWER, both, UPPER
  tied('light_beacon', 'lights_strobe', [1, 0])
  same('light_formation', 'lights_formation')
  // the position lights' two switches, DIM, OFF and BRT, under their master
  const LEVEL = [0.3, 0, 1], shine = () => theirs.lights_position?.set?.(s.light_master ? LEVEL[s.light_wing] : 0)
  tied('light_wing', 'lights_position', LEVEL)
  const wing = w.light_wing
  w.light_wing = { read: () => (s.light_master ? wing.read!() : s.light_wing), set: (v) => { s.light_wing = v; shine() } }
  w.light_master = { read: () => s.light_master, set: (v) => { s.light_master = v; shine() } }
  for (const [name, one] of [['lighting_consoles', 'lights_console'], ['lighting_instruments', 'lights_instrument'], ['lighting_flood', 'lights_flood'], ['symbol_bright', 'symbology_brightness'], ['volume_first', 'upfront_volume_1'], ['volume_second', 'upfront_volume_2'], ['volume_missile', 'volume_weapon'], ['volume_tacan', 'volume_navigation'], ['volume_threat', 'volume_warning']]) same(name, one)
  tied('head_light', 'symbology_mode', [1, 0, 0]) // NIGHT, AUTO, DAY
  w.lighting_indicators = { read: () => 1, set: (v) => { if (v !== 1) theirs.lights_warning?.set?.(v ? 1 : 0.35) } } // DIM, BRT, sprung to the middle

  // two that are held where they are put until what they started lets go
  for (const name of ['autopilot_pitch', 'autopilot_roll'])
    w[name] = {
      read: () => s[name],
      set: (v) => {
        s[name] = v
        if (name === 'autopilot_pitch' || s.autopilot_pitch !== 1) hold(game, own, seen()?.time ?? 0)
      },
    }
  w.starter = { // START 2, OFF, START 1
    read: () => s.starter,
    set: (v) => {
      s.starter = v
      theirs.auxiliary_power?.set?.(v === 1 ? 1 : 0)
      if (v === 1) theirs.engine_crank?.set?.(1)
    },
  }

  const ranged = (longer: boolean) => {
    own.ranging = true
    game.act(longer ? 'range.up' : 'range.down')
    own.ranging = false
  }

  // the displays' own keys
  const strike = (name: string, way = 1) => {
    const f = seen()
    if (!f || !f.power.main) return
    const e = own.displays, could = perform(game, own, f, pages.strike(e, picture(f, own), name, way))
    if (!could) e.entry.wrong = true
  }
  for (const name of ['radio_first', 'radio_second', 'identify', 'list', 'list_step', 'enter', 'recall', 'mode_air', 'mode_ground', ...[...'0123456789'].map((digit) => `digit_${digit}`)]) push(name, () => strike(name))
  for (const name of ['entry_lateral', 'entry_vertical']) w[name] = { set: (v) => { if (v) strike(name, v) } }
  for (const side of ['left', 'right'] as const) {
    for (const edge of ['top', 'right', 'bottom', 'left'] as const)
      for (let number = 1; number <= 5; number++)
        push(`display_${side}_${edge}_${number}`, () => {
          const f = seen()
          if (!f || !f.power.main) return
          const d = own.displays, state = picture(f, own), before = d.range.radar, ask = pages.press(d, state, side, edge, number)
          if (d.range.radar !== before) ranged(d.range.radar > before)
          else if (ask) perform(game, own, f, ask)
        })
    for (const name of pages.ROCKERS)
      w[`display_${side}_${name}`] = {
        set: (v) => {
          const d = own.displays[side], f = seen(), p = own.sniper.pod?.state
          if (name !== 'gain' || pages.shown(d) !== 'TGP' || d.menu || !p || !f || !fed(f, own)) pages.rock(own.light[side], name, v)
          else if (p.gain !== null) p.gain = clamp(p.gain + Math.sign(v) / pages.NINE)
        },
      }
  }
  return w
}

// ---- the whole ----

const DIALS: readonly dials.Dial[] = ['airspeed', 'altitude', 'attitude', 'course', 'standby_attitude', 'oil_pressure', 'nozzle_position', 'engine_speed', 'engine_temperature', 'fuel_quantity', 'hydraulic_a', 'hydraulic_b', 'oxygen', 'emergency_fuel', 'cabin_altitude', 'clock']
const SLOW = new Set<dials.Dial>(['oxygen', 'emergency_fuel', 'cabin_altitude', 'clock', 'fuel_quantity', 'hydraulic_a', 'hydraulic_b'])

export function start(game: Game, points: Points): Station {
  const own = kept(points)
  own.sniper.pod = game.pod ?? null
  let last: Flight | null = null, frame = 0
  // once keeps what a frame's state came to, for the several faces that read it.
  const once = <T>(make: (f: Flight, own: Own) => T) => {
    let at = -1, value: T
    return (f: Flight): T => {
      if (at !== frame) [at, value] = [frame, make(f, own)]
      return value
    }
  }
  const screen = once(picture), dial = once(needles), wires = wired(game, own, () => last)
  const knob = (name: string) => clamp(wires[name]?.read?.() ?? 1)
  const { display, data_entry, threat_scope, dispenser_readout } = pages.SIZE
  const faces: Face[] = [
    ...(['left', 'right'] as const).map((side): Face => ({ glass: `display_${side}`, ...display, bright: (f) => (f.power.main && own.switches.power_displays ? own.light[side].bright : 0), draw: (on, f) => {
      const d = own.displays[side]
      if (pages.shown(d) === 'TGP' && !d.menu) own.sniper.drawn = f.time
      pages.draw(on, side, own.displays, screen(f), own.light[side])
    } })),
    { glass: 'data_entry', ...data_entry, every: 0.1, bright: (f) => (f.power.main && own.switches.power_upfront ? knob('lighting_data') : 0), draw: (on, f) => pages.data(on, own.displays, screen(f)) },
    { glass: 'threat_scope', ...threat_scope, every: 0.05, bright: (f) => (f.power.main && own.switches.system_warning ? 1 : 0), draw: (on, f) => pages.threats(on, screen(f)) },
    { glass: 'dispenser_readout', ...dispenser_readout, every: 0.2, bright: (f) => (f.power.main ? knob('dispenser_bright') : 0), draw: (on, f) => pages.dispenser(on, screen(f)) },
    ...DIALS.map((name): Face => ({ glass: name, width: dials.ROUND, height: dials.ROUND, round: true, reflective: true, every: SLOW.has(name) ? 0.25 : 0.04, draw: (on, f) => dials.draw(on, name, dial(f)) })),
    ...(Object.keys(dials.SIZE) as dials.Window[]).map((name): Face => ({ glass: name, ...dials.SIZE[name], reflective: true, every: 0.04, draw: (on, f) => dials.show(on, name, dial(f)) })),
  ]
  return {
    wires,
    faces,
    symbols: { field: hud.FIELD, legible: hud.LEGIBLE, draw: (on, f, scale) => { if (f.power.main) hud.draw(on, glass(f, own), f.body, scale) } },
    lamps: (f) => {
      const on = lit(f, own, wires.gear?.read ? wires.gear.read() === 0 : f.gear > 0.5, Object.keys(points.cockpit.lamps ?? {}))
      return f.lights.test ? on : heed(own, on)
    },
    step: (f, seconds) => {
      if (!last) { // set for what hangs on it before the flight
        own.switches.stores_category = f.loads.some((one) => one.name in HELD) ? 0 : 1
        own.switches.sensor_right = carried(f) ? 1 : 0
      }
      last = f
      frame++
      pass(f, own, seconds)
      fill(f, own)
      tend(game, own, f)
      follow(f, own)
    },
    pod: () => (last ? carrier(last, own, game.type, wires) : null),
    key: (action) => keyed(last, own, action),
    slew: (x, y) => slewed(last, own, x, y),
  }
}

const [document] = Object.values(import.meta.glob<Points>('../assets/f16-cockpit.json', { import: 'default', eager: true })) as (Points | undefined)[]
const model = built['f16-cockpit.glb']
// cockpit is both jets', once tools/f16 has built it.
export const cockpit: Cockpit | null = document && model ? { model, points: document, languages: ['english'], start: (game) => start(game, document) } : null
