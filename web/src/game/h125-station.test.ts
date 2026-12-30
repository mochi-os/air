// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))

import type { Points } from './cockpit'
import { destination } from './earth'
import { Database } from './garmin/database'
import midway from './garmin/midway.json'
import { read } from './garmin/records'
import { Relief } from './garmin/terrain'
import { cut } from './garmin/voice'
import { H125 } from './h125-profile'
import { queued, sounds, start, survey, type Clip, type Reach, type Sounding } from './h125-station'
import { cold, core, flying } from './h125-testing'
import { STATE } from './flight'
import { make, paper } from './retrofit/testing'
import type { Canvas, Flight, Game, Pen, Wire } from './station'

const D = Math.PI / 180
const file = fileURLToPath(new URL('../assets/h125-cockpit.json', import.meta.url))
const built = existsSync(file)
const points = built ? (JSON.parse(readFileSync(file, 'utf8')) as Points) : (null as unknown as Points)

function seat(first: Flight = flying(), fit: Partial<Parameters<typeof start>[2]> = {}, theirs: Record<string, number> = {}) {
  const held: Record<string, number> = { lights_strobe: 1, lights_landing: 1, lights_position: 0, lights_instrument: 0.5, lights_console: 0.5, lights_flood: 0, lights_chart: 0, throttle_lights: 1, ...theirs }, heard: string[] = [], acted: string[] = [], asked: [number, number][] = []
  const wires: Record<string, Wire> = Object.fromEntries(Object.keys(held).map((name) => [name, { read: () => held[name], set: (v: number) => void (held[name] = v) }]))
  const game: Game = {
    type: 'h125', wires, act: (action) => void acted.push(action), enter: () => true, clear: () => {}, hold: () => {}, choose: () => {}, select: () => {}, steer: () => {},
    ground: (latitude, longitude) => { asked.push([latitude, longitude]); return 0 }, language: () => 'english', say: (phrase) => void heard.push(phrase), ring: (tone) => void heard.push(tone),
  }
  const station = start(game, points, { name: () => 'M-OCHI', database: new Database(read(midway)), lengths: {}, make, ...fit }) as Sounding
  let f = first
  const run = (seconds: number, change: Partial<Flight> = {}, dt = 0.05) => { f = { ...f, ...change }; for (let t = 0; t < seconds - 1e-9; t += dt) { f = { ...f, time: f.time + dt, clock: f.clock + dt }; station.step!(f, dt) } }
  const put = (name: string, value: number) => station.wires[name].set!(value)
  const tap = (name: string) => { station.wires[name].press!(); run(0.05); station.wires[name].release!() }
  const words = (glass: string) => { const p = paper(); station.faces.find((x) => x.glass === glass)!.draw(p.c as unknown as Canvas, f); expect(p.depth(), glass).toBe(0); return p.words.map((w) => w.text) }
  const bright = (glass: string) => station.faces.find((x) => x.glass === glass)!.bright?.(f) ?? 1
  const hands = () => station.hands!() as Reach
  run(0.1)
  return { station, held, heard, acted, asked, run, put, tap, words, bright, hands, lamps: () => [...station.lamps!(f)].sort() }
}
const parked = () => seat(cold())

describe.skipIf(!built)("the H125's station", () => {
  it('works every control the pilot can move, each showing where it was put', () => {
    const { station, run } = seat()
    const cockpit = points.cockpit as unknown as { grips: Record<string, unknown> }
    for (const [name, joint] of Object.entries(points.joints)) {
      if (!joint.drive || name.startsWith('seat_')) continue
      const wire = station.wires[name]
      expect(wire, name).toBeDefined()
      if (joint.flown) { expect(typeof wire.read!(), name).toBe('number'); continue }
      expect(cockpit.grips[name], `${name}'s grip`).toBeDefined()
      if ('endless' in joint) for (const way of [1, -1]) wire.act!(way)
      else if (wire.press) { wire.press(); run(0.05); wire.release!() }
      else for (const value of joint.positions ? [...Array(joint.positions).keys()] : [0, 0.4, 1]) { wire.set!(value); expect(wire.read!(), name).toBe(value); run(0.05) }
      run(0.05)
    }
    for (const name of Object.keys(station.wires)) expect(points.joints[name], `${name}, which the model lacks`).toBeDefined()
  })

  it('waits for the flight core before it says whether the engine runs', () => {
    for (const [first, runs] of [[flying(), true], [cold(), false]] as const) {
      const { hands, station, run, words, bright } = seat({ ...first, own: null })
      expect(hands()).toBeNull()
      for (const { glass } of station.faces) words(glass)
      run(0.1, { own: first.own })
      expect(hands()).toMatchObject({ stop: !runs, idle: !runs, crank: false })
      expect(bright('engine_upper') > 0).toBe(runs)
    }
  })

  it('surveys the ground round it for its maps, a little each frame', () => {
    const { asked, run } = seat()
    asked.length = 0
    run(1)
    expect(asked.length).toBeGreaterThan(20 * 200)
    expect(asked.length).toBeLessThan(20 * 400)
  })

  it('has ground to show on a map of any range within a second, and then finds it exactly, the nearest first', () => {
    const relief = new Relief(() => ({ height: 5, water: false })), look = survey(relief), here = { latitude: 28.2 * D, longitude: -177.38 * D, altitude: 0 }
    const about = (metres: number) => Array.from({ length: 24 }, (_, k) => destination(here, k, metres * (1 + (k % 4)) / 4))
    for (let frame = 0; frame < 60; frame++) look(here)
    for (const [reach, point] of [[25000, 60], [100000, 250], [400000, 1000], [1700000, 4000], [7600000, 14000]]) for (const p of about(reach)) expect(relief.drawn(p, point), `${reach} m off`).not.toBeNull()
    expect(relief.at(destination(here, 1, 25000))).toBeNull()
    for (let frame = 0; frame < 1500; frame++) look(here)
    for (const p of about(25000)) expect(relief.at(p)).not.toBeNull()
  })

  it('has a face for every glass, and draws each', () => {
    const { station, words, bright } = seat(), cockpit = points.cockpit as unknown as { screens: Record<string, unknown>; dials: Record<string, unknown> }
    expect(station.faces.map((x) => x.glass).sort()).toEqual([...Object.keys(cockpit.screens), ...Object.keys(cockpit.dials)].sort())
    for (const { glass } of station.faces) { words(glass); expect(bright(glass), glass).toBeGreaterThan(0) }
    expect(words('display').length).toBeGreaterThan(30)
  })

  it('has each glass where the game looks for it, a round one among the dials, and gives a hand to each display that takes one', () => {
    const { station, words, run } = seat()
    const { screens, dials } = points.cockpit as unknown as { screens: Record<string, unknown>; dials: Record<string, unknown> }
    for (const { glass, round } of station.faces) expect([glass in dials, glass in screens], glass).toEqual([!!round, !round])
    expect(station.faces.filter((x) => x.touch).map((x) => x.glass).sort()).toEqual(['display', 'navigator', 'standby'])
    // a finger up from the standby's foot brings its menu
    const standby = station.faces.find((x) => x.glass === 'standby')!, drag = (from: number, to: number) => { for (const [at, phase] of [[from, 'down'], [to, 'move'], [to, 'up']] as const) { standby.touch!(standby.width / 2, at * standby.height, phase, -1); run(0.05) } }
    run(30)
    const before = words('standby')
    drag(0.85, 0.6)
    expect(words('standby')).not.toEqual(before)
    expect(words('standby')).toContain('System')
  })

  it('gives each flat glass a picture of its own shape', () => {
    const { station } = seat(), screens = (points.cockpit as unknown as { screens: Record<string, number[][]> }).screens
    for (const face of station.faces) {
      const q = screens[face.glass]
      if (!q) continue
      const far = (a: number[], b: number[]) => Math.hypot(...a.map((x, i) => x - b[i]))
      expect(Math.abs(face.width / face.height / (far(q[0], q[1]) / far(q[1], q[2])) - 1), face.glass).toBeLessThan(0.03)
    }
  })

  it('lights only lamps the model has', () => {
    const { station, put, tap, run, lamps } = seat(), known = new Set(Object.keys((points.cockpit as unknown as { lamps: Record<string, unknown> }).lamps)), seen = new Set<string>()
    const look = () => { for (const name of lamps()) seen.add(name) }
    for (const name of Object.keys(station.wires).filter((n) => n.startsWith('audio_') && station.wires[n].press)) { tap(name); look() }
    tap('cockpit_light_mode'); look()
    tap('cabin_light'); look()
    put('pulse_light', 1)
    put('elt', 2)
    for (let i = 0; i < 12; i++) { run(0.1); look() }
    for (const name of seen) expect(known.has(name), name).toBe(true)
    for (const name of ['lamp_port_fore', 'lamp_starboard_aft', 'pulse_light', 'elt', 'audio_com_1', 'audio_marker', 'audio_level_1']) expect(seen.has(name), name).toBe(true)
  })

  it('lights the cockpit with the ceiling\'s lamps, by their buttons and knobs, and only while they are fed', () => {
    const { held, put, tap, run } = seat(), light = () => { run(0.1); return [held.lights_flood, held.lights_chart] }
    expect(light()).toEqual([0, 0])
    tap('cockpit_light_mode')
    expect(light()).toEqual([0.6, 0.6])
    put('cockpit_light', 1)
    expect(light()).toEqual([1, 1])
    tap('cockpit_light_mode') // green
    expect(light()).toEqual([0.4, 0.4])
    tap('cockpit_light_mode')
    expect(light()).toEqual([0, 0])
    tap('cabin_light')
    expect(light()).toEqual([0.6, 0])
    const cold = parked()
    cold.tap('cockpit_light_mode')
    cold.run(0.1)
    expect(cold.held).toMatchObject({ lights_flood: 0, lights_chart: 0 })
  })

  it('has the cockpit\'s lamps on for a flight begun at night', () => {
    const { held, tap, run, lamps } = seat(flying(), {}, { lights_flood: 1, lights_chart: 1 })
    expect(held).toMatchObject({ lights_flood: 0.6, lights_chart: 0.6 })
    expect(lamps()).toContain('lamp_port_fore')
    tap('cockpit_light_mode')
    tap('cockpit_light_mode')
    run(0.1)
    expect(held).toMatchObject({ lights_flood: 0, lights_chart: 0 })
  })

  it('begins cold with everything off, and a flight begun in the air with everything on', () => {
    const off = parked()
    for (const { glass } of off.station.faces.filter((x) => !['warning', 'pulse_light', 'rotor_speed', 'standby'].includes(x.glass))) expect(off.bright(glass), glass).toBe(0)
    expect(off.hands()).toMatchObject({ crank: false, stop: true, idle: true, isolated: false, released: false, brake: null })
    expect(off.held).toMatchObject({ lights_strobe: 1, lights_landing: 1, lights_position: 0, lights_instrument: 0 })
    const on = seat()
    expect(on.hands()).toMatchObject({ crank: false, stop: false, idle: false, isolated: false, released: false, brake: null })
    expect(on.held).toMatchObject({ lights_strobe: 0, lights_position: 1 })
    expect(on.held.lights_instrument).toBeGreaterThan(0.3)
    expect(on.words('warning')).toEqual([])
  })

  it('starts the engine as the evaluation report has it', () => {
    const { put, run, hands, station } = parked()
    put('battery', 2)
    put('engine', 1)
    run(0.2)
    expect(hands()).toMatchObject({ crank: true, stop: false, idle: true })
    put('rotor_brake', 1)
    run(0.2)
    expect(hands()).toMatchObject({ crank: false, brake: 1 })
    put('rotor_brake', 0)
    run(0.2)
    expect(hands().crank).toBe(true)
    run(0.2, { own: core({ gas: 0.68, turbine: 0.65, rotor: 0.65, torque: 0.05 }) })
    expect(hands().crank).toBe(false)
    put('twist', 1)
    run(0.1)
    expect(hands().idle).toBe(false)
    expect(station.wires.twist_left.read!()).toBe(1) // one shaft, two grips
    put('fuel_lever', 1)
    run(0.1)
    expect(hands().stop).toBe(true)
  })

  it('cuts the tail\'s servo off by either switch, and lets its charge out by the button', () => {
    for (const name of ['hydraulics', 'hydraulics_left']) {
      const { put, run, tap, hands } = seat()
      put(name, 0)
      run(0.1)
      expect(hands()).toMatchObject({ isolated: true, released: false })
      tap('accumulator_test')
      expect(hands().released).toBe(true)
      put(name, 1)
      run(0.1)
      expect(hands()).toMatchObject({ isolated: false, released: false })
    }
  })

  it('lets a switch that springs back go again by itself, and a hat, and a button as the hand leaves it', () => {
    const { station, run, put } = seat(), at = (name: string) => station.wires[name].read!()
    for (const [name, held, rest] of [['generator', 0, 1], ['elt', 0, 1], ['landing_light_lateral', -1, 0], ['stick_hat_vertical', 1, 0]] as const) {
      put(name, held)
      run(0.1)
      expect(at(name), name).toBe(held)
      run(0.5)
      expect(at(name), name).toBe(rest)
    }
    put('generator', 2)
    run(0.5)
    expect(at('generator')).toBe(2)
    // and one put elsewhere meanwhile stays there
    put('elt', 0)
    put('elt', 2)
    run(0.5)
    expect(at('elt')).toBe(2)
    expect(station.wires.lamp_test.read).toBeUndefined()
  })

  it('shows the pilot\'s volume in the column of lights, and another\'s as the cursor comes to it', () => {
    const { station, lamps, run } = seat(), column = () => lamps().filter((n) => n.startsWith('audio_level_')).length
    run(5)
    const before = column()
    expect(before).toBeGreaterThan(3)
    for (let i = 0; i < 30; i++) station.wires.audio_inner.act!(-1)
    run(0.1)
    expect(column()).toBe(0)
    for (let i = 0; i < 40; i++) station.wires.audio_inner.act!(1)
    run(0.1)
    expect(column()).toBe(8)
  })

  it('trims the stick by the hat, a step for each press', () => {
    const { station, acted } = seat()
    for (const [name, v] of [['stick_hat_vertical', 1], ['stick_hat_vertical', -1], ['stick_hat_lateral', 1], ['stick_left_hat_lateral', -1]] as const) { station.wires[name].set!(v); station.wires[name].set!(0) }
    expect(acted).toEqual(['trim.up', 'trim.down', 'trim.right', 'trim.left'])
  })

  it('drives the outside lights, which the lights key works too', () => {
    const { held, put, run, station } = seat()
    put('landing_light_switch', 1)
    run(0.1)
    expect(held.lights_landing).toBe(0)
    held.throttle_lights = 0 // the key
    run(0.1)
    expect(held).toMatchObject({ throttle_lights: 1, lights_landing: 1, lights_strobe: 1 })
    expect(station.wires.anticollision.read!()).toBe(0)
    put('pulse_light', 1)
    const seen = new Set<number>()
    for (let i = 0; i < 30; i++) { run(0.1); seen.add(held.lights_landing) }
    expect(seen.size).toBe(2)
  })

  it('dims its lights at night and puts them out with the selector', () => {
    const { held, put, run, bright } = seat(), day = held.lights_instrument, screen = bright('engine_upper')
    put('lighting', 2)
    run(0.1)
    expect(held.lights_instrument).toBeLessThan(day)
    expect(bright('engine_upper')).toBeLessThan(screen)
    put('lighting', 0)
    run(0.1)
    expect(held.lights_instrument).toBe(0)
  })

  it('strikes the gong once for a new red warning, and sounds the horn while the rotor is slow', () => {
    const { station, heard, run, put } = seat()
    expect(station.alarm()).toBe(null)
    run(2, { own: core({ rotor: 0.9 }) })
    expect(station.alarm()).toBe('low')
    expect(heard.filter((x) => x === 'h125/gong')).toEqual([])
    run(3, { cautions: [{ name: 'fuel_fire', level: 'warning' }] })
    expect(heard.filter((x) => x === 'h125/gong')).toEqual(['h125/gong'])
    put('horn', 0)
    run(0.1)
    expect(station.alarm()).toBe(null)
  })

  it("has its cabin heard: the power's hum, the fuel pump, the igniters while it cranks and the rotor's brake", () => {
    const { station, run, put } = seat(cold())
    run(0.1)
    expect(station.cabin()).toEqual({ power: false, pump: false, spark: false, brake: false })
    put('battery', 2)
    put('fuel_pump', 1)
    run(0.1)
    expect(station.cabin()).toEqual({ power: true, pump: true, spark: false, brake: false })
    put('fuel_lever', 0)
    put('engine', 1)
    run(0.1)
    expect(station.cabin()).toMatchObject({ spark: true })
    put('rotor_brake', 1)
    run(0.1)
    expect(station.cabin()).toMatchObject({ spark: false, brake: true })
  })

  it('has a recording for every tone and every phrase it is heard to ask for', () => {
    for (const name of ['h125/gong', 'h125/altitude', 'h125/message', 'h125/fail', 'h125/click']) expect(sounds[name], name).toBeDefined()
    const { heard, run, put } = seat(flying({ radar: 130 }))
    put('horn', 1)
    for (let height = 130; height > 2; height -= 0.4) run(0.05, { radar: height, climb: -8 })
    run(4)
    const said = heard.filter((x) => x.startsWith('garmin/'))
    expect(said.length).toBeGreaterThan(2)
    for (const phrase of said) expect(sounds[phrase], phrase).toBeDefined()
    expect(cut('Two hundred').lost).toEqual([])
  })

  it('leaves unsaid what is left of an alert that is muted, and nothing else', () => {
    const alert = "Traffic, two o'clock, high, one mile", all = [{ say: alert }, { say: 'Two hundred' }].reduce<Clip[]>((clips, sound) => queued(clips, sound, false), [])
    expect(all.filter((x) => x.of === alert).length).toBeGreaterThan(2)
    expect(queued(all.slice(1), { hush: 'Traffic' }, false).map((x) => x.of)).toEqual(all.filter((x) => x.of !== alert).map((x) => x.of))
  })

  it('mutes the lowest heights by its button', () => {
    const { heard, run, tap } = seat(flying({ radar: 45 }))
    tap('strip_mute')
    for (let height = 45; height > 2; height -= 0.4) run(0.05, { radar: height, climb: -8 })
    run(4)
    expect(heard.filter((x) => x.startsWith('garmin/'))).toEqual([])
  })

  it('asks the game for the ground in the game\'s own degrees', () => {
    const { asked, run, words } = seat()
    run(2)
    words('display')
    run(2)
    expect(asked.length).toBeGreaterThan(0)
    for (const [latitude, longitude] of asked.slice(0, 100)) { expect(Math.abs(latitude - 28.2)).toBeLessThan(2); expect(Math.abs(longitude + 177.4)).toBeLessThan(2) } // the nearest ground first
  })

  it('loses what the avionics switch feeds, and all but the essentials when the load is shed', () => {
    const { put, run, bright } = seat()
    put('avionics', 0)
    run(0.1)
    expect(['display', 'navigator', 'radio', 'engine_upper'].map((g) => bright(g) > 0)).toEqual([false, false, false, true])
    put('avionics', 1)
    put('generator', 1)
    put('battery', 0)
    run(0.1)
    expect(['display', 'navigator', 'radio', 'engine_upper', 'standby'].map((g) => bright(g) > 0)).toEqual([false, true, false, true, true])
  })

  it('draws a head-up display for the plain forward view alone, while it has power', () => {
    const { station, run, put } = seat(), { symbols } = station
    expect(symbols!.combiner).toBe(false)
    const words = (change: Partial<Flight> = {}) => {
      run(0.1, change)
      const said: string[] = [], f = flying(change)
      expect(symbols!.bright!(f)).toBe(1)
      symbols!.draw({ line: () => {}, path: () => {}, ring: () => {}, dot: () => {}, text: (each) => void said.push(each) } satisfies Pen, f, 1)
      return said
    }
    expect(words()).toEqual(expect.arrayContaining(['120', 'GS 123', 'FUEL 300 KG', 'LIMIT', '386']))
    expect(words({ groundspeed: 1, airspeed: 1, true: 1 })).toEqual(expect.arrayContaining(['PEDAL', 'IAS ---']))
    put('twist', 0)
    expect(words()).toContain('ENGINE IDLE')
    expect(words({ own: core({ gas: 0.1, torque: 0 }) })).toEqual(expect.arrayContaining(['ENGINE OUT', 'LIMIT']))
    for (const name of ['generator', 'battery']) put(name, 1)
    run(0.1)
    expect(symbols!.bright!(flying())).toBe(0)
  })
})

describe("the H125's profile", () => {
  it('lowers the speed never to be passed with height and cold', () => {
    const feet = 0.3048
    expect(H125.tape.never(0, 15)).toBe(155)
    expect(H125.tape.never(10000 * feet, 0)).toBeCloseTo(125, 6)
    expect(H125.tape.never(0, -25)).toBe(135)
    expect(H125.tape.never(40000 * feet, -56)).toBe(65)
    const [free, power] = H125.tape.marks(0, 15)
    expect([free.to, power.from, power.to]).toEqual([125, 125, 155])
  })
  it('reads the fuel word the core keeps', () => expect(STATE.fuel).toBeGreaterThan(0))
})
