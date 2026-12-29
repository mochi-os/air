// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))
vi.mock('./sr22', () => ({ built: {} }))

import { kept, sounds, start, surveyed, type Fit } from './cirrus-station'
import * as systems from './cirrus-systems'
import type { Points } from './cockpit'
import { STATE } from './flight'
import { Database } from './garmin/database'
import midway from './garmin/midway.json'
import { read } from './garmin/records'
import PHRASES from './garmin/phrases.json'
import { Relief } from './garmin/terrain'
import { make, paper } from './perspective/testing'
import { recording } from './garmin/voice'
import type { Canvas, Flight, Game, Hands, Wire } from './station'

const D = Math.PI / 180, KNOT = 1852 / 3600, FOOT = 0.3048, POUND = 0.45359237
const FIELD = { latitude: 28.2015, longitude: -177.3813 } // degrees, as the game counts

// core is the flight core's state, as much of it as the cockpit reads.
function core(o: { speed?: number; manifold?: number; fuel?: number; pulled?: number } = {}): Float64Array {
  const words = new Float64Array(136)
  words[STATE.engine] = o.speed ?? 0.93
  words[STATE.engine + 1] = o.manifold ?? 0.8
  words[STATE.engine + 4] = o.pulled ?? 0
  words[STATE.fuel] = o.fuel ?? 400 * POUND
  return words
}
// flying is a cruise at 3,000 ft near Midway, but for what is given.
function flying(o: Partial<Flight> = {}): Flight {
  const own = o.own ?? core()
  return {
    time: 100, clock: 43200, day: 20800, power: { battery: true, main: true }, lights: { instrument: 0.5, console: 0.5, warning: 1, night: false, test: false },
    body: { forward: { x: 1, y: 0, z: 0 }, right: { x: 0, y: 0, z: 1 }, up: { x: 0, y: 1, z: 0 } }, head: { forward: { x: 1, y: 0, z: 0 }, right: { x: 0, y: 0, z: 1 }, up: { x: 0, y: 1, z: 0 } }, path: null,
    heading: 90 * D, variation: 9 * D, track: 90 * D, pitch: 0.03, roll: 0, alpha: 3 * D, slip: 0, side: 0, position: { ...FIELD, altitude: 3000 * FOOT }, grounded: false,
    airspeed: 160 * KNOT, true: 167 * KNOT, groundspeed: 167 * KNOT, mach: 0.25, climb: 0, acceleration: 0, load: 1, most: 1, least: 1, altitude: 3000 * FOOT, pressure: 1013.25, sea: 1013.25,
    outside: 9, wind: { from: 0, speed: 0 }, radar: 3000 * FOOT, floor: 0, weight: 1500, engines: [], throttles: [0.8], fuel: { inside: own[STATE.fuel], capacity: 250, outside: 0, flow: 0.013, joker: 0, bingo: 0, dump: false },
    hydraulics: [], auxiliary: 0, cabin: 0, stick: { right: 0.2, aft: 0.1, yaw: 0.3 }, trim: { pitch: 0, roll: 0, yaw: 0 }, steering: false, gear: 1, drive: () => 0,
    autopilot: { on: false, throttle: false, altitude: null, heading: null, speed: null }, director: null, mode: 'navigation', armed: false, weapon: null, zone: null, loads: [], rounds: [], gun: 0, shots: [],
    contacts: [], target: null, scan: null, cursor: null, threats: [], countermeasures: { chaff: 0, flares: 0, jamming: false }, route: [], steer: null, selected: { heading: 0, course: null }, beacon: null, landing: null,
    radios: [], code: '1200', cautions: [], caution: false, alarm: '', ...o, own,
  } as Flight
}

// ---- the engine ----

// CORE is the flight core's engines flown level at 120 kt at 2,000, 8,000 and 16,000 ft
// (world/games/air/aircraft/sr22): shares of rated speed and of sea level's manifold
// pressure, the air's pressure (Pa) and temperature (K), the mixture lever, then the
// share of rated power it gives and the fuel it burns, kg/s.
const CORE: [systems.Kind, number, number, number, number, number, number, number][] = [
  ['sr22', 0.92594, 0.4517, 94521.1, 284.364, 0.0, 0.25239, 0.0057085],
  ['sr22', 0.92592, 0.67483, 93875.2, 283.994, 0.3, 0.51456, 0.0085921],
  ['sr22', 0.99997, 0.89845, 92882.0, 283.419, 0.15, 0.94658, 0.017527],
  ['sr22', 0.92594, 0.36159, 75666.7, 272.578, 0.3, 0.20464, 0.0039958],
  ['sr22', 0.92592, 0.54034, 75167.9, 272.235, 0.15, 0.43943, 0.0104329],
  ['sr22', 0.99997, 0.72255, 74701.6, 271.913, 0.0, 0.68386, 0.0206185],
  ['sr22', 0.92597, 0.26524, 55507.3, 256.975, 0.15, 0.0813, 0.0048515],
  ['sr22', 0.92598, 0.39829, 55412.1, 256.891, 0.0, 0.14009, 0.0122727],
  ['sr22', 0.99999, 0.53004, 54801.1, 256.349, 0.3, 0.5241, 0.0144324],
  ['sr22t', 1.0, 0.53588, 94433.3, 284.314, 0.0, 0.3319, 0.0093714],
  ['sr22t', 1.0, 0.80791, 93566.4, 283.816, 0.3, 0.68098, 0.0120607],
  ['sr22t', 1.0, 1.21992, 92706.0, 283.317, 0.15, 1.063, 0.0232354],
  ['sr22t', 1.0, 0.53588, 75361.1, 272.368, 0.3, 0.39347, 0.00703],
  ['sr22t', 1.0, 0.80791, 74759.7, 271.953, 0.15, 0.6908, 0.0151567],
  ['sr22t', 1.00001, 1.21992, 74181.5, 271.552, 0.0, 1.00248, 0.0273379],
  ['sr22t', 1.00004, 0.40434, 55303.3, 256.795, 0.15, 0.25795, 0.0058383],
  ['sr22t', 1.0, 0.80791, 54674.0, 256.236, 0.0, 0.64861, 0.0178334],
  ['sr22t', 1.00002, 1.21992, 54047.7, 255.675, 0.3, 1.08353, 0.0191387],
]
describe('the engine the gauges read', () => {
  it('gives the power and burns the fuel the flight core\'s does', () => {
    for (const [kind, n, m, pressure, temperature, mixture, power, flow] of CORE) {
      const run = systems.work(kind, n, m, pressure, temperature, mixture)
      expect(Math.abs(run.power - power), `${kind} ${n} ${m} ${mixture}: ${run.power}, not ${power}`).toBeLessThan(0.01)
      expect(Math.abs(run.flow / flow - 1), `${kind} ${n} ${m} ${mixture}: ${run.flow}, not ${flow}`).toBeLessThan(0.02)
    }
  })
})

// ---- the systems ----

const RESTING: Record<string, number> = { alternator_1: 1, alternator_2: 1, battery_1: 1, battery_2: 1, strobe: 1, ignition: 3, pump: 1, selector: 1, beacon: 1, dimmer: 0.6 }
function bench(o: Partial<systems.Given> = {}, switches: Record<string, number> = {}) {
  const set: Record<string, number> = { ...RESTING, ...switches }
  const given: systems.Given = { kind: 'sr22', flight: flying(), at: (name) => set[name] ?? 0, mixture: 0, flap: 0, brake: false, engaged: false, ice: false, ...o }
  const s = systems.settled(given)
  const run = (seconds: number, dt = 0.5) => { for (let t = 0; t < seconds; t += dt) systems.pass(s, given, dt) }
  return { s, set, given, run }
}

describe("the SR22's systems", () => {
  it('feeds each bus as the manual draws it', () => {
    const { s, set, given, run } = bench()
    run(5)
    expect(s.volts.main_3).toBeCloseTo(27.7, 1)
    expect(s.volts.main_1).toBeCloseTo(28.7, 1)
    expect(s.power.batteries[0]).toBeGreaterThan(0)
    set.alternator_2 = 0 // the second bus takes from the first, through a diode
    run(5)
    expect(s.volts.main_1).toBeCloseTo(27, 1)
    expect(s.power.alternators[1]).toBe(0)
    set.alternator_1 = 0
    set.alternator_2 = 1 // and the first takes nothing from the second: its battery is left
    run(5)
    expect(s.volts.main_1).toBeCloseTo(28.7, 1)
    expect(s.volts.main_3).toBeLessThan(26.9)
    expect(s.power.batteries[0]).toBeLessThan(0)
    set.alternator_2 = set.battery_1 = 0 // the second battery alone holds the essential buses
    run(5)
    expect([s.volts.main_1, s.volts.main_2, s.volts.main_3, s.volts.non_essential]).toEqual([0, 0, 0, 0])
    expect(s.volts.essential_1).toBeGreaterThan(23)
    expect(systems.fed(s, given, 'b10')).toBe(true)
    set.breaker_b10 = 1
    expect(systems.fed(s, given, 'b10')).toBe(false)
    set.battery_2 = 0
    run(5)
    expect(s.volts.essential_1).toBe(0)
  })

  it('runs its batteries down with both alternators off, and keeps an even keel with them on', () => {
    const on = bench()
    on.run(3600)
    expect(on.s.charge[0]).toBeGreaterThan(0.96)
    const off = bench({}, { alternator_1: 0, alternator_2: 0 })
    off.run(300)
    expect(off.s.power.main[0]).toBeLessThan(24.4 + 2)
    off.run(3600)
    expect(off.s.volts.main_1).toBeLessThan(18)
  })

  it('changes tank after five gallons by itself, and by hand with its cover up', () => {
    const { s, set, given, run } = bench()
    expect(s.tank).toBe(0)
    const own = given.flight.own as Float64Array, burn = (gallons: number) => { for (let k = 0; k < gallons * 100; k++) { own[STATE.fuel] -= 0.06 * POUND; systems.pass(s, given, 2) } }
    burn(4.9)
    expect(s.tank).toBe(0)
    burn(0.3)
    expect(s.tank).toBe(1)
    expect(s.fuel[0]).toBeCloseTo((200 - 30) * POUND, 0)
    expect(s.fuel[0] + s.fuel[1]).toBeCloseTo(own[STATE.fuel], 6)
    set.selector_cover = 1
    set.selector = 1
    burn(8)
    expect(s.tank).toBe(0)
    expect(systems.held(s, given)).toBe(false)
    set.selector = 3
    expect(systems.held(s, given)).toBe(true)
    run(1)
    expect(s.running).toBe(false)
    expect(systems.told(s, given).supplies.selector).toBe('off')
  })

  it('settles in the green at a cruise, starts cold, and cools once it stops', () => {
    for (const kind of ['sr22', 'sr22t'] as const) {
      const { s, given } = bench({ kind, flight: flying({ own: core({ manifold: kind === 'sr22' ? 0.8 : 1.01 }) }), mixture: 0.12 }), told = systems.told(s, given), f = (c: number) => c * 1.8 + 32
      expect(told.engine.running, kind).toBe(true)
      expect(told.engine.power, kind).toBeGreaterThan(0.55)
      for (const head of told.engine.heads) expect(f(head) > 240 && f(head) < 420, `${kind} head ${f(head)}`).toBe(true)
      for (const gas of told.engine.exhaust) expect(f(gas) > 1100 && f(gas) < 1750, `${kind} exhaust ${f(gas)}`).toBe(true)
      expect(f(told.engine.oil.temperature)).toBeGreaterThan(160)
      expect(f(told.engine.oil.temperature)).toBeLessThan(225)
      expect(told.engine.oil.pressure / 6894.757).toBeGreaterThan(40)
      expect(told.engine.oil.pressure / 6894.757).toBeLessThan(60)
    }
    const cold = bench({ flight: flying({ grounded: true, airspeed: 0, own: core({ speed: 0, manifold: 1 }) }) })
    expect(cold.s.running).toBe(false)
    expect(systems.told(cold.s, cold.given).engine.heads[0]).toBeCloseTo(9, 1)
    ;(cold.given.flight.own as Float64Array)[STATE.engine] = 0.37
    ;(cold.given.flight.own as Float64Array)[STATE.engine + 1] = 0.45
    cold.run(20)
    expect(cold.s.running).toBe(true)
    expect(cold.s.oil.temperature).toBeLessThan(75) // below the green for some minutes yet
    expect(cold.s.oil.pressure).toBeGreaterThan(30)
  })

  it('shows a hit on the engine: less power, less oil pressure, hotter heads', () => {
    const { s, given, run } = bench(), before = systems.told(s, given).engine
    ;(given.flight.own as Float64Array)[STATE.engine_harm] = 0.5
    run(600)
    const after = systems.told(s, given).engine
    expect(after.power / before.power).toBeCloseTo(0.5, 2)
    expect(after.oil.pressure).toBeLessThan(before.oil.pressure * 0.6)
    expect(after.heads[0]).toBeGreaterThan(before.heads[0] + 20)
  })

  it('spends the fluid at the manual\'s rates, the most of it for two minutes', () => {
    const { s, given, run } = bench({}, { ice_system: 1 })
    expect(systems.told(s, given).supplies.endurance.normal / 60).toBeCloseTo(150, 6)
    run(600)
    expect(s.ice / 0.003785411784).toBeCloseTo(8 - 3.2 / 6, 2)
    systems.most(s, given)
    expect(systems.told(s, given).supplies.protection).toBe('maximum')
    run(121)
    expect(systems.told(s, given).supplies.protection).toBe('normal')
  })

  it('warns of the stall between 10 and 5 kt before it, with the flaps up and down', () => {
    // the body's angle that far over the stall at 3,600 lb and the forward limit, as TestBuffet flies it (world/games/air/aircraft/sr22)
    const OVER = { 10: [8.1, 7, 5.4], 5: [9.4, 8.5, 7.4] }
    for (const angle of [0, 16, 35.5]) {
      const own = core()
      own[STATE.trailing] = own[STATE.trailing + 1] = angle * D
      const at = (alpha: number) => { const { s, given } = bench({ flight: flying({ own, alpha: alpha * D, airspeed: 65 * KNOT }) }); return systems.told(s, given) }
      const slow = (over: number) => OVER[over as 5 | 10][angle === 0 ? 0 : angle === 16 ? 1 : 2]
      const stall = angle === 0 ? systems.WING.stall[0] : angle === 16 ? systems.WING.stall[1] : systems.WING.stall[2]
      expect(at(slow(10)).stalling, `${angle}`).toBe(false)
      expect(at(slow(5)).stalling, `${angle}`).toBe(true)
      expect(at(stall).lift, `${angle}`).toBeCloseTo(1, 6)
    }
  })
})

// ---- the cockpit ----

const path = process.env.AIR_CIRRUS_COCKPIT ?? ['', '-new'].map((end) => fileURLToPath(new URL(`../assets/sr22-cockpit${end}`, import.meta.url))).find((file) => existsSync(`${file}.json`)) ?? ''
const fit: Fit = { name: () => 'M-OCHI', database: null, lengths: { 'warning': 0.5 }, make }

describe.skipIf(!existsSync(`${path}.json`))("the SR22's cockpit in use", () => {
  type Inside = Points & { cockpit: { screens: Record<string, number[][]> } }
  const points = existsSync(`${path}.json`) ? (JSON.parse(readFileSync(`${path}.json`, 'utf8')) as Inside) : (null as unknown as Inside)
  // sit is a pilot in one, with the game's own switches they need.
  function sit(type: 'sr22' | 'sr22t' = 'sr22', o: Partial<Fit> = {}, ground: Game['ground'] = () => 0, from: Partial<Flight> = {}) {
    const acts: string[] = [], said: string[] = [], rung: string[] = [], theirs: Record<string, number> = { flap: 0, brake_handle_twist: 0, brake_handle: 0, lights_landing: 1, lights_strobe: 1, lights_position: 0, throttle_lights: 1, lights_instrument: 0.6, lights_console: 0.6, seat_safety: 1, stick_trim_longitudinal: 0, stick_trim_lateral: 0 }
    const wires: Record<string, Wire> = Object.fromEntries(Object.keys(theirs).map((name) => [name, { read: () => theirs[name], set: (v: number) => void (theirs[name] = v) }]))
    wires.brake_handle.set = (v) => { theirs.brake_handle = v; if (v === 0) theirs.brake_handle_twist = 0 }
    const game: Game = {
      type, wires, act: (action) => void acts.push(action), enter: () => true, clear: () => {}, hold: () => {}, choose: () => {}, select: () => {}, steer: () => {}, ground, language: () => 'english',
      say: (phrase) => void said.push(phrase), ring: (tone) => void rung.push(tone),
    }
    const station = start(game, points, { ...fit, ...o }), flight = { ...flying(), ...from }
    const run = (seconds: number, change: Partial<Flight> = {}, dt = 0.1) => { Object.assign(flight, change); for (let t = 0; t < seconds - 1e-9; t += dt) { flight.time += dt; station.step!(flight, dt) } }
    const press = (name: string) => { station.wires[name].press!(); run(0.1); station.wires[name].release!(); run(0.1) }
    const bright = (glass: string) => station.faces.find((x) => x.glass === glass)!.bright!(flight)
    run(1)
    return { station, flight, run, press, bright, acts, said, rung, theirs, hands: () => station.hands!() as Hands }
  }

  it('waits for the first word of the flight core before it takes its engine as hot or cold', () => {
    const { station, flight, run } = sit('sr22', {}, () => 0, { own: null })
    expect(station.hands!()).toBeNull()
    expect(() => station.lamps!(flight)).not.toThrow()
    run(0.1, { own: core() })
    expect(station.hands!()).not.toBeNull()
  })

  it('works every control the model has, and none it has not', () => {
    const { station } = sit()
    expect(Object.keys(points.joints).filter((name) => points.joints[name].drive && !name.startsWith('variant') && !(name in station.wires))).toEqual([])
    expect(Object.keys(station.wires).filter((name) => !(name in points.joints))).toEqual([])
    expect(station.faces.map((x) => x.glass).sort()).toEqual(Object.keys(points.cockpit.screens).sort())
    for (const [name, joint] of Object.entries(points.joints)) if ('endless' in joint) expect(station.wires[name].act, name).toBeDefined()
    expect(sit('sr22t').station.hidden).toEqual(['variant_sr22'])
  })

  it('draws its four screens, and answers a touch on each controller', async () => {
    const database = new Database(read(midway as unknown as Parameters<typeof read>[0]))
    await database.load({ latitude: FIELD.latitude * D, longitude: FIELD.longitude * D, altitude: 0 })
    const { station, flight, run } = sit('sr22', { database })
    for (const face of station.faces) {
      const p = paper()
      face.draw(p.c as Canvas, flight)
      expect(p.depth(), face.glass).toBe(0)
      expect(p.words.length, face.glass).toBeGreaterThan(5)
      if (!face.touch) continue
      for (let x = 40; x < 800; x += 120) for (let y = 40; y < 480; y += 100) { face.touch(x, y, 'down', 1); face.touch(x, y, 'up', 1); face.touch(x, y, 'wheel', -1); run(0.1) }
      const after = paper()
      face.draw(after.c as Canvas, flight)
      expect(after.words.map((w) => w.text), face.glass).not.toEqual(p.words.map((w) => w.text))
    }
  })

  it('stands where the game has it, and asks the game for the ground there in its own degrees', async () => {
    const database = new Database(read(midway as unknown as Parameters<typeof read>[0])), sought: { latitude: number; longitude: number }[] = [], asked: [number, number][] = []
    const load = database.load.bind(database)
    database.load = (place) => (sought.push(place), load(place))
    const { run } = sit('sr22', { database }, (latitude, longitude) => (asked.push([latitude, longitude]), 0))
    run(2)
    expect(sought.length).toBe(1)
    expect([sought[0].latitude / D, sought[0].longitude / D]).toEqual([expect.closeTo(FIELD.latitude, 6), expect.closeTo(FIELD.longitude, 6)])
    expect(asked.length).toBeGreaterThan(2000)
    for (const [latitude, longitude] of asked.slice(0, 1000)) expect(Math.hypot(latitude - FIELD.latitude, longitude - FIELD.longitude)).toBeLessThan(0.8) // the finest grid, sketched first, whose tiles end within 41 NM: the wider ones reach on past it
  })

  it('surveys as much of the ground as a slice of the frame has time for, and all of it in the end', () => {
    let now = 0
    const place = { latitude: FIELD.latitude * D, longitude: FIELD.longitude * D }, count = (cost: number) => {
      let cells = 0
      const relief = new Relief(() => ((cells++, (now += cost)), { height: 0, water: true }))
      surveyed(relief, place, () => now)
      return cells
    }
    expect(count(1)).toBe(250) // a slow machine still does its least
    expect(count(0.0001)).toBeGreaterThan(19000) // and a quick one what two milliseconds hold
    expect(count(0.0001)).toBeLessThan(21000)
    let cells = 0
    const relief = new Relief(() => (cells++, { height: 0, water: true }))
    surveyed(relief, place, () => 0) // no time passes: it goes on until every grid is done
    const whole = cells
    surveyed(relief, place, () => 0)
    expect(cells).toBe(whole)
    expect(relief.at(place)).toEqual({ height: 0, water: true })
  })

  it('surveys the ground as it goes, and warns of a hill in the way', () => {
    const ridge = FIELD.longitude + 0.1 // five miles east, across its path
    const { flight, run, said } = sit('sr22', {}, (_, longitude) => (Math.abs(longitude - ridge) < 0.02 ? 1200 : 0))
    run(4, { heading: 90 * D, track: 90 * D })
    expect(said.filter((w) => /terrain/.test(w))).toEqual([]) // not surveyed that far yet, or just now
    for (let t = 0; t < 40; t += 0.1) { flight.position = { ...flight.position, longitude: flight.position.longitude + (flight.groundspeed * 0.1) / (111195 * Math.cos(FIELD.latitude * D)) }; run(0.1) }
    expect(said.filter((w) => /terrain/.test(w)).length).toBeGreaterThan(0)
  })

  it('shows both displays on the one that is left, and nothing with no power', () => {
    const { station, run, bright } = sit()
    expect(['pfd', 'mfd', 'controller_left', 'controller_right'].map(bright)).toEqual([1, 1, 1, 1])
    station.wires.breaker_b10.set!(1)
    run(1)
    expect(bright('pfd')).toBe(1) // it has a second feed
    station.wires.breaker_a9.set!(1)
    run(1)
    expect([bright('pfd'), bright('controller_left'), bright('mfd')]).toEqual([0, 1, 1])
    for (const name of ['battery_1', 'battery_2', 'alternator_1', 'alternator_2']) station.wires[name].set!(0)
    run(1)
    expect(['pfd', 'mfd', 'controller_left', 'controller_right'].map(bright)).toEqual([0, 0, 0, 0])
    expect([...station.lamps!(flying())]).toEqual([])
  })

  it('flies on the autopilot, and lets go at the red button', () => {
    const { station, press, run, hands } = sit()
    run(1, { roll: 0.02 })
    expect([hands().whole, hands().engaged, hands().pitch, hands().roll]).toEqual([false, false, 0, 0])
    const modes = () => [...station.lamps!(flying())].filter((n) => /^mode_.*_light$/.test(n) && n !== 'mode_level_light').sort()
    expect(modes()).toEqual([])
    press('mode_autopilot')
    run(2, { roll: 0.3 })
    expect(hands().roll).toBeLessThan(0) // back to level
    expect(hands().engaged).toBe(true)
    expect(modes()).toEqual(['mode_autopilot_light', 'mode_director_light'])
    press('mode_heading')
    press('mode_altitude')
    run(1)
    expect(modes()).toEqual(['mode_altitude_light', 'mode_autopilot_light', 'mode_director_light', 'mode_heading_light'])
    expect([...station.lamps!(flying())].filter((n) => !(n in points.cockpit.lamps!))).toEqual([])
    station.wires.breaker_a1.set!(1)
    expect([hands().roll, hands().engaged]).toEqual([0, false])
    station.wires.breaker_a1.set!(0)
    press('stick_left_disconnect')
    run(1, { roll: 0.02 })
    expect(hands().roll).toBe(0)
  })

  it('trims by the hat on either stick, which has the autopilot let go, and not past a breaker or the red button', () => {
    const { station, press, run, hands } = sit(), wires = station.wires, trim = (pitch = 0, roll = 0) => station.trim!(pitch, roll)
    expect(trim(1, -1)).toEqual({ pitch: 1, roll: -1 }) // the pilot's own keys
    for (const side of ['left', 'right']) {
      wires[`stick_${side}_trim_longitudinal`].press!(1) // forward
      wires[`stick_${side}_trim_lateral`].press!(1)
      expect(trim()).toEqual({ pitch: -1, roll: 1 })
      wires[`stick_${side}_trim_longitudinal`].release!()
      wires[`stick_${side}_trim_lateral`].release!()
      expect(trim()).toEqual({ pitch: 0, roll: 0 })
    }
    wires.breaker_b1.set!(1)
    run(0.1)
    expect(trim(1, 1)).toEqual({ pitch: 0, roll: 1 })
    wires.breaker_b1.set!(0)
    wires.breaker_b2.set!(1)
    run(0.1)
    expect(trim(1, 1)).toEqual({ pitch: 1, roll: 0 })
    wires.breaker_b2.set!(0)
    run(0.1)
    wires.stick_left_disconnect.press!()
    expect(trim(1, 1)).toEqual({ pitch: 0, roll: 0 })
    wires.stick_left_disconnect.release!()
    press('mode_autopilot')
    run(1)
    expect(hands().whole).toBe(true)
    expect(trim(0, 1).roll).toBe(0) // it holds the wings itself
    expect(hands().whole).toBe(true)
    trim(1)
    run(0.2)
    expect(hands().whole).toBe(false)
    expect(trim(1)).toEqual({ pitch: 1, roll: 0 })
  })

  it('stands the sticks where the surfaces are held, and says the trim that holds them', () => {
    const own = core(), { station, run } = sit(), reads = (name: string) => station.wires[name].read!()
    own[31] = own[STATE.stabilator] = own[STATE.stabilator + 1] = -5 * D // a fifth of its travel up
    own[STATE.bank] = 2.5 * D
    own[STATE.aileron] = 2.5 * D
    own[STATE.aileron + 1] = -2.5 * D // a fifth of its travel up
    run(0.1, { own, stick: { right: 0, aft: 0, yaw: 0 } })
    for (const side of ['left', 'right']) {
      expect(reads(`stick_${side}_pitch`)).toBeCloseTo(0.2, 6)
      expect(reads(`stick_${side}_roll`)).toBeCloseTo(0.2, 6)
    }
    const set = station.trimmed!(flying({ own }))
    expect(set.pitch).toBeCloseTo(5, 6)
    expect(set.roll).toBeCloseTo(2.5 / 6, 6)
  })

  it('brings Safe Return in by its button, once in the air', () => {
    const { press, run, hands } = sit()
    press('safe_return')
    run(20)
    expect([hands().whole, hands().engaged]).toEqual([true, true])
    expect(hands().lever).toBe(0) // at 160 kt it slows first
    press('mode_autopilot')
    run(0.2)
    expect(hands().whole).toBe(false)
  })

  it('stops the engine at its key and its mixture, and cranks it only with all it needs', () => {
    const { station, run, hands } = sit()
    expect([hands().mixture, hands().crank, hands().stop]).toEqual([0, false, false])
    station.wires.mixture.set!(0)
    station.wires.ignition.set!(0)
    run(0.1)
    expect([hands().mixture, hands().stop]).toEqual([1, true])
    run(0.1, { own: core({ speed: 0, manifold: 1 }), grounded: true, airspeed: 0 })
    station.wires.ignition_start.press!()
    run(0.1)
    expect(hands().crank).toBe(false)
    station.wires.ignition.set!(3)
    run(0.1)
    expect(hands().crank).toBe(true)
    station.wires.starter_disable.set!(1)
    run(0.1)
    expect(hands().crank).toBe(false)
    station.wires.starter_disable.set!(0)
    station.wires.ignition_start.release!()
    run(0.1)
    expect(hands().crank).toBe(false)
  })

  it('pulls the parachute with its pin out alone', () => {
    const { station, acts, theirs, run } = sit()
    expect(station.wires.parachute_pin.read!()).toBe(0)
    station.wires.parachute_pin.set!(1)
    expect(theirs.seat_safety).toBe(0)
    station.wires.parachute_handle.set!(1)
    expect(acts).toEqual([])
    station.wires.parachute_pin.set!(0)
    station.wires.parachute_handle.set!(1)
    expect(acts).toEqual(['eject'])
    run(0.1, { own: core({ pulled: 2 }) })
    expect(station.wires.parachute_handle.read!()).toBe(1)
  })

  it('burns its outside lights by its own switches, and by the game\'s key', () => {
    const { station, theirs, run } = sit()
    expect([theirs.lights_strobe, theirs.lights_landing, theirs.lights_position]).toEqual([0, 1, 1])
    station.wires.landing.set!(1)
    run(0.1)
    expect(theirs.lights_landing).toBe(0)
    theirs.throttle_lights = 0 // the lights key
    run(0.1)
    expect([theirs.lights_strobe, theirs.lights_landing, theirs.throttle_lights, station.wires.strobe.read!()]).toEqual([1, 1, 1, 0])
    theirs.throttle_lights = 0
    run(0.1)
    expect([theirs.lights_strobe, theirs.lights_landing]).toEqual([0, 0])
    station.wires.breaker_d6.set!(1) // its breaker pulled, the switch stays where it is
    run(0.1)
    expect([theirs.lights_strobe, station.wires.strobe.read!()]).toEqual([1, 1])
  })

  it('says one recording after another, each once the last has ended', () => {
    const { said, rung, run, flight } = sit()
    said.length = 0
    run(3, { alpha: 19 * D, airspeed: 58 * KNOT }) // a stall
    expect(said.length + rung.length).toBeGreaterThan(0)
    for (const phrase of said) expect(phrase).toMatch(/^garmin\/[a-z0-9-]+$/)
    expect(flight.time).toBeGreaterThan(100)
  })

  it('says a stall before what already waits to be said', () => {
    const { said, rung, run } = sit()
    const near = { name: 'N1', type: '', toward: { x: 1, y: 0, z: 0 }, north: 0, east: 740, altitude: 3000 * FOOT, heading: 270 * D, speed: 60, range: 740, closure: 140, kind: 'unknown', source: 'radar' } as Flight['contacts'][number]
    said.length = 0
    for (let t = 0; t < 30 && !said.length; t++) run(0.1, { contacts: [near] })
    expect(said).toEqual(['garmin/traffic']) // the rest of its call is still to come
    run(1.5, { alpha: 19 * D, airspeed: 58 * KNOT })
    expect(said[1]).toBe('garmin/stall-stall-stall')
    expect(rung).toContain('stall')
    run(8, { alpha: 3 * D, airspeed: 160 * KNOT })
    expect(said.some((clip) => clip.includes('clock'))).toBe(true)
  })

  it('hears its motors run: the fans while powered, the shaker near the stall', () => {
    const { station, run } = sit()
    run(1)
    expect(station.heard!()).toEqual({ starter: false, flaps: false, fan: true, shaker: false })
    run(1, { alpha: 19 * D, airspeed: 58 * KNOT })
    expect(station.heard!()).toMatchObject({ shaker: true })
  })
  it("hears the flaps' motor while they travel, and the starter while it turns the engine", () => {
    const { station, run, theirs } = sit()
    theirs.flap = 1
    run(0.1)
    expect(station.heard!()).toMatchObject({ flaps: true, starter: false })
    const down = core()
    down[STATE.trailing + 1] = 16 * D // half down, where the handle stands
    run(0.1, { own: down })
    expect(station.heard!()).toMatchObject({ flaps: false })
    station.wires.ignition.set!(3)
    run(0.1, { own: core({ speed: 0, manifold: 1 }), grounded: true, airspeed: 0 })
    station.wires.ignition_start.press!()
    run(0.1)
    expect(station.heard!()).toMatchObject({ starter: true })
    station.wires.ignition_start.release!()
    run(0.1)
    expect(station.heard!()).toMatchObject({ starter: false })
  })

  it('reads near the magnetic heading on the wet compass, level and steady', () => {
    const { station, run } = sit()
    run(20)
    expect(Math.abs(station.wires.compass.read!() - 81)).toBeLessThan(3) // 90 true less some 9 degrees east
  })

  it('keeps every control where the model rests it', () => {
    const own = kept(points, 'sr22')
    expect([own.switches.mixture, own.switches.ignition, own.switches.battery_1, own.switches.pump, own.switches.selector]).toEqual([1, 3, 1, 1, 1])
  })
})

describe.skipIf(!Object.keys(sounds).length)("the SR22's recordings", () => {
  it('hold every phrase and tone the display unit asks for, and nothing more', () => {
    const tones = ['altitude', 'caution', 'click', 'disconnect', 'message', 'stall', 'warning']
    expect(Object.keys(sounds).sort()).toEqual([...PHRASES.map((phrase) => `garmin/${recording(phrase)}`), ...tones].sort())
  })
})
