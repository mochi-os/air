// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { expect, test, vi } from 'vitest'
import { FIELD, LEGIBLE, draw as look, type Sight } from './su57-hud'
import { known } from './su57-letters'
import { PAGES, SIZE, draw, fresh, press, type Contact, type Screen, type Screens, type Side, type State } from './su57-screens'

// Every line of words the screens write goes through su57-letters: said keeps them.
const said = vi.hoisted(() => [] as string[])
vi.mock('./su57-letters', async (original) => {
  const real = await original<typeof import('./su57-letters')>()
  return { ...real, write: (words: string, size: number, stroke: (points: number[]) => void) => (said.push(words), real.write(words, size, stroke)) }
})

// flying is the jet as Zvezda's film shows the bench, with a fight added.
const D = Math.PI / 180
const enemy: Contact = { name: 'bandit', north: -9000, east: 48000, altitude: 9200, heading: 200 * D, speed: 280, kind: 'hostile', chosen: true, ranged: true }
const flying = (over: Partial<State> = {}): State => ({
  language: 'ru', mode: 'far_air', clock: 5588, heading: 106 * D, track: 104 * D, pitch: 24 * D, roll: -4 * D, slip: 1 * D, airspeed: 305 / 3.6, true: 490 / 3.6, groundspeed: 480 / 3.6, mach: 0.45, limit: 1400 / 3.6,
  load: 1.3, most: 7.9, least: -1.1, alpha: 14 * D, altitude: 8090, radar: 681, minimum: 200, climb: 36, engines: [{ speed: 0.978, heat: 649, reheat: true }, { speed: 0.978, heat: 649, reheat: true }],
  fuel: { left: 8600, capacity: 10300, flow: 2.4 }, hydraulics: [1, 1], electrics: [0.95, 0.9], cabin: 2400, gear: 1, bays: { 'main.aft': 0.4 },
  rounds: [{ station: 1, name: 'r74m2' }, { station: 2, name: 'r77m' }, { station: 3, name: 'r77m' }, { station: 4, name: 'r77m' }, { station: 6, name: 'r74m2' }], gun: 150, weapon: 'r77m', armed: true, launch: false,
  zone: { least: 3000, sure: 28000, most: 62000 }, radio: ['124.000', '243.000'], code: '7000', cautions: [{ ru: 'ТОПЛИВО МАЛО', en: 'FUEL LOW', level: 'caution' }],
  contacts: [enemy, { ...enemy, name: 'b', north: -22000, east: 30000, kind: 'unknown', chosen: false }, { ...enemy, name: 'c', north: 6000, east: 20000, kind: 'friend', chosen: false }],
  scan: { on: true, azimuth: 60 * D, middle: 0, elevation: 0, range: 200000 }, threats: [{ bearing: -40 * D, name: '18', level: 'search' }, { bearing: 15 * D, name: '15', level: 'launch' }],
  countermeasures: { chaff: 48, flares: 64, jamming: true }, command: { altitude: 1500, speed: 600 / 3.6 }, director: { pitch: 27 * D, roll: 0 },
  steer: { number: 11, name: '11', bearing: 178 * D, range: 122400, time: 5568, off: -700 }, ...over,
})

const SCREENS = Object.keys(SIZE) as Screen[]
// drawn is what a screen writes, after checking that every number handed to the
// canvas is one and that it is left as it was found.
function drawn(screen: Screen, screens: Screens, s: State): string[] {
  said.length = 0
  let depth = 0
  const kept: Record<string, unknown> = {}
  const canvas = new Proxy(kept, {
    get: (target, name: string) =>
      name in target
        ? target[name]
        : (...list: unknown[]) => {
            if (list.some((v) => typeof v === 'number' && !Number.isFinite(v))) throw new Error(`${screen}: ${name}(${list})`)
            depth += name === 'save' ? 1 : name === 'restore' ? -1 : 0
          },
    set(target, name: string, value) {
      target[name] = value
      return true
    },
  })
  draw(canvas as unknown as Parameters<typeof draw>[0], screen, screens, s)
  expect(depth).toBe(0)
  return [...said]
}
const showing = (page: (typeof PAGES)[number], wide: -1 | 0 = -1): Screens => ({ ...fresh(), pages: { left: [page, page], right: [page, page] }, wide: { left: wide, right: wide } })

const quiet = flying({
  radar: null, contacts: [], threats: [], rounds: [], gun: 0, weapon: '', zone: null, steer: null, director: null, command: { altitude: null, speed: null }, cautions: [], airspeed: 0, true: 0, groundspeed: 0, mach: 0, limit: 0,
  altitude: 0, climb: 0, gear: 0, fuel: { left: 0, capacity: 0, flow: 0 }, hydraulics: [0, 0], electrics: [0, 0], cabin: 0, engines: [{ speed: 0, heat: 0, reheat: false }, { speed: 0, heat: 0, reheat: false }],
})
const wild = flying({ pitch: Math.PI / 2, roll: Math.PI, alpha: 3, load: 14, climb: -400, altitude: 24000, airspeed: 700, mach: 2.6, heading: -7, track: 20, slip: 1, cabin: 24000, contacts: [{ ...enemy, north: 0, east: 0, speed: 0 }], zone: { least: 0, sure: 0, most: 0 } })

test('every page and screen draws in any state, in letters it can write, in both languages', () => {
  for (const state of [flying(), quiet, wild])
    for (const language of ['ru', 'en'] as const)
      for (const screens of PAGES.flatMap((page) => [showing(page), showing(page, 0)]))
        for (const screen of SCREENS) for (const words of drawn(screen, screens, { ...state, language })) expect(known(words), `${screen} writes ${words}`).toBe(true)
})

test('English leaves no Cyrillic on any screen', () => {
  for (const page of PAGES) for (const screen of SCREENS) for (const words of drawn(screen, showing(page), flying({ language: 'en' }))) expect(words, screen).not.toMatch(/[А-Яа-я]/)
  expect(drawn('left', showing('flight'), flying()).join()).toMatch(/[А-Я]/)
})

test('the top keys choose each half its page, and the last under a page lays it across the display', () => {
  const screens = fresh(), s = flying()
  PAGES.forEach((page, i) => {
    expect(press(screens, s, 'left', 'top', i + 1)).toBe('')
    expect(press(screens, s, 'left', 'top', i + 7)).toBe('')
    expect(screens.pages.left).toEqual([page, page])
  })
  expect(screens.pages.right).toEqual(fresh().pages.right)
  press(screens, s, 'left', 'bottom', 12)
  expect(screens.wide.left).toBe(1)
  expect(press(screens, s, 'left', 'bottom', 6)).toBe('') // the half behind it has no keys
  expect(screens.wide.left).toBe(1)
  press(screens, s, 'left', 'top', 2) // and asking for a page there brings it back
  expect(screens.wide.left).toBe(-1)
  expect(screens.pages.left[0]).toBe('engines')
  press(screens, s, 'left', 'bottom', 12)
  press(screens, s, 'left', 'bottom', 12)
  expect(screens.wide.left).toBe(-1)
  for (const number of [0, 13, -1, NaN]) for (const row of ['top', 'bottom'] as const) expect(press(screens, s, 'right', row, number)).toBe('')
})

test('the bottom keys ask the jet for what stands over them', () => {
  const s = flying(), ask = (screens: Screens, key: number, side: Side = 'left') => press(screens, s, side, 'bottom', key)
  expect(ask(showing('stores'), 1)).toBe('weapon:gun')
  expect(ask(showing('stores'), 2)).toBe('weapon:r74m2')
  expect(ask(showing('stores'), 9)).toBe('weapon:r77m')
  expect(ask(showing('stores'), 4)).toBe('')
  expect(ask(showing('air'), 3)).toBe('target')
  expect(ask(showing('navigation'), 9)).toBe('waypoint')
  expect(ask(showing('threats'), 1)).toBe('jamming')
  expect(ask(showing('flight'), 1)).toBe('load')
  const map = showing('air')
  for (let i = 0; i < 9; i++) ask(map, 1)
  expect(map.range.air).toBe(12.5)
  for (let i = 0; i < 9; i++) ask(map, 2)
  expect(map.range).toEqual({ navigation: 100, air: 400 })
})

test('the flight page reads the jet as the bench does', () => {
  const words = drawn('right', fresh(), flying())
  for (const each of ['305', '490 и', '0.45', '8090', '680 Р', '106', '14°', '1.3', '97.8', '36', 'Gт 8.6т', 'ППМ 11']) expect(words, each).toContain(each)
})

test('a shot is offered only armed and inside its range, and a break away only too close', () => {
  const at = (north: number, over: Partial<State> = {}) => drawn('left', showing('air'), flying({ heading: 0, contacts: [{ ...enemy, north, east: 0 }], ...over }))
  expect(at(40000)).toContain('ПР')
  expect(at(70000)).not.toContain('ПР')
  expect(at(40000, { armed: false })).not.toContain('ПР')
  expect(at(2000)).toContain('ОТВ')
  expect(at(2000)).not.toContain('ПР')
})

test('a missile for the surface is named with how many are left, and offered as it can go, on the page and the glass', () => {
  const rounds = [{ station: 2, name: 'kh58' }, { station: 5, name: 'kh58' }]
  for (const mode of ['far_surface', 'near_surface'] as const) {
    const jet = (launch: boolean) => flying({ mode, rounds, weapon: 'kh58', zone: null, launch })
    for (const words of [(on: boolean) => drawn('left', showing('air'), jet(on)), (on: boolean) => seen(jet(on)).words]) {
      expect(words(true)).toEqual(expect.arrayContaining(['Х-58УШК', '2', 'ПР']))
      expect(words(false)).toContain('Х-58УШК')
      expect(words(false)).not.toContain('ПР')
    }
    expect(seen(jet(true), { target: { x: 0.05, y: 0 } }).words).not.toContain('48.8') // no ring for the jet the radar follows
  }
})

test('drawn larger, the head-up display keeps what lies on the world in its place', () => {
  const marks = (scale: number) => {
    const all: number[][] = []
    look((points) => void all.push(points), flying({ mode: 'navigation', contacts: [] }), { ...ahead, target: null, aim: null }, scale)
    // the ring round the jet's path, twelve degrees and thirty strokes of it, as the enlarged picture shows it
    const ring = all.find((points) => points.length === 62)!, x = ring.filter((_, i) => i % 2 === 0), y = ring.filter((_, i) => i % 2)
    const middle = (v: number[]) => (Math.min(...v) + Math.max(...v)) / 2
    return [middle(x) * scale, LEGIBLE.middle + (middle(y) - LEGIBLE.middle) * scale]
  }
  for (const scale of [1, 1.8]) for (const [i, v] of marks(scale).entries()) expect(v).toBeCloseTo([ahead.path!.x, ahead.path!.y][i], 5)
})

test('one the infrared sensor alone has shows its way, and no range, height or shot', () => {
  const warm = flying({ contacts: [{ ...enemy, ranged: false }] }), ranged = drawn('left', showing('air'), flying({ contacts: [enemy] })), alone = drawn('left', showing('air'), warm)
  expect(ranged.length - alone.length).toBeGreaterThan(8) // the panel's four rows and the height beside it
  expect([ranged.includes('ПР'), alone.includes('ПР')]).toEqual([true, false])
  expect(seen(warm).lines.length).toBeLessThan(seen(flying({ contacts: [enemy] })).lines.length)
})

test('the stores page counts what is aboard, and the failures list puts warnings first', () => {
  const stores = drawn('left', showing('stores'), flying())
  expect(stores.filter((w) => w === 'Р-77М').length).toBeGreaterThan(0)
  expect(stores.slice(stores.indexOf('Р-77М'), stores.indexOf('Р-77М') + 2)).toEqual(['Р-77М', '3'])
  const faults = drawn('small', fresh(), flying({ cautions: [{ ru: 'ТОПЛИВО МАЛО', en: 'FUEL LOW', level: 'caution' }, { ru: 'ПОЖАР', en: 'FIRE', level: 'warning' }] }))
  expect(faults.indexOf('ПОЖАР')).toBeLessThan(faults.indexOf('ТОПЛИВО МАЛО'))
  expect(drawn('small', fresh(), quiet)).toContain('НОРМА')
})

// seen is the head-up display's lines, in degrees off the nose, and its words.
const ahead: Sight = { path: { x: 0, y: -0.08 }, thrust: 1, phase: null, target: { x: 0.05, y: -0.03 }, aim: { x: 0.05, y: -0.03 } }
function seen(s: State, over: Partial<Sight> = {}): { lines: number[][]; words: string[] } {
  said.length = 0
  const lines: number[][] = []
  look((points) => {
    if (points.length % 2 || !points.every(Number.isFinite)) throw new Error(`a line through ${points}`)
    lines.push(points.map((v) => Math.atan(v) / D))
  }, s, { ...ahead, ...over })
  return { lines, words: [...said] }
}
// spans says whether some line runs between two places, either way, within a hundredth of a degree.
const spans = (lines: number[][], ...ends: number[]) => lines.some((l) => [[...l.slice(0, 2), ...l.slice(-2)], [...l.slice(-2), ...l.slice(0, 2)]].some((e) => e.every((v, i) => Math.abs(v - ends[i]) < 0.01)))

test('the head-up display draws in any state and mode, in letters it can write, inside its glass', () => {
  for (const state of [flying(), quiet, wild])
    for (const language of ['ru', 'en'] as const)
      for (const mode of ['navigation', 'far_surface', 'near_surface', 'near_air', 'far_air', 'intercept'] as const)
        for (const weapon of ['', 'gun', 'r74m2', 'r77m'])
          for (const over of [{}, { path: null, target: null, aim: null, phase: 'landing' as const }, { target: { x: 9, y: -9 }, thrust: 2 }]) {
            const { lines, words } = seen({ ...state, language, mode, weapon }, over)
            for (const each of words) expect(known(each), each).toBe(true)
            if (language === 'en') expect(words.join()).not.toMatch(/[А-Яа-я]/)
            const [low, high] = [Math.atan(FIELD.bottom) / D - 0.01, Math.atan(FIELD.top) / D + 0.01]
            expect(lines.filter((line) => line.some((v, i) => (i % 2 ? v > high || v < low : Math.abs(v) > 15.01))), `${mode} ${weapon}`).toEqual([])
          }
})

test('the jet banks over a horizon that stays level', () => {
  const at = (roll: number) => seen(flying({ pitch: 10 * D, roll, mode: 'navigation' })).lines
  for (const roll of [0, 30 * D, -80 * D]) expect(spans(at(roll), -3.6, -4.5 - 1.235, 3.6, -4.5 - 1.235)).toBe(true) // 10 degrees under the jet's shape
  const right = at(30 * D).filter((l) => l.length === 10 && Math.abs(Math.hypot(l[0], l[1] + 4.5) - 0.33) < 0.02) // each wing, from its root to its tip
  expect(right).toHaveLength(2)
  for (const wing of right) {
    const [x, y] = [wing[8], wing[9] + 4.5]
    expect(Math.hypot(x, y)).toBeCloseTo(2.86, 1)
    expect(Math.sign(y)).toBe(-Math.sign(x)) // the starboard tip down
  }
})

test('the ring lies on the target, and at the edge points to one off the glass', () => {
  // on flat glass a ring is round in tangents, not in degrees
  const t = (v: number) => Math.tan(v * D)
  const around = (l: number[], x: number, y: number, radius: number) => l.length > 40 && l.every((_, i) => i % 2 || Math.abs(Math.hypot(t(l[i]) - x, t(l[i + 1]) - y) - t(radius)) < 1e-6)
  const target = { x: Math.tan(4 * D), y: Math.tan(-3 * D) }
  expect(seen(flying(), { target }).lines.some((l) => around(l, target.x, target.y, 1.2))).toBe(true)
  expect(seen(flying(), { target }).words).toContain('48.8')
  const off = seen(flying(), { target: { x: 3, y: 0 } })
  expect(off.lines.some((l) => around(l, FIELD.right - t(1.5), 0, 1.2))).toBe(false)
  expect(off.lines.some((l) => around(l, FIELD.right - t(1.5), 0, 0.4))).toBe(true)
  expect(seen(flying(), { target: null }).words).not.toContain('48.8')
})

test('it offers a shot only armed and inside its range', () => {
  const at = (range: number, over: Partial<State> = {}) => seen(flying({ contacts: [{ ...enemy, north: range, east: 0 }], ...over })).words
  expect(at(40000)).toContain('ПР')
  expect(at(40000, { language: 'en' })).toContain('SHOOT')
  expect(at(70000)).not.toContain('ПР')
  expect(at(40000, { armed: false })).not.toContain('ПР')
  expect(at(1000)).toContain('ОТВ')
  expect(at(40000, { mode: 'navigation' })).not.toContain('ПР')
})
