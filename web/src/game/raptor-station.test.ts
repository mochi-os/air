// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import ts from 'typescript'
import { describe, expect, it } from 'vitest'

import type { Points } from './cockpit'
import { strokes } from './legends'
import * as hud from './raptor-hud'
import * as screens from './raptor-screens'
import * as station from './raptor-station'
import { blank, enlarged } from './seat'
import { CAPITAL, CAUTIONS, tangents, type Canvas, type Flight, type Game, type Pen, type Wire } from './station'

const D = Math.PI / 180, KNOT = 0.514444, FOOT = 0.3048, MILE = 1852, POUND = 0.45359237
const file = fileURLToPath(new URL('../assets/f22-cockpit.json', import.meta.url))
const there = existsSync(file)
interface Built { screens: Record<string, number[][]>; lamps: Record<string, unknown> }
// PLAIN stands for the points file in a clone without the model: the switches the tests below work, where each rests.
const PLAIN: Record<string, [number, number]> = { light_landing: [3, 1], light_exterior: [5, 2], light_formation: [3, 1], light_formation_level: [1, 0.6], auxiliary: [3, 0], bleed_air: [5, 2], flight_control: [2, 0], engine_select: [2, 0], zeroize: [2, 0], auxiliary_mode: [4, 3], oxygen: [2, 1], pedal_release: [2, 0] }
const points = (there ? JSON.parse(readFileSync(file, 'utf8')) : { joints: Object.fromEntries(Object.entries(PLAIN).map(([name, [positions, rest]]) => [name, { positions, rest }])), cockpit: { lamps: {} } }) as Points & { cockpit: Built; joints: Record<string, { at?: number[] }> }

// flying is the jet at 300 knots and 25,000 feet, heading 240 by the compass, with a
// target 11 miles ahead, its missiles aboard and nothing wrong.
function flying(more: Partial<Flight> = {}): Flight {
  const level = { forward: { x: 1, y: 0, z: 0 }, right: { x: 0, y: 0, z: 1 }, up: { x: 0, y: 1, z: 0 } }
  const target = { name: 'one', type: 'su57', toward: { x: 0.995, y: 0, z: 0.1 }, north: 20000, east: 2000, altitude: 6000, heading: Math.PI, speed: 250, range: 20100, closure: 480, kind: 'hostile', source: 'radar', chosen: true } as const
  return {
    ...blank(), time: 100, clock: 43200, power: { battery: true, main: true }, body: level, head: level, path: { x: 1, y: -0.05, z: 0 }, variation: 120 * D, pitch: 3 * D, alpha: 5.2 * D, grounded: false, gear: 0,
    airspeed: 300 * KNOT, true: 440 * KNOT, groundspeed: 450 * KNOT, mach: 0.74, load: 1.2, most: 7.2, altitude: 25000 * FOOT, radar: 7000, floor: 200, weight: 27000, wind: { from: 1, speed: 5 },
    engines: [0, 1].map(() => ({ speed: 0.85, fan: 0.8, heat: 600, nozzle: 0.2, oil: 300, flow: 0.3, thrust: 0.6, reheat: false })), throttles: [0.6, 0.6],
    fuel: { inside: 6000, capacity: 8165, outside: 0, flow: 0.6, joker: 2000, bingo: 1500, dump: false }, hydraulics: [1, 1],
    mode: 'missile', armed: true, weapon: { name: '120c', station: 2, count: 6, ready: true, toward: { x: 0.995, y: 0, z: 0.1 }, time: 20 }, zone: { least: 2000, sure: 21000, most: 45000 },
    loads: [1, 2, 3, 4, 5, 6, 7, 8].map((number) => ({ station: number, fixture: '', name: number === 1 || number === 8 ? '9x' : '120c', count: 1 })),
    rounds: [{ name: '120c', time: 12, own: false }], gun: 480, contacts: [target, { ...target, name: 'two', range: 40000, north: 40000, kind: 'unknown', type: '', chosen: false }, { ...target, name: 'wing', type: 'f22', kind: 'friend', range: 9000, north: -9000, east: 0, chosen: false }], target,
    scan: { on: true, mode: 'track', half: 60 * D, middle: 0, elevation: 0, bars: 4, sweep: 5 * D, tilt: 1 * D, range: 40 * MILE }, cursor: { bearing: 0.2, range: 30000 },
    threats: [{ name: 'x', letters: '57', bearing: 0.3, level: 'lock', airborne: true, place: null }, { name: 'y', letters: '6', bearing: -0.3, level: 'search', airborne: false, place: { north: 30000, east: -9000 } }],
    countermeasures: { chaff: 60, flares: 30, jamming: false }, route: [1, 2, 3].map((number) => ({ number, name: `point ${number}`, north: 30000 * number, east: 0, altitude: null })),
    steer: { number: 2, name: 'wake', bearing: 0, range: 31 * MILE, time: 326, off: 0, altitude: 5000 }, selected: { heading: 0.5, course: 1 }, beacon: { bearing: 1, range: 60000 }, radios: ['124.000', '243.000'], code: '7077',
    ...more,
  }
}
const STATES: Record<string, Flight> = {
  flying: flying(), cold: blank(),
  parked: flying({ path: null, airspeed: 0, groundspeed: 0, mach: 0, altitude: 0, radar: 0, grounded: true, gear: 1, loads: [], weapon: null, zone: null, contacts: [], target: null, scan: null, cursor: null, threats: [], route: [], steer: null, beacon: null, mode: 'navigation' }),
  wild: flying({ pitch: Math.PI / 2, roll: Math.PI, alpha: 3, load: 14, altitude: 24000, heading: -7, body: { forward: { x: 0, y: 1, z: 0 }, right: { x: 0, y: 0, z: 1 }, up: { x: -1, y: 0, z: 0 } }, path: { x: 0, y: 1, z: 0 }, zone: { least: 0, sure: 0, most: 0 }, mode: 'gun', shots: [{ toward: { x: 0, y: 1, z: 0 }, range: 0 }, { toward: { x: 0.1, y: 1, z: 0 }, range: 900 }], landing: { across: 1, up: -1 }, director: { pitch: 1, roll: 2 }, gear: 1, alarm: 'terrain', cautions: CAUTIONS.map((name) => ({ name, level: 'warning' })) }),
}
const ALL = Object.keys(screens.SIZE) as screens.Screen[], SIDES = ['left', 'right', 'lower'] as const

interface Said { words: string; x: number; y: number; size: number; colour: unknown }
// sketch is a canvas that keeps what is written on it, after checking that every number
// handed to it is one and that it is left as it was found.
function sketch(draw: (on: Canvas) => void): Said[] {
  const said: Said[] = [], kept: Record<string, unknown> = {}
  let depth = 0
  const canvas = new Proxy(kept, {
    get: (target, name: string) => name in target ? target[name] : (...list: unknown[]) => {
      if (list.some((v) => typeof v === 'number' && !Number.isFinite(v))) throw new Error(`${name}(${list})`)
      if (name === 'fillText') said.push({ words: String(list[0]), x: Number(list[1]), y: Number(list[2]), size: parseFloat(String(target.font)), colour: target.fillStyle })
      depth += name === 'save' ? 1 : name === 'restore' ? -1 : 0
    },
    set: (target, name: string, value) => ((target[name] = value), true),
  })
  draw(canvas as unknown as Canvas)
  expect(depth).toBe(0)
  return said
}
const drawn = (own: screens.Own, f: Flight, screen: screens.Screen) => sketch((on) => screens.draw(on, own, f, screen))
const words = (own: screens.Own, f: Flight, screen: screens.Screen) => drawn(own, f, screen).map((one) => one.words)
const paging = (page: screens.Page): screens.Own => ({ ...screens.fresh(), page: { left: page, right: page, lower: page } })

describe('the displays', () => {
  it('draw every page in any state, in letters the display face has', () => {
    for (const [state, f] of Object.entries(STATES))
      for (const screen of ALL)
        for (const page of screens.PAGES)
          for (const menu of [null, 'left'] as const)
            for (const one of words({ ...paging(page), menu }, f, screen)) {
              expect(one, `${state} ${screen} ${page}`).not.toMatch(/NaN|undefined|Infinity|null/)
              expect(one, `${state} ${screen} ${page}`).toMatch(/^[A-Z0-9 .:,+*/-]*$/)
            }
    for (const f of Object.values(STATES)) for (const group of screens.GROUPS) for (const number of [0, 1, 2, 3, 4, null]) for (const one of sketch((on) => screens.line(on, { ...screens.fresh(), group }, f, number))) expect(one.words).toMatch(/^[A-Z0-9 .:,+*/-]*$/)
  })
  it('say how the jet stands in the pilot units', () => {
    expect(words(screens.fresh(), flying(), 'front_right')).toEqual(expect.arrayContaining(['300', '25000', 'M 0.74', '29.92', 'HDG 240', 'G 1.2', `FUEL ${Math.round(6000 / POUND / 100) * 100}`]))
    expect(words(screens.fresh(), flying(), 'centre')).toEqual(expect.arrayContaining(['240', 'STP 2', '240 31 NM', '5:26', 'GS 450']))
    expect(words(paging('ENG'), flying(), 'left').filter((one) => one === '85')).toHaveLength(2)
    expect(words(paging('SMS'), flying(), 'left')).toEqual(expect.arrayContaining(['AIM-120C--READY', 'GUN-480', 'COOL', 'CHAFF', 'FLARE']))
    expect(words(screens.fresh(), flying(), 'front_left')).toEqual(expect.arrayContaining(['NO CAUTIONS', 'COM1 124.000', 'IFF 7077']))
  })
  it('box a legend in white where it is on, and leave it green where it is not', () => {
    const said = drawn(paging('FCS'), flying(), 'left'), colour = (one: string) => said.find((each) => each.words === one)?.colour
    expect([colour('ALRN'), colour('NOZL'), colour('FLPN')]).toEqual(['#ffffff', '#ffffff', '#3fe070'])
  })
  it('hang a missile in each bay that holds one, and leave the others empty', () => {
    const bays = (loads: Flight['loads']) => drawn(paging('SMS'), flying({ loads }), 'left').filter((one) => ['C', 'X'].includes(one.words)).map((one) => one.words)
    expect(bays(flying().loads)).toEqual(['X', 'C', 'C', 'C', 'C', 'C', 'C', 'X'])
    expect(bays(flying().loads.filter((one) => one.station !== 3 && one.station !== 8))).toEqual(['X', 'C', 'C', 'C', 'C', 'C'])
  })
  it('give each surface its own way and angle, and hide one whose key is off', () => {
    const turns: Record<string, number> = { 'rudder.left': 17, 'rudder.right': -17, 'aileron.left': 12, 'aileron.right': -7, 'trailing.left': 21, 'stabilator.left': 15, 'stabilator.right': 9 }
    const f = flying({ drive: (name) => (turns[name] ?? 0) * D }), shown = (own: screens.Own) => words(own, f, 'left')
    expect(shown(paging('FCS'))).toEqual(expect.arrayContaining(['17R', '17L', '12', '7', '15', '9']))
    expect(shown(paging('FCS'))).not.toContain('21')
    expect(shown({ ...paging('FCS'), surfaces: { aileron: false, flaperon: true, tailplane: true, nozzle: true, leading: true } })).toContain('21')
    expect(shown({ ...paging('FCS'), surfaces: { aileron: false, flaperon: true, tailplane: true, nozzle: true, leading: true } })).not.toContain('12')
  })
  it('number the wingmen from two', () => {
    const mate = (name: string) => ({ ...flying().contacts[0], name, type: 'f22', kind: 'friend' as const, chosen: false }), said = drawn(screens.fresh(), flying({ contacts: [mate('b'), mate('a')], target: null, scan: null, cursor: null, route: [], threats: [] }), 'centre')
    expect(said.filter((one) => one.colour === '#050506').map((one) => one.words).sort()).toEqual(['2', '3'])
  })
  it('list twelve cautions at a time, the warnings first, and turn the page to the one picked', () => {
    const cautions = CAUTIONS.map((name, k) => ({ name, level: k === 20 ? ('warning' as const) : ('caution' as const) })), f = flying({ cautions }), told = new Set(Object.values(screens.CAUTIONS))
    const seen = (pick: number) => drawn({ ...screens.fresh(), pick }, f, 'front_left').filter((one) => told.has(one.words))
    expect(seen(0)).toHaveLength(12)
    expect(seen(0)[0]).toMatchObject({ words: screens.CAUTIONS[CAUTIONS[20]], colour: '#ff3a40' })
    expect(seen(12)).toHaveLength(12)
    expect(seen(12).map((one) => one.words)).not.toContain(screens.CAUTIONS[CAUTIONS[20]])
  })
  it('has a checklist for every caution, each step short enough for the display', () => {
    for (const name of CAUTIONS) {
      expect(screens.STEPS[name].length, name).toBeGreaterThan(0)
      for (const one of drawn(paging('CHKL'), flying({ cautions: [{ name, level: 'caution' }] }), 'left')) if (/^\d /.test(one.words)) expect(100 + one.words.length * one.size * 0.62, one.words).toBeLessThan(740)
    }
  })
  it('keep the words beside the keys inside the glass and off each other', () => {
    for (const f of Object.values(STATES))
      for (const screen of ALL)
        for (const page of screens.PAGES)
          for (const menu of [null, ...SIDES]) {
            const at = Object.keys(screens.legends({ ...paging(page), menu }, f, screen))
            for (const key of at) expect(screens.PLACE[screen][key.split('_')[0] as screens.Edge][Number(key.split('_')[1]) - 1], `${screen} ${key}`).toBeGreaterThan(0)
            for (const [key, one] of Object.entries(screens.legends({ ...paging(page), menu }, f, screen))) expect(one!.words.length, `${screen} ${key}`).toBeLessThan(screen === 'centre' ? 7 : 6)
          }
  })
  it('take a hand on each legend and each contact', () => {
    const own = screens.fresh(), f = flying()
    for (const screen of ALL)
      for (const [key, one] of Object.entries(screens.legends(own, f, screen))) {
        const [edge, number] = key.split('_') as [screens.Edge, string], { width, height } = screens.SIZE[screen], at = screens.PLACE[screen][edge][Number(number) - 1]
        expect(screens.touch(own, f, screen, edge === 'left' ? 30 : edge === 'right' ? width - 30 : at * width, edge === 'top' ? 20 : edge === 'bottom' ? height - 20 : at * height), `${screen} ${key}`).toBe(one!.ask)
      }
    for (const one of f.contacts) {
      const at = screens.placed(own, f, screens.PLAN.centre, one.north, one.east)
      expect(screens.touch(own, f, 'centre', at.x, at.y)).toBe(`contact:${one.name}`)
    }
    expect(screens.touch(own, f, 'centre', 500, 250)).toBe('')
  })
  it('shows the systems on the ground and the stores in the air until a page is chosen', () => {
    expect(screens.paged(screens.fresh(), STATES.parked, 'lower')).toBe('SYS')
    expect(screens.paged(screens.fresh(), STATES.flying, 'lower')).toBe('SMS')
    expect(screens.paged(paging('FUEL'), STATES.parked, 'lower')).toBe('FUEL')
  })
})

const glass = (f: Flight, clutter = 0) => {
  const said: { words: string; x: number; y: number; long: number }[] = [], all: number[][] = []
  const sound = (...list: number[]) => { if (!list.every(Number.isFinite)) throw new Error(String(list)); all.push(list) }
  const pen: Pen = { line: sound, path: (list) => sound(...list), ring: sound, dot: sound, text: (one, x, y, size, align, _turn, wide = 1) => { sound(x, y, size); const long = (one.length * 0.55 * wide * Math.atan(size)) / D; said.push({ words: one, x: Math.atan(x) / D - (align === 'right' ? long / 2 : align === 'left' ? -long / 2 : 0), y: Math.atan(y) / D, long }) } }
  hud.draw(pen, f, clutter)
  return said
}
describe('the head-up display', () => {
  it('draws in any state, in letters the display face has', () => { for (const f of [...Object.values(STATES), flying({ mode: 'gun', weapon: { name: 'gun', station: 0, count: 480, ready: false, toward: null, time: Infinity } })]) for (const clutter of [0, 1, 2]) for (const one of glass(f, clutter)) expect(one.words).toMatch(/^(?!.*(NaN|undefined|Infinity))[A-Z0-9 .:/-]+$/i) })
  it('has the speed at the left, the height at the right and the heading along the top', () => {
    const said = glass(flying({ climb: 10 })), at = (one: string, side = 0) => said.find((each) => each.words === one && (side ? each.x * side > 4 : Math.abs(each.x) < 1))!
    expect(at('300', -1)).toMatchObject({ x: expect.closeTo(-6.75, 1), y: expect.closeTo(-6.1, 1) })
    const [large, small] = [at('25', 1), said.find((each) => each.words === '000')!] // a height's thousands stand larger than the rest
    expect((large.x - large.long / 2 + small.x + small.long / 2) / 2).toBeCloseTo(6.75, 1)
    expect(small.x - small.long / 2).toBeCloseTo(large.x + large.long / 2, 1)
    expect(at('240')).toMatchObject({ x: expect.closeTo(0, 1), y: expect.closeTo(1.15, 1) })
    for (const each of ['GS', '450', '0.74', '1.2', '5.2', 'ARM', 'AIM-120C 6']) expect(at(each, -1), each).toBeTruthy()
    for (const each of ['1970 FPM', 'R', '02 240/31.0']) expect(at(each, 1), each).toBeTruthy()
    expect(glass(flying({ target: null })).some((one) => one.words === '5:26')).toBe(true) // the time gives way to the reach scale
    for (const each of ['SHOOT', 'T 12']) expect(at(each), each).toBeTruthy()
  })
  it('lays the ladder on the world, numbered at the port end, below the horizon with a minus', () => {
    const tens = glass(flying({ steer: null, target: null, contacts: [] })).filter((one) => /^-?10$/.test(one.words))
    expect(tens.map((one) => [one.words, Math.round(one.x), Math.round(one.y)])).toEqual([['-10', -3, -10]]) // the ten above is off the glass
  })
  it('keeps the ladder\'s numbers off the heading\'s, whatever the pitch', () => {
    const numbers = new Set<string>()
    for (let pitch = -30; pitch <= 30; pitch += 0.25) {
      const s = Math.sin(pitch * D), c = Math.cos(pitch * D), body = { forward: { x: c, y: s, z: 0 }, right: { x: 0, y: 0, z: 1 }, up: { x: -s, y: c, z: 0 } }
      const said = glass(flying({ body, path: null, target: null, contacts: [] })), scale = said.filter((one) => /^[0-9]{2}$/.test(one.words) && Math.abs(one.y - 1.15) < 0.01)
      expect(scale).toHaveLength(2) // 230 and 250 either side of the boxed 240
      for (const one of said.filter((one) => /^-?[0-9]{1,2}$/.test(one.words) && Math.abs(one.x) < 4 && !scale.includes(one))) {
        numbers.add(one.words)
        for (const other of scale) expect(Math.abs(one.x - other.x) > (one.long + other.long) / 2 || Math.abs(one.y - other.y) > 0.52, `${one.words} on ${other.words} at ${pitch}`).toBe(true)
      }
    }
    expect(numbers.size).toBeGreaterThan(10)
  })
  it('breaks the horizon and the ladder round the readings, whatever the pitch and bank', () => {
    let cut = 0
    for (const state of [{}, { target: null }, { target: null, mode: 'navigation', weapon: null }, { target: null, radar: null }] as Partial<Flight>[])
      for (const roll of [0, 25, -60, 90]) for (let pitch = -30; pitch <= 30; pitch += 0.5) {
        const s = Math.sin(pitch * D), c = Math.cos(pitch * D), lean = Math.cos(roll * D), side = Math.sin(roll * D), up = { x: -s, y: c, z: 0 }
        const body = { forward: { x: c, y: s, z: 0 }, right: { x: -up.x * side, y: -up.y * side, z: lean }, up: { x: up.x * lean, y: up.y * lean, z: side } }
        const lines: number[][] = [], rows: { words: string; x: number; y: number; long: number }[] = [], angle = (v: number) => Math.atan(v) / D
        const f = flying({ ...state, body, path: null, contacts: [], rounds: [] })
        hud.draw({ line: (...list) => void lines.push(list.map(angle)), path: () => {}, ring: () => {}, dot: () => {}, text: (words, x, y, size, align, turn, wide = 1) => {
          const long = words.length * 0.55 * wide * angle(size), one = { words, x: angle(x) + (align === 'left' ? long / 2 : align === 'right' ? -long / 2 : 0), y: angle(y), long }
          if (!turn && one.y < -8 && Math.abs(one.x) > 4) rows.push(one)
        } }, f)
        expect(rows.length).toBeGreaterThan(7)
        cut += lines.length
        for (const [x0, y0, x1, y1] of lines) for (let k = 0; k <= 40; k++) {
          const x = x0 + ((x1 - x0) * k) / 40, y = y0 + ((y1 - y0) * k) / 40
          for (const one of rows) if (Math.abs(x - one.x) < one.long / 2 && Math.abs(y - one.y) < 0.3) throw new Error(`a line on ${one.words} at ${pitch}, banked ${roll}`)
        }
      }
    expect(cut).toBeGreaterThan(5000)
  })
  it('points the approach at the beam, the wind the way it blows and the bracket at the speed to fly', () => {
    const lines = (more: Partial<Flight>) => {
      const all: number[][] = [], path = (list: readonly number[]) => void all.push(list.map((v) => Math.atan(v) / D))
      hud.draw({ line: (...list) => path(list), path, ring: (x, y) => path([x, y]), dot: () => {}, text: () => {} }, flying({ mode: 'navigation', gear: 1, target: null, contacts: [], ...more }), 0)
      return all
    }
    const marker = -Math.atan(0.05) / D, rings = (landing: Flight['landing']) => lines({ landing }).filter((l) => l.length === 2)
    const [port, starboard, low, high] = rings({ across: 1 * D, up: -0.35 * D }) // right of the line and under the path
    expect([port[0], starboard[0], low[1] - marker, high[1] - marker].map(Math.round)).toEqual([-1, 1, -1, 1])
    for (const one of [port, starboard]) expect(one[1] - marker).toBeCloseTo(1, 1) // so the path lies above, at one dot of its two
    for (const one of [low, high]) expect(one[0]).toBeCloseTo(-0.8, 1) // and the line to port
    expect(rings(null)).toHaveLength(0)
    const arrow = (from: number, heading: number) => lines({ wind: { from, speed: 15 }, heading }).find((l) => l.length === 4 && Math.abs((l[0] + l[2]) / 2 + 5.9) < 0.01 && Math.abs((l[1] + l[3]) / 2 + 2) < 0.01)!
    const [head, aside] = [arrow(1, 1), arrow(1 + Math.PI / 2, 1)] // from ahead, and from the right
    expect(head[3]).toBeLessThan(head[1])
    expect(aside[2]).toBeLessThan(aside[0])
    const bracket = (alpha: number) => { const l = lines({ alpha: alpha * D }).find((one) => one.length === 8 && one[2] === one[4] && one[0] > 0.9 && one[0] < 1.1)!; return (l[3] + l[5]) / 2 - marker }
    expect(bracket(hud.ONSPEED)).toBeCloseTo(0, 1)
    expect(bracket(hud.ONSPEED - 2)).toBeCloseTo(2, 1) // the nose still to be raised to it
  })
  // The game cuts the symbols to the plate's outline within the points file's window (engine.ts pit_hud).
  it.skipIf(!there)('keeps every number and word of its scales where the glass is seen clear', () => {
    const { eye, combiner, window } = points.cockpit as unknown as { eye: number[]; combiner: number[][][]; window: { rise: number; floor: number; side: number }[] }
    const row = window.find((one) => one.rise === 0)!, right = combiner.flat().filter((one) => one[2] > 0).sort((a, b) => a[1] - b[1])
    const angle = (across: number, one: number[]) => Math.atan(across / (one[0] - eye[0])) / D // each at its own distance, since the glass leans
    const half = (y: number) => { // degrees to the side at y degrees up
      const k = right.findIndex((one) => angle(one[1] - eye[1], one) >= y)
      if (k < 1) return 0
      const [[x0, y0], [x1, y1]] = [right[k - 1], right[k]].map((one) => [angle(Math.min(row.side, one[2]), one), angle(one[1] - eye[1], one)])
      return x0 + ((x1 - x0) * (y - y0)) / (y1 - y0)
    }
    const next = right.findIndex((one) => one[1] >= row.floor), [low, high] = [right[next - 1], right[next]], share = (row.floor - low[1]) / (high[1] - low[1])
    const floor = angle(row.floor - eye[1], low.map((v, k) => v + share * (high[k] - v)))
    expect(floor).toBeCloseTo(-15.6, 1) // as seen in the game
    for (const f of [STATES.flying, flying({ target: null }), flying({ load: -2.4, alpha: 25 * D, mach: 1.62, altitude: 58000 * FOOT, airspeed: 1100 * KNOT, climb: 200 })]) {
      const scales = glass({ ...f, contacts: [], path: null }).filter((one) => !/^-?[0-9]{1,2}$/.test(one.words) || Math.abs(one.x) > 5) // but for the ladder's and the heading's, which come and go at the edge
      expect(scales.length).toBeGreaterThan(9)
      for (const one of scales) {
        for (const edge of [-0.25, 0.25]) expect(Math.abs(one.x) + one.long / 2, `${one.words} to the side`).toBeLessThan(half(one.y + edge))
        expect(one.y - 0.3, `${one.words} down`).toBeGreaterThan(floor)
      }
    }
  })
  it('is drawn larger than life with what lies on the world still on it, and the rest grown', () => {
    const scale = 1.7, { middle } = hud.LEGIBLE
    const f = flying({ mode: 'gun', weapon: { name: 'gun', station: 0, count: 480, ready: true, toward: { x: 1, y: -0.03, z: 0.02 }, time: 1 }, shots: [{ toward: { x: 1, y: -0.02, z: 0.01 }, range: 300 }, { toward: { x: 1, y: -0.06, z: 0.03 }, range: 700 }] })
    const shapes = (times: number) => { // every shape as the eye meets it, in tangents
      const seen = (x: number, y: number) => [x * times, middle + (y - middle) * times], lines: number[][] = [], rings: number[][] = [], letters: { words: string; y: number; size: number }[] = []
      const path = (list: readonly number[]) => void lines.push(Array.from({ length: list.length / 2 }, (_, k) => seen(list[2 * k], list[2 * k + 1])).flat())
      hud.draw({ line: (...list) => path(list), path, ring: (x, y, r) => void rings.push([...seen(x, y), r * times]), dot: () => {}, text: (words, x, y, size) => void letters.push({ words, y: seen(x, y)[1], size: size * times }) }, f, 0, times)
      return { lines, rings, letters }
    }
    const once = shapes(1), large = shapes(scale), same = (a: number[], b: number[]) => a.length === b.length && a.every((v, k) => Math.abs(v - b[k]) < 1e-9)
    const place = tangents(f.body, f.target!.toward), aim = tangents(f.body, f.weapon!.toward!), way = tangents(f.body, f.path!)
    for (const { rings, lines } of [once, large]) {
      expect(lines.filter((l) => l.length === 4 && [l[1], l[3]].every((v) => Math.abs(v - way.y) < 1e-9) && Math.abs(l[0]) < Math.abs(l[2])).length).toBeGreaterThan(1) // the marker's wings
      expect(rings.some(([x, y]) => same([x, y], [aim.x, aim.y]))).toBe(true) // the gun's ring
      expect(lines.some((l) => l.length === 4 && same([(l[0] + l[2]) / 2, (l[1] + l[3]) / 2], [0, 0]) && l[1] === l[3])).toBe(true) // the gun's line
      expect(lines.some((l) => l.length === 8 && same([l[0], l[1]], [l[6], l[7]]) && Math.abs(l[4] - place.x) < 1e-9 && Math.abs((l[1] + l[5]) / 2 - place.y) < 1e-9)).toBe(true) // the target
      expect(lines.filter((l) => l.length === 4 && Math.abs(l[1]) < 1e-9 && Math.abs(l[3]) < 1e-9 && Math.abs(l[2] - l[0]) > 0.02).length).toBeGreaterThan(1) // the horizon, broken round the dials
    }
    const wing = (list: number[][]) => list.filter((l) => l.length === 4 && l[1] < -0.01 && l[3] < -0.055 && l[1] > -0.03 && l[3] > -0.07 && l[0] !== l[2]).map((l) => l.map((v) => Math.round(v * 1e9))) // what a wing spans at the range is an angle
    expect(wing(once.lines).length).toBeGreaterThan(1)
    expect(wing(large.lines)).toEqual(wing(once.lines))
    for (const { letters } of [once, large]) expect(Math.abs(letters.find((one) => one.words === '-10')!.y + Math.tan(10 * D))).toBeLessThan(0.02)
    for (const one of once.letters) expect(large.letters.some((other) => other.words === one.words && Math.abs(other.size - one.size * scale) < 1e-9), one.words).toBe(true)
  })
  it('stands in the HUD view about twice as large, whole within the picture', () => {
    const { symbols } = station.start(seat().game, points), focal = 380 / Math.tan(30 * D), scale = enlarged(symbols!, 760, focal)
    const sizes: number[] = [] // of every word it draws, in every state here
    for (const f of Object.values(STATES)) for (const clutter of [0, 1, 2]) hud.draw({ line: () => {}, path: () => {}, ring: () => {}, dot: () => {}, text: (_words, _x, _y, size) => void sizes.push(size * CAPITAL) }, f, clutter)
    expect(hud.LEGIBLE.letter).toBeCloseTo(Math.min(...sizes), 6)
    expect(scale * Math.min(...sizes) * focal).toBeGreaterThan(7) // css px, from 4 at life size
    for (const edge of [hud.FIELD.top, hud.FIELD.bottom]) expect(Math.abs(hud.LEGIBLE.middle + (edge - hud.LEGIBLE.middle) * scale)).toBeLessThan(Math.tan(30 * D))
  })
  it('keeps its needles clear of the numbers they turn about', () => {
    for (const engaged of [false, true]) for (let k = 0; k < 40; k++) {
      const f = flying({ airspeed: (1000 + k * 2.5) * KNOT, altitude: (50000 + k * 25) * FOOT }), lines: number[][] = [], numbers: { x: number; y: number; wide: number; tall: number }[] = []
      f.autopilot = { ...f.autopilot, on: engaged, throttle: engaged, altitude: engaged ? f.altitude : null }
      const deg = (v: number) => Math.atan(v) / D, path = (list: readonly number[]) => void lines.push(list.map(deg))
      hud.draw({ line: (...list) => path(list), path, ring: () => {}, dot: () => {}, text: (words, x, y, size, align, _turn, wide = 1) => { const long = words.length * 0.55 * wide * deg(size); numbers.push({ x: deg(x) - (align === 'right' ? long / 2 : 0), y: deg(y), wide: long / 2, tall: (CAPITAL * deg(size)) / 2 }) } }, f, 2)
      for (const [middle, radius] of [[-6.75, 1.05], [6.75, 1.45]]) {
        const parts = numbers.filter((one) => Math.hypot(one.x - middle, one.y + 6.1) < 0.9)
        expect(parts).toHaveLength(middle < 0 ? 1 : 2)
        const needles = lines.filter((l) => l.length === 4 && [0, 2].every((i) => Math.hypot(l[i] - middle, l[i + 1] + 6.1) < radius))
        expect(needles).toHaveLength(1)
        const [x1, y1, x2, y2] = needles[0]
        expect(Math.hypot(x2 - x1, y2 - y1)).toBeGreaterThan(0.13)
        for (const { x, y, wide, tall } of parts) for (let i = 0; i <= 20; i++) {
          const across = Math.abs(x1 + ((x2 - x1) * i) / 20 - x), over = Math.abs(y1 + ((y2 - y1) * i) / 20 - y)
          expect(across > wide + 0.02 || over > tall + 0.05, `${k}: ${across} across, ${over} up`).toBe(true)
        }
      }
    }
  })
  it('takes the clutter off step by step, and never the flight', () => {
    const radar = (clutter: number) => glass(flying(), clutter).some((one) => one.words === 'R')
    expect([radar(0), radar(1)]).toEqual([true, false])
    const bare = glass(flying(), 2).map((one) => one.words)
    expect(bare).toEqual(expect.arrayContaining(['300', '25', '000']))
    expect(bare).not.toContain('SHOOT')
  })
})

// SWITCHES are the game's as engine.ts pit_wiring has them, by their positions at the start.
const SWITCHES = { master_arm: 0, gear_handle: 0, lights_landing: 1, lights_formation: 0, lights_position: 1, lights_strobe: 0, lights_mode: 1, battery: 0, generator_left: 0, generator_right: 0, auxiliary_power: 1, bleed_air: 2, engine_crank: 1, sensor_radar: 2, jammer_mode: 0, canopy_switch: 1, lights_test: 1, brake_handle: 0, brake_handle_twist: 0, seat_safety: 1, fuel_probe: 1, fuel_dump: 1, fuel_external_wing: 1, fuel_external_centre: 1, flap: 0, generator_tie: 0, identification_keys: 1, recorder_mode: 2, symbology_reject: 0, symbology_brightness: 1 }
function seat(f = flying()) {
  const held: Record<string, number> = { ...SWITCHES }, done: string[] = [], secured: Record<string, number> = { fire_left: 0, fire_right: 0 }, wires: Record<string, Wire> = {}
  for (const name of Object.keys(SWITCHES)) wires[name] = { read: () => held[name], set: (v) => void (held[name] = v) }
  for (const name of Object.keys(secured)) wires[name] = { read: () => secured[name], press: () => void (secured[name] = 1 - secured[name]) }
  for (const name of ['master_caution', 'throttle_automatic', 'upfront_identify', 'extinguisher', 'gear_silence', 'dispenser_remote', 'flight_reset']) wires[name] = { press: () => void done.push(name) }
  const note = (what: string) => (...list: unknown[]) => void done.push([what, ...list].join(' ').trim())
  const game: Game = { type: 'f22', wires, act: note('act'), enter: (what, value) => { done.push(`enter ${what} ${Math.round(value * 1000) / 1000}`); return true }, clear: note('clear'), hold: note('hold'), choose: note('choose'), select: note('select'), steer: note('steer'), ground: () => 0, language: () => 'english', say: note('say'), ring: note('ring') }
  const own = station.kept(points)
  return { game, held, secured, done, own, wires: station.wired(game, own, () => f), ask: (...asked: string[]) => asked.forEach((one) => station.perform(game, own, f, one)) }
}

describe('the controls', () => {
  it('type a radio, a height, a heading, a setting, fuel and a waypoint in the pilot units', () => {
    const at = seat(), keys = (...names: string[]) => names.forEach((name) => at.wires[name].press!())
    const type = (group: string, line: number, digits: string) => keys(group, `line_${line}`, ...[...digits].map((one) => `digit_${one}`), 'enter')
    type('radio_first', 1, '12450')
    type('altitude', 1, '500')
    type('navigation', 3, '0')
    type('altitude', 3, '2992')
    type('other', 1, '4000')
    type('steerpoint', 1, '3')
    expect(at.done).toEqual(['enter radio_one 124.5', 'enter floor 152.4', `enter heading ${Math.round(120 * D * 1000) / 1000}`, `enter pressure ${Math.round(2992 * 338.639) / 1000}`, `enter bingo ${Math.round(4000 * POUND * 1000) / 1000}`, 'steer 3'])
    type('steerpoint', 1, '9')
    expect(at.own.screens.entry?.wrong).toBe(true)
    keys('clear', 'clear')
    expect(at.own.screens.entry).toBeNull()
  })
  it.runIf(there)('raise and lower the seat by its switch, thrown while the motor runs, the eye riding the bucket up its leaning rails', () => {
    const joints = points.joints as Record<string, { flown?: boolean; springs?: number[]; axis: number[]; keys: number[][] }>
    expect([joints.seat_height.flown, joints.seat_height.springs, joints.seat_bucket.flown]).toEqual([undefined, [0, 2], true]) // a click works the one and only the game moves the other
    const at = seat(), motor = { aim: 0, lift: 0 }
    Object.assign(at.game.wires, { seat_height: { read: () => Math.sign(motor.aim - motor.lift), act: (way: number) => void (motor.aim += way) }, seat_bucket: { read: () => motor.lift } })
    expect(at.wires.seat_height.read!()).toBe(1)
    at.wires.seat_height.act!(1)
    expect(at.wires.seat_height.read!()).toBe(2)
    motor.lift = 1
    expect([at.wires.seat_height.read!(), at.wires.seat_bucket.read!()]).toEqual([1, 1])
    at.wires.seat_height.act!(-1)
    expect(at.wires.seat_height.read!()).toBe(0)

    const text = readFileSync(new URL('./engine.ts', import.meta.url), 'utf8'), part = text.slice(text.indexOf('\nconst SEAT_RATE='), text.indexOf('\n// seat_move runs'))
    const stand = new Function('PIT_NEW_POINTS', 'lift', `${ts.transpileModule(part, { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText}
      const g={ userData:{ design:{ x:7, y:1 }, eye:{ x:7, y:1 } } }; seat_lift=lift; seat_stand(g); return g.userData.eye;`) as (p: unknown, lift: number) => { x: number; y: number }
    for (const lift of [-1, 0, 1]) {
      const eye = stand(points, lift)
      expect(eye.x).toBeCloseTo(7 - lift * 0.0143, 4)
      expect(eye.y).toBeCloseTo(1 + lift * 0.0619, 4)
    }
  })
  it('turn the modes, the sensors, the arming and the autopilot', () => {
    const at = seat()
    at.ask('mode:navigation', 'mode:air', 'radar', 'jammer', 'arm', 'hold:barometric', 'throttle', 'target:1', 'step:1', 'step:-1', 'range:1', 'weapon:9x', 'clutter')
    expect(at.done).toEqual(['act mode.air', 'hold barometric', 'throttle_automatic', 'choose two', 'steer 3', 'steer 1', 'act range.up', 'select 9x'])
    expect(at.held).toMatchObject({ sensor_radar: 1, jammer_mode: 4, master_arm: 1, symbology_reject: 1 })
  })
  it('do what the words beside each display key say', () => {
    const at = seat()
    for (const screen of ALL) for (const key of Object.keys(screens.legends(at.own.screens, flying(), screen))) expect(at.wires[`display_${screen}_${key}`]?.press, `${screen} ${key}`).toBeTruthy()
    at.wires.display_front_left_bottom_1.press!()
    expect(at.own.screens.page.left).toBe('CHKL')
    at.wires.display_right_top_1.press!()
    expect(at.own.screens.menu).toBe('right')
    at.wires.display_right_left_5.press!()
    expect([at.own.screens.menu, at.own.screens.page.right]).toEqual([null, 'ENG'])
    at.wires.display_right_bottom_5.press!()
    at.wires.display_right_left_3.press!()
    expect([at.own.screens.page.right, at.own.screens.surfaces]).toEqual(['FCS', { aileron: true, flaperon: true, tailplane: true, nozzle: true, leading: true }])
  })
  it('run each switch the way its legend stands, against the game its own way', () => {
    const at = seat(), set = (name: string, v: number) => { at.wires[name].set!(v); return at.wires[name].read!() }
    expect([at.wires.master_arm.read!(), set('master_arm', 0), at.held.master_arm, set('master_arm', 1), at.held.master_arm]).toEqual([1, 0, 1, 1, 0])
    expect([at.wires.gear.read!(), set('gear', 0), at.held.gear_handle]).toEqual([1, 0, 1])
    expect([set('light_landing', 0), at.held.lights_landing, set('light_landing', 1), at.held.lights_landing, set('light_landing', 2)]).toEqual([0, 0, 1, 1, 2])
    expect([at.wires.battery.read!(), set('battery', 0), at.held.battery]).toEqual([1, 0, 1])
    expect([at.wires.auxiliary.read!(), set('auxiliary', 1), at.held.auxiliary_power, set('auxiliary', 2), at.held.auxiliary_power, set('auxiliary', 1), at.held.auxiliary_power, set('auxiliary', 0), at.held.auxiliary_power]).toEqual([0, 1, 1, 2, 0, 1, 0, 0, 1])
    set('auxiliary', 2)
    at.held.auxiliary_power = 1 // run down by itself, the switch lets go
    expect(at.wires.auxiliary.read!()).toBe(0)
    expect([0, 1, 2, 3, 4].map((v) => [set('bleed_air', v), at.held.bleed_air])).toEqual([[0, 0], [1, 3], [2, 2], [3, 1], [4, 0]])
    expect([set('canopy_switch', 2), at.held.canopy_switch, set('canopy_switch', 0), at.held.canopy_switch]).toEqual([2, 0, 0, 2])
    expect([0, 1, 2, 3, 4].map((v) => [set('light_exterior', v), at.held.lights_position, at.held.lights_strobe])).toEqual([[0, 0, 1], [1, 0, 0], [2, 1, 0], [3, 1, 1], [4, 1, 1]])
    expect([set('refuel_door', 1), at.held.fuel_probe, set('brake_parking', 1), at.held.brake_handle_twist, set('lighting_night', 0), at.held.lights_mode]).toEqual([1, 0, 1, 1, 0, 0])
    expect([at.wires.fuel_dump.read!(), set('fuel_dump', 1), at.held.fuel_dump, set('fuel_transfer', 1), at.held.fuel_external_wing, at.held.fuel_external_centre, set('fuel_transfer', 0), at.held.fuel_external_wing]).toEqual([0, 1, 0, 1, 2, 2, 0, 1])
    expect([at.wires.flaps_alternate.read!(), set('flaps_alternate', 0), at.held.flap, set('flaps_alternate', 1), at.held.flap]).toEqual([1, 0, 2, 1, 0])
  })
  it('light the formation strips as far as the knob on top of theirs, or full', () => {
    const at = seat(), { light_formation: base, light_formation_level: level } = at.wires
    expect(base.read!()).toBe(0)
    base.set!(1)
    expect([base.read!(), at.held.lights_formation]).toEqual([1, level.read!()])
    level.set!(0.3)
    expect(at.held.lights_formation).toBe(0.3)
    base.set!(2)
    level.set!(0.5)
    expect([base.read!(), at.held.lights_formation]).toEqual([2, 1])
    base.set!(0)
    level.set!(0.9)
    expect([base.read!(), at.held.lights_formation]).toEqual([0, 0])
  })
  it('turn over the engine the lever picks, test the lamps, look the flight controls over and wipe the codes', () => {
    const at = seat(), { wires, held, done } = at
    wires.engine_motor.press!()
    expect(held.engine_crank).toBe(0)
    wires.engine_select.set!(1)
    wires.engine_motor.press!()
    expect(held.engine_crank).toBe(2)
    wires.lamp_test.set!(0)
    expect(held.lights_test).toBe(1)
    wires.lamp_test.set!(2)
    expect(held.lights_test).toBe(0)
    wires.flight_control.set!(0) // its guard shut over a switch never thrown
    wires.flight_control.set!(1)
    expect(done).toEqual([])
    wires.flight_control.set!(0)
    expect(done).toEqual(['flight_reset'])
    wires.auxiliary_generator.set!(1)
    expect(held.generator_tie).toBe(1)
    wires.zeroize.set!(1)
    expect(held.identification_keys).toBe(2)
    wires.zeroize.set!(0)
    expect(held.identification_keys).toBe(1)
    wires.recorder.press!()
    expect(held.recorder_mode).toBe(1)
    wires.recorder.press!()
    expect(held.recorder_mode).toBe(2)
  })
  it('go through the pages and the steerpoints by the rockers of the control panel', () => {
    const at = seat()
    at.wires.page.act!(-1)
    expect(at.own.screens.group).toBe(screens.GROUPS[1])
    at.wires.page.act!(1)
    at.wires.page.act!(1)
    expect(at.own.screens.group).toBe(screens.GROUPS[screens.GROUPS.length - 1])
    at.wires.step.act!(1)
    at.wires.step.act!(-1)
    expect(at.done).toEqual(['steer 3', 'steer 1'])
  })
  it('tune the auxiliary radio within its band, by frequency and by preset', () => {
    const at = seat(), mode = (v: number) => at.wires.auxiliary_mode.set!(v), turn = (knob: number, way: number, times = 1) => { for (let k = 0; k < times; k++) at.wires[`auxiliary_tune_${knob}`].act!(way) }
    expect(station.readout(at.own)).toBe('243.000')
    mode(1)
    turn(1, 1)
    turn(2, -1)
    turn(3, 1, 3)
    expect(station.readout(at.own)).toBe('252.075')
    turn(1, 1, 15)
    expect(station.readout(at.own)).toBe('227.075') // round past the top of the band
    mode(2)
    turn(3, -1)
    expect(station.readout(at.own)).toBe('CH 20')
    mode(3)
    expect(station.readout(at.own)).toBe('243.000')
  })
  it('cut an engine off by its fire light and let it run again', () => {
    const at = seat()
    at.wires.fire_right.press!()
    expect([at.secured.fire_right, at.secured.fire_left, at.done]).toEqual([1, 0, ['extinguisher']])
    at.wires.fire_right.press!()
    expect([at.secured.fire_right, at.done]).toEqual([0, ['extinguisher']])
  })
})

describe('the station', () => {
  const still = { speed: 0, fan: 0, heat: 0, nozzle: 0, oil: 0, flow: 0, thrust: 0, reheat: false }
  it('starts its engines one after the other, and only with air, fuel and the lever out of cutoff', () => {
    const starting = (more: Partial<Flight>) => { const at = seat(), f = flying({ auxiliary: 1, engines: [still, still], throttles: [0, 0], ...more }); station.start(at.game, points).step!(f, 0.02); return at.held.engine_crank }
    expect(starting({})).toBe(0)
    expect(starting({ engines: [flying().engines[0], still] })).toBe(2)
    expect(starting({ engines: flying().engines })).toBe(1)
    expect(starting({ auxiliary: 0.9 })).toBe(1)
    expect(starting({ throttles: [-0.1, -0.1] })).toBe(1)
    expect(starting({ fuel: { ...flying().fuel, inside: 0 } })).toBe(1)
  })
  it('lights a wheel only once it is locked, and the handle while they move', () => {
    const all = ['wheel_nose', 'wheel_left', 'wheel_right', 'gear_handle', 'fire_left'], own = station.kept(points), on = (more: Partial<Flight>) => [...station.lit(own, flying(more), all)].sort()
    expect(on({})).toEqual([])
    expect(on({ gear: 0.5 })).toEqual(['gear_handle'])
    expect(on({ gear: 1 })).toEqual(['wheel_left', 'wheel_nose', 'wheel_right'])
    expect(on({ gear: 1, cautions: [{ name: 'gear_left', level: 'caution' }, { name: 'engine_fire_left', level: 'warning' }] })).toEqual(['fire_left', 'gear_handle', 'wheel_nose', 'wheel_right'])
    expect(on({ power: { battery: false, main: false }, gear: 1 })).toEqual([])
    const flow = (time: number) => [...station.lit(own, flying({ time }), ['oxygen_flow'])].length
    expect([flow(0.5), flow(2), flow(4.5)]).toEqual([1, 0, 1]) // with each breath
    own.switches.oxygen = 0
    expect(flow(0.5)).toBe(0)
  })
  it('keeps the two displays up front on the battery alone', () => {
    const made = station.start(seat().game, points), lit = made.faces.filter((one) => one.bright!(flying({ power: { battery: true, main: false } })) > 0).map((one) => one.glass)
    expect(lit).toEqual(['display_front_left', 'display_front_right', ...[1, 2, 3, 4, 5, 'scratch'].map((one) => `controller_${one}`), 'auxiliary_frequency'])
    expect(made.faces.every((one) => one.bright!(flying()) === 1)).toBe(true)
    expect(made.faces.some((one) => one.bright!(blank()) > 0)).toBe(false)
  })
})

// IDLE are the controls that move and do nothing: what they work is not in the game.
const IDLE = ['aft_automatic', 'armrest', 'cabin_air', 'cabin_pressure', 'cabin_temperature', 'chute_manual', 'communications', 'communications_auxiliary', 'defog', 'display_centre_contrast', 'display_front_left_select', 'display_front_right_select', 'display_left_contrast', 'display_lower_contrast', 'display_management_lateral', 'display_management_vertical', 'display_right_contrast', 'expand', 'hook', 'lock_release', 'mark', 'master_mode', 'oxygen_mixture', 'oxygen_supply', 'oxygen_test', 'refuel_light', 'throttle_alternate', 'throttle_radio_lateral', 'throttle_radio_vertical', 'throttle_sensor_lateral', 'throttle_sensor_vertical', 'throttle_zoom', 'volume_ground', 'volume_intercom', 'volume_voice']
// OWN are those that work the cockpit alone: its displays' brightness, the auxiliary radio, the oxygen's light, the lever that picks an engine to turn over, the guards the engine holds a switch by, and the pedals' reach.
const OWN = ['controller_brightness', ...['centre', 'left', 'right', 'lower', 'front_left', 'front_right'].map((one) => `display_${one}_bright`), 'auxiliary_bright', 'auxiliary_mode', 'auxiliary_tune_1', 'auxiliary_tune_2', 'auxiliary_tune_3', 'engine_select', 'oxygen', 'page', 'auxiliary_generator_guard', 'flight_control_guard', 'throttle_alternate_guard', 'zeroize_guard', 'pedal_adjust', 'pedal_release']
describe.skipIf(!there)('the model', () => {
  it('has the glass each display is drawn on, as it is shaped, and every lamp', () => {
    const made = station.start(seat().game, points)
    expect(made.faces.map((one) => one.glass).sort()).toEqual(Object.keys(points.cockpit.screens).sort())
    for (const one of made.faces) {
      const [a, b, , d] = points.cockpit.screens[one.glass], long = (p: number[], q: number[]) => Math.hypot(...p.map((v, k) => q[k] - v))
      expect(long(a, b) / long(a, d) / (one.width / one.height), one.glass).toBeCloseTo(1, 1)
    }
    expect([...made.lamps!(flying({ lights: { ...flying().lights, test: true } }))].sort()).toEqual(Object.keys(points.cockpit.lamps).sort())
  })
  it('has each key beside a display where its words are drawn', () => {
    const raw = readFileSync(file.replace(/json$/, 'glb')), { nodes } = JSON.parse(raw.subarray(20, 20 + raw.readUInt32LE(12)).toString()) as { nodes: { name: string; translation?: number[] }[] }
    const stands = Object.fromEntries(nodes.map((one) => [one.name, one.translation ?? [0, 0, 0]]))
    const less = (p: number[], q: number[]) => p.map((v, k) => v - q[k]), dot = (p: number[], q: number[]) => p.reduce((sum, v, k) => sum + v * q[k], 0)
    let count = 0
    for (const [screen, edges] of Object.entries(screens.PLACE)) {
      const [corner, across, , down] = points.cockpit.screens[`display_${screen}`]
      for (const [edge, places] of Object.entries(edges))
        places.forEach((place, k) => {
          const name = `display_${screen}_${edge}_${k + 1}`, along = less(edge === 'top' || edge === 'bottom' ? across : down, corner)
          expect(dot(less(stands[name], corner), along) / dot(along, along), name).toBeCloseTo(place, 2)
          count++
        })
    }
    expect(count).toBe(86)
  })
  // cockpit.ts lights a lamp's words alone where they light in its own colour, which on a red key would be red on red.
  it('lights each fire light red, its words white on it', () => {
    const lamps = Object.keys(points.cockpit.lamps).filter((name) => name.startsWith('fire_'))
    expect(lamps).toHaveLength(4)
    for (const name of lamps) {
      expect(points.cockpit.lamps[name].colour, name).toBe('red')
      expect([...new Set(points.cockpit.legends.filter((one: { lamp?: string }) => one.lamp === name).map((one: { colour?: string }) => one.colour))], name).toEqual(['white'])
    }
  })
  it('is lettered in characters the painted face has', () => {
    expect(points.cockpit.legends.length).toBeGreaterThan(50)
    for (const one of points.cockpit.legends) expect(() => strokes(one.text), one.text).not.toThrow()
  })
  it('has a key for every legend beside a display, and work for every key', () => {
    const at = seat()
    for (const screen of ALL) {
      const joints = Object.keys(points.joints).filter((name) => new RegExp(`^display_${screen}_(top|right|bottom|left)_\\d$`).test(name))
      expect(joints.length, screen).toBeGreaterThan(2)
      for (const name of joints) expect(at.wires[name]?.press, name).toBeTruthy()
    }
    for (const f of Object.values(STATES)) for (const screen of ALL) for (const page of screens.PAGES) for (const menu of [null, ...SIDES]) for (const key of Object.keys(screens.legends({ ...paging(page), menu }, f, screen))) expect(points.joints[`display_${screen}_${key}`], `${screen} ${key}`).toBeTruthy()
  })
  it('ties every control to the game but those with nothing to work', () => {
    let touched = 0
    const wire: Wire = { read: () => (touched++, 0), set: () => void touched++, press: () => void touched++, act: () => void touched++, pull: () => void touched++ }, count = () => void touched++
    const game: Game = { ...seat().game, wires: new Proxy({}, { get: () => wire }), act: count, clear: count, hold: count, choose: count, select: count, steer: count, enter: () => (touched++, true) }
    const made = station.wired(game, station.kept(points), () => (touched++, flying())), idle: string[] = []
    for (const name of Object.keys(points.joints)) {
      touched = 0
      const { read, set, press, act, pull } = made[name] ?? {}
      read?.(), [1, 2, 0].forEach((one) => set?.(one)), press?.(), act?.(1), pull?.() // every position and back, since some work in one alone
      if (!touched) idle.push(name)
    }
    expect(idle.sort()).toEqual([...IDLE, ...OWN].sort())
    expect(Object.keys(made).filter((name) => !points.joints[name] && !/^display_(left_left|right_right)_1$/.test(name))).toEqual([]) // the two keys the knobs stand in place of
  })
})
