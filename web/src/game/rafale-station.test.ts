// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import type { Points } from './cockpit'
import { span } from './legends'
import * as hud from './rafale-hud'
import * as screens from './rafale-screens'
import * as station from './rafale-station'
import { CAPITAL, CAUTIONS, type Canvas, type Flight, type Game, type Pen, type Wire } from './station'

const D = Math.PI / 180, KNOT = 0.514444, FOOT = 0.3048, MILE = 1852
const file = fileURLToPath(new URL('../assets/rafale-cockpit-new.json', import.meta.url))
const there = existsSync(file)
const NAMES = ['data_select', 'panel_select', 'stores_select', 'light_landing', 'power', 'engine_left', 'engine_right', 'rudder_trim', 'rudder_adjust', 'bright_level', 'bright_side', 'bright_small']
const points = (there ? JSON.parse(readFileSync(file, 'utf8')) : { joints: Object.fromEntries(NAMES.map((name) => [name, { positions: [0, 1, 2], rest: ['data_select', 'stores_select'].includes(name) ? 2 : name.startsWith('rudder') ? 1 : 0 }])), cockpit: {} }) as Points & {
  cockpit: { screens?: Record<string, unknown>; lamps?: Record<string, unknown>; legends: { text: string; strokes?: unknown }[] }
}

// flying is the jet of the photo at dusk, 300 knots at 8,870 feet heading 240 by the
// compass, with a target 20 km ahead of it and its missiles aboard.
function flying(more: Partial<Flight> = {}): Flight {
  const level = { forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } }
  const target = { name: 'one', type: '', toward: { x: 0.1, y: 0, z: -1 }, north: 20000, east: 2000, altitude: 6000, heading: Math.PI, speed: 250, range: 20100, closure: 480, kind: 'hostile', source: 'radar', chosen: true } as const
  return {
    time: 100, clock: 43200, day: 20000, power: { battery: true, main: true }, lights: { instrument: 0.5, console: 0.5, warning: 1, night: false, test: false },
    body: level, head: level, path: { x: 0, y: -0.05, z: -1 }, heading: 0, variation: 120 * D, track: 0, pitch: 3 * D, roll: 0, alpha: 5.2 * D, slip: 0, side: 0, position: { latitude: 0, longitude: 0, altitude: 2700 }, grounded: false,
    airspeed: 300 * KNOT, true: 340 * KNOT, groundspeed: 367 * KNOT, mach: 0.53, climb: 0, acceleration: 0, load: 1, most: 3, least: 0.8, altitude: 8870 * FOOT, pressure: 1013.25, sea: 1013, outside: 0, wind: { from: 1, speed: 5 }, radar: null, floor: 200, weight: 12000,
    engines: [0, 1].map(() => ({ speed: 0.65, fan: 0.6, heat: 600, nozzle: 0.2, oil: 300, flow: 0.1, thrust: 0.4, reheat: false })), throttles: [0.4, 0.4],
    fuel: { inside: 4000, capacity: 4700, outside: 760, flow: 0.2, joker: 1500, bingo: 1000, dump: false }, hydraulics: [1, 1], auxiliary: 0, cabin: 2400, stick: { right: 0, aft: 0, yaw: 0 }, trim: { pitch: 0, roll: 0, yaw: 0 }, steering: false,
    gear: 0, drive: () => 0, autopilot: { on: false, throttle: false, altitude: null, heading: null, speed: null }, director: null, mode: 'missile', armed: true,
    weapon: { name: 'meteor', station: 10, count: 2, ready: true, toward: { x: 0.1, y: 0, z: -1 }, time: 20 }, zone: { least: 3000, sure: 28000, most: 62000 },
    loads: [{ station: 1, fixture: '', name: 'mica-infrared', count: 1 }, { station: 5, fixture: '', name: 'meteor', count: 1 }, { station: 8, fixture: 'pylon', name: 'tank-small', count: 1 }, { station: 14, fixture: '', name: '', count: 0 }],
    rounds: [{ name: 'meteor', time: 12, own: false }], gun: 125, shots: [], contacts: [target, { ...target, name: 'two', range: 40000, north: 40000, kind: 'unknown', chosen: false }, { ...target, name: 'friend', kind: 'friend', range: 900, north: 900, east: 0, chosen: false }], target,
    scan: { on: true, mode: 'track', half: 60 * D, middle: 0, elevation: 0, bars: 4, sweep: 5 * D, tilt: 1 * D, range: 40 * MILE }, cursor: { bearing: 0.2, range: 30000 }, threats: [{ name: 'x', letters: '18', bearing: 0.3, level: 'lock', airborne: true, place: null }, { name: 'y', letters: '6', bearing: -0.3, level: 'search', airborne: false, place: { north: 30000, east: -9000 } }],
    countermeasures: { chaff: 60, flares: 30, jamming: false }, route: [1, 2, 3].map((number) => ({ number, name: `point ${number}`, north: 30000 * number, east: 0, altitude: null })),
    steer: { number: 2, name: 'mont de', bearing: 0, range: 31 * MILE, time: 326, off: 0, altitude: 5000 }, selected: { heading: 0.5, course: 1 }, beacon: { bearing: 1, range: 90000 }, landing: null, radios: ['124.000', '243.000'], code: '7077', cautions: [], caution: false, alarm: '', own: null,
    ...more,
  }
}
const still = { speed: 0, fan: 0, heat: 0, nozzle: 0, oil: 0, flow: 0, thrust: 0, reheat: false }
const STATES: Record<string, Flight> = {
  flying: flying(),
  parked: flying({ path: null, airspeed: 0, true: 0, groundspeed: 0, mach: 0, altitude: 0, radar: 0, grounded: true, gear: 1, engines: [still, still], fuel: { inside: 0, capacity: 0, outside: 0, flow: 0, joker: 0, bingo: 0, dump: true }, hydraulics: [], loads: [], weapon: null, zone: null, contacts: [], target: null, scan: null, cursor: null, threats: [], route: [], steer: null, beacon: null, mode: 'navigation' }),
  wild: flying({ pitch: Math.PI / 2, roll: Math.PI, alpha: 3, load: 14, acceleration: 4, altitude: 24000, heading: -7, body: { forward: { x: 0, y: 1, z: 0 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 0, z: 1 } }, path: { x: 0, y: 1, z: 0 }, zone: { least: 0, sure: 0, most: 0 }, mode: 'gun', shots: [{ toward: { x: 0, y: 1, z: 0 }, range: 0 }, { toward: { x: 0, y: 1, z: 0.1 }, range: 900 }], landing: { across: 1, up: -1 }, gear: 1, alarm: 'terrain', cautions: CAUTIONS.map((name) => ({ name, level: 'warning' })) }),
}

// drawn is what a screen writes, after checking that every number handed to the canvas
// is one and that it is left as it was found.
function drawn(own: screens.Own, f: Flight, screen: screens.Screen): string[] {
  const words: string[] = [], kept: Record<string, unknown> = {}
  let depth = 0
  const canvas = new Proxy(kept, {
    get: (target, name: string) => name in target ? target[name] : (...list: unknown[]) => {
      if (list.some((v) => typeof v === 'number' && !Number.isFinite(v))) throw new Error(`${screen}: ${name}(${list})`)
      if (name === 'fillText') words.push(String(list[0]))
      depth += name === 'save' ? 1 : name === 'restore' ? -1 : 0
    },
    set: (target, name: string, value) => ((target[name] = value), true),
  })
  screens.draw(canvas as unknown as Canvas, own, f, screen)
  expect(depth).toBe(0)
  return words
}
const glass = (f: Flight, scale = 1) => {
  const words: { words: string; x: number; y: number; high: number }[] = [], sound = (...list: number[]) => { if (!list.every(Number.isFinite)) throw new Error(String(list)) }
  const pen: Pen = { line: sound, path: (all) => sound(...all), ring: sound, dot: sound, text: (said, x, y, size) => { sound(x, y, size); words.push({ words: said, x: Math.atan(x) / D, y: Math.atan(y) / D, high: Math.atan(size * CAPITAL) / D }) } }
  hud.draw(pen, f, scale)
  return words
}

describe('the screens', () => {
  it('draw every page in any state', () => {
    for (const f of Object.values(STATES))
      for (const screen of Object.keys(screens.SIZE) as screens.Screen[])
        for (const page of screens.PAGES)
          for (const menu of [null, 'left'] as const) for (const words of drawn({ ...screens.fresh(), page: { left: page, right: page }, menu }, f, screen)) expect(words, `${screen} ${page}`).not.toMatch(/NaN|undefined|Infinity|null/)
  })
  it('read as the photos do', () => {
    expect(drawn(screens.fresh(), flying(), 'left')).toEqual(expect.arrayContaining(['002 MONT DE', '31.0 NM', `TTG 5'26"`, 'GS 367 KT', 'FL 089']))
    expect(drawn(screens.fresh(), flying(), 'standby')).toEqual(expect.arrayContaining(['300', '88', '70', '24', '1013']))
    expect(drawn(screens.fresh(), flying(), 'fuel')).toEqual(expect.arrayContaining(['4760', 'FEEDERS', '12', '65']))
    expect(drawn(screens.fresh(), flying(), 'level')[0]).not.toBe('')
  })
  it('marks a rack a hit has jammed on the stores page', () => {
    const own = { ...screens.fresh(), page: { left: 'WPNS', right: 'WPNS' } } as screens.Own
    const racks = (jammed: boolean) => flying({ loads: [{ station: 3, fixture: 'at730', name: 'hammer', count: 3, jammed }, { station: 12, fixture: 'at730', name: 'hammer', count: 2 }] })
    expect(drawn(own, racks(true), 'left').filter((word) => word === 'HUNG')).toHaveLength(1)
    expect(drawn(own, racks(false), 'left')).toEqual(expect.arrayContaining(['3 AASM', '2 AASM']))
    expect(drawn(own, racks(false), 'left')).not.toContain('HUNG')
  })
  it('find each contact, page and store under a touch, and the menu elsewhere', () => {
    const own = screens.fresh(), f = flying(), at = (screen: screens.Screen, ask: string) => { const key = screens.keys(own, f, screen).find((one) => one.ask === ask)!; return screens.touch(own, f, screen, key.x + key.w / 2, key.y + key.h / 2) }
    for (const name of ['one', 'friend']) expect(at('level', `contact:${name}`)).toBe(`contact:${name}`)
    for (const ask of ['weapon:mica-infrared', 'weapon:meteor', 'weapon:gun', 'arm']) expect(at('right', ask)).toBe(ask)
    expect(screens.touch(own, f, 'left', 500, 480)).toBe('menu:left')
    expect(screens.keys(own, f, 'right').some((one) => one.ask.includes('tank'))).toBe(false)
  })
})

describe('the head-up display', () => {
  it('draws in any state', () => { for (const f of Object.values(STATES)) for (const { words } of glass(f)) expect(words).not.toMatch(/NaN|undefined|Infinity/) })
  it('stands as the photos have it', () => {
    const words = glass(flying()), at = (said: string) => words.find((one) => one.words === said)!
    expect(at('300')).toMatchObject({ x: expect.closeTo(-5.4, 1), y: expect.closeTo(-0.65, 1) })
    expect(at('24').x).toBeCloseTo(0, 1)
    expect(at('8870').x).toBeCloseTo(7.1, 1)
    for (const each of ['0.53', 'AOA  5.2', 'METEOR', 'SHOOT', 'T 12']) expect(at(each), each).toBeTruthy()
    expect([at('300').high, at('24').high, at('10').high]).toEqual([0.63, 0.5, 0.5].map((high) => expect.closeTo(high, 2))) // a capital's height, degrees
  })
  it('keeps the ladder and the target on the world however much larger than life it is drawn', () => {
    const middle = Math.tan(-5.6 * D), seen = (degrees: number, scale: number) => middle + (Math.tan(degrees * D) - middle) * scale // as the pen lays it
    const tens = (scale: number) => glass(flying({ steer: null }), scale).filter((one) => one.words === '10' && one.y < -5.6) // the pair below: larger than life, the glass takes in the ten above too
    const [near, far] = [tens(1), tens(1.6)]
    expect(far).toHaveLength(2)
    for (const k of [0, 1]) {
      expect(seen(far[k].y, 1.6)).toBeCloseTo(Math.tan(near[k].y * D), 6)
      expect(far[k].x).toBeCloseTo(near[k].x, 6) // so its bars grow with the letters
    }
    const box = (scale: number) => {
      const all: (readonly number[])[] = [], none = () => {}
      hud.draw({ line: none, path: (points) => void all.push(points), ring: none, dot: none, text: none }, flying({ target: null }), scale)
      const square = all.filter((points) => points.length === 10 && Math.abs(points[2] - points[0] - 2 * Math.tan(0.24 * D)) < 1e-9)[0]
      return [((square[0] + square[2]) / 2) * scale, middle + ((square[1] + square[5]) / 2 - middle) * scale]
    }
    expect(box(1.6)).toEqual(box(1).map((v) => expect.closeTo(v, 9)))
  })
  it('hangs a bomb\'s fall from the path, off the foot of the glass while it is below', () => {
    const drawn = (down: number) => {
      const rings: number[] = [], lines: number[][] = [], none = () => {}
      const f = flying({ mode: 'ground', path: { x: 1, y: 0, z: 0 }, body: { forward: { x: 1, y: 0, z: 0 }, right: { x: 0, y: 0, z: 1 }, up: { x: 0, y: 1, z: 0 } }, weapon: { name: 'hammer', station: 3, count: 6, ready: true, time: 9, toward: { x: Math.cos(down * D), y: -Math.sin(down * D), z: 0 } } })
      hud.draw({ line: (...at) => void lines.push(at.map((v) => Math.atan(v) / D)), path: none, ring: (_x, y) => void rings.push(Math.atan(y) / D), dot: none, text: none }, f)
      return { rings, foot: Math.min(...lines.filter(([a, , b]) => Math.abs(a) < 1e-9 && Math.abs(b) < 1e-9).map((one) => one[3])) }
    }
    expect(drawn(9).rings.some((y) => Math.abs(y + 9) < 0.01)).toBe(true)
    expect(drawn(30).rings.some((y) => y < -16.6)).toBe(false)
    expect(drawn(30).foot).toBeCloseTo(-16.2, 0)
  })
  it('lays the ladder on the world', () => {
    const tens = glass(flying({ steer: null })).filter((one) => one.words === '10')
    expect(tens.map((one) => Math.round(one.y))).toEqual([-10, -10]) // the ten above is off the glass
  })
})

// SWITCHES are the game's as engine.ts pit_wiring has them, by their positions at the start.
const SWITCHES = { master_arm: 0, gear_handle: 0, lights_landing: 1, battery: 0, generator_left: 0, generator_right: 0, auxiliary_power: 1, engine_crank: 1, sensor_radar: 2, jammer_mode: 0, canopy_switch: 1, lights_test: 1, brake_handle_twist: 0, seat_safety: 1, hook_handle: 0 }
function seat(f = flying()) {
  const held: Record<string, number> = { ...SWITCHES }, done: string[] = [], secured: Record<string, number> = { fire_left: 0, fire_right: 0 }, wires: Record<string, Wire> = {}
  for (const name of Object.keys(SWITCHES)) wires[name] = { read: () => held[name], set: (v) => void (held[name] = v) }
  for (const name of Object.keys(secured)) wires[name] = { read: () => secured[name], press: () => void (secured[name] = 1 - secured[name]) }
  for (const name of ['master_caution', 'throttle_automatic', 'upfront_identify']) wires[name] = { press: () => void done.push(name) }
  const note = (what: string) => (...list: unknown[]) => void done.push([what, ...list].join(' ').trim())
  const game: Game = { type: 'rafale', wires, act: note('act'), enter: (what, value) => { done.push(`enter ${what} ${Math.round(value * 1000) / 1000}`); return true }, clear: note('clear'), hold: note('hold'), choose: note('choose'), select: note('select'), steer: note('steer'), ground: () => 0, language: () => 'english', say: note('say'), ring: note('ring') }
  const own = station.kept(points)
  return { game, held, secured, done, own, wires: station.wired(game, own, () => f), ask: (...asked: string[]) => asked.forEach((one) => station.perform(game, own, f, one)) }
}

describe('the controls', () => {
  it('type a radio, a height, a heading and a waypoint in the pilot units', () => {
    const at = seat(), type = (what: string, digits: string) => at.ask(`type:${what}`, ...[...digits].map((one) => `digit:${one}`), 'enter')
    type('radio_one', '12450')
    type('altitude', '10000')
    type('heading', '0')
    type('waypoint', '3')
    expect(at.done).toEqual(['enter radio_one 124.5', 'enter altitude 3048', `enter heading ${Math.round(120 * D * 1000) / 1000}`, 'steer 3'])
    type('waypoint', '9')
    expect(at.own.screens.pad?.wrong).toBe(true)
  })
  it('turn the modes, the sensors and the arming', () => {
    const at = seat()
    at.ask('mode:navigation', 'mode:ground', 'mode:air', 'radar', 'jammer', 'arm', 'hold:barometric', 'throttle')
    expect(at.done).toEqual(['act mode.air', 'act mode.ground', 'hold barometric', 'throttle_automatic'])
    expect(at.held).toMatchObject({ sensor_radar: 1, jammer_mode: 4, master_arm: 1 })
  })
  it('stop and start an engine by its lever', () => {
    const at = seat()
    at.wires.engine_left.set!(0)
    expect([at.secured.fire_left, at.wires.engine_left.read!()]).toEqual([1, 0])
    at.wires.engine_left.set!(1)
    expect([at.secured.fire_left, at.held.engine_crank, at.wires.engine_left.read!()]).toEqual([0, 0, 1])
  })
  it('keep the missiles when only the tanks are let go', () => {
    const at = seat()
    at.wires.jettison.press!()
    at.own.switches.stores_select = 0 // ST2, the lowest
    at.wires.jettison.press!()
    expect(at.done).toEqual(['act jettison.tanks', 'act jettison.emergency'])
  })
  it('light the lamps', () => {
    const all = ['coaming_left_2', 'caption_8', 'gear_left', 'gear_moving', 'arm_green'], on = (more: Partial<Flight>) => [...station.lit(flying(more), all)]
    expect(on({ gear: 1 })).toEqual(['gear_left', 'arm_green'])
    expect(on({ gear: 0.5, hydraulics: [1, 0.2], caution: true, armed: false })).toEqual(['coaming_left_2', 'caption_8', 'gear_moving'])
    expect(on({ power: { battery: false, main: false } })).toEqual([])
    expect(on({ lights: { ...flying().lights, test: true } })).toEqual(all)
  })
})

describe.runIf(there)('the built cockpit', () => {
  it('has a glass for every screen, a control for every switch and a lamp for every light', () => {
    const at = seat()
    for (const one of ['level', 'left', 'right', 'keys', 'hold', 'standby', 'fuel']) expect(points.cockpit.screens, one).toHaveProperty(`display_${one}`)
    const moved = Object.keys(at.wires).filter((name) => !(name in points.joints))
    expect(moved).toEqual([])
    expect([at.own.switches.stores_select, at.own.switches.voice]).toEqual([2, 2]) // A/A and ON, each the top of its throw
  })
  it('runs the seat along its rails by the switch, and what is fixed to it', () => {
    const at = seat(), ways: number[] = [], motor: Record<string, Wire> = { seat_height: { read: () => -1, act: (way) => void ways.push(way) }, seat_bucket: { read: () => 0.4 } }
    const wires = station.wired({ ...at.game, wires: { ...at.game.wires, ...motor } }, at.own, () => flying())
    expect([wires.seat_bucket.read!(), wires.seat_height.read!()]).toEqual([0.4, 0]) // the motor running down
    wires.seat_height.act!(1)
    expect(ways).toEqual([1])
    const { seat_bucket: bucket, seat_height: lever, eject, seat_safety: safety } = points.joints
    expect([bucket.flown, bucket.keys?.[2], lever.flown, lever.positions, lever.springs]).toEqual([true, [1, 0.055], undefined, 3, [0, 2]]) // the game moves the one, a click works the other
    expect([eject.parent, safety.parent]).toEqual(['seat_bucket', 'seat_bucket'])
  })
  // a letter the engine's font lacks throws while the cockpit is fitted, and the old one is drawn with nothing said
  it('has every legend in the font', () => {
    const words = points.cockpit.legends.filter((legend) => !legend.strokes)
    expect(words.length).toBeGreaterThan(100)
    for (const { text } of words) expect(span(text), text).toBeGreaterThan(0)
  })
})
