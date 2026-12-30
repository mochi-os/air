// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from 'vitest'

import { BORE, FIELD, LEGIBLE, draw, type Mode, type State } from './a10c-hud'
import { CAPITAL, type Pen } from './station'
import type { Head, Vector } from './visor'

const D = Math.PI / 180, MILE = 1852
const ADVANCE = 0.55 // the font's, of its size at its own width
const turn = (v: Vector, pitch: number, roll: number): Vector => {
  const x = v.x * Math.cos(roll) - v.y * Math.sin(roll), y = v.x * Math.sin(roll) + v.y * Math.cos(roll)
  return { x, y: y * Math.cos(pitch) - v.z * Math.sin(pitch), z: y * Math.sin(pitch) + v.z * Math.cos(pitch) }
}
const looking = (pitch: number, roll = 0): Head => {
  const by = (x: number, y: number, z: number) => turn({ x, y, z }, pitch * D, roll * D)
  return { forward: by(0, 0, -1), right: by(1, 0, 0), up: by(0, 1, 0) }
}
// toward is a direction so far right of north and above the horizon.
const toward = (right: number, up: number): Vector => ({ x: Math.sin(right * D) * Math.cos(up * D), y: Math.sin(up * D), z: -Math.cos(right * D) * Math.cos(up * D) })

const attack = (more: Partial<State> = {}): State => ({
  path: toward(1, -22), heading: 0, airspeed: 166, reading: '', load: 1.4, altitude: 1481, source: 'B', radar: 180, alert: false, mode: 'GUNS', arm: 'ARM', gun: { load: 'HEI', rounds: 950 }, sight: 0,
  shot: { toward: toward(1.5, -24), range: 1.5 * MILE, time: 3 }, ranges: [], clear: 9, profile: null, fall: null, rocket: false, least: 600, release: null, missile: null, seeker: null, ready: false, shots: [],
  steer: { number: 51, name: 'SE POD CK', bearing: 0.04, range: 11 * MILE, time: 104, altitude: 1064 }, mark: null, depression: null, written: null, hack: null, clock: 22582, time: 0.1, ...more,
} as State)

function drawn(s: State, head: Head, scale = 1) {
  const words: { said: string; x: number; y: number; size: number; align: string; turn: number; wide: number }[] = [], rings: number[][] = [], lines: number[][] = []
  const on: Pen = {
    line: (...one) => void lines.push(one), ring: (...one) => void rings.push(one), dot: () => {},
    path: (points) => { for (let i = 2; i < points.length; i += 2) lines.push([points[i - 2], points[i - 1], points[i], points[i + 1]]) },
    text: (said, x, y, size, align, turn, wide = 1) => void words.push({ said, x, y, size, align, turn, wide: said.length * ADVANCE * size * wide }),
  }
  draw(on, s, head, scale)
  return { words, rings, lines }
}
type Word = ReturnType<typeof drawn>['words'][number]
const box = (w: Word) => {
  const left = w.align === 'left' ? w.x : w.align === 'right' ? w.x - w.wide : w.x - w.wide / 2
  return { said: w.said, left, right: left + w.wide, low: w.y - (w.size * CAPITAL) / 2, high: w.y + (w.size * CAPITAL) / 2 }
}
const crossed = (a: ReturnType<typeof box>, b: ReturnType<typeof box>) => a.left < b.right && b.left < a.right && a.low < b.high && b.low < a.high
const seen = (scale: number) => ([x, y]: number[]) => [x * scale, LEGIBLE.middle + (y - LEGIBLE.middle) * scale] // as the pen lays it

test('its capitals stand as high as the real display’s, and as close together', () => {
  const { words } = drawn(attack(), looking(-20)), high = (said: string) => (words.find((w) => w.said === said)!.size * CAPITAL) / D
  for (const large of ['323', '4860', '1.5']) expect(high(large), large).toBeCloseTo(0.5, 2)
  for (const small of ['1.4', 'HEI/950', 'ARM', '51/SE POD CK', ':01:44', '06:16:22']) expect(high(small), small).toBeCloseTo(0.42, 2)
  for (const [said, wide] of [['4860', 0.34], ['HEI/950', 0.268], ['51/SE POD CK', 0.27], ['06:16:22', 0.259]] as const) expect(Math.abs(words.find((w) => w.said === said)!.wide / said.length / D - wide), said).toBeLessThan(0.02)
  expect(LEGIBLE.letter / D).toBeCloseTo(0.42, 2)
})

test('the targeting pod has a diamond where it looks, crossed while the jet is in its way, and its laser’s letters clear of the numbers', () => {
  const plain = drawn(attack({ laser: '' }), looking(-20)), at = (sound: boolean) => drawn(attack({ laser: 'TB M', mark: { toward: toward(1, -21), sound } }), looking(-20))
  const [open, masked] = [at(true), at(false)]
  expect([open.lines.length - plain.lines.length, masked.lines.length - open.lines.length]).toEqual([4, 2])
  const said = open.words.find((w) => w.said === 'TB M')!, others = open.words.filter((w) => w !== said)
  expect(others.length).toBe(plain.words.length)
  expect(others.filter((w) => crossed(box(w), box(said))).map((w) => w.said)).toEqual([])
})

test('a rocket is aimed by the ring alone, with its range in figures only past the bar’s reach', () => {
  const at = (miles: number, rocket: boolean, mode: Mode = 'CCIP') => drawn(attack({ mode, rocket, shot: null, fall: { toward: toward(1.5, -24), range: miles * MILE, time: 9 } }), looking(-20))
  const [near, far, bomb, marked] = [at(1.5, true), at(3, true), at(3, false), at(1.5, true, 'CCRP')], said = (of: typeof near) => of.words.map((w) => w.said)
  expect([said(near).includes('RKT'), said(near).includes('1.5')]).toEqual([true, false])
  expect([said(far).includes('RKT'), said(far).includes('3.0')]).toEqual([true, true])
  expect(said(bomb).includes('RKT')).toBe(false)
  expect(far.lines.length).toBeLessThan(bomb.lines.length) // no line up to the marker, nor its staple
  expect([said(marked).includes('RKT'), marked.lines.length < near.lines.length]).toEqual([true, true]) // nor the bar when it is fired by a place marked
})

test('no word at its sides or its foot runs into another, or off the glass', () => {
  const missile = { toward: null, range: 4 * MILE, least: 2 * MILE, most: 7 * MILE, status: 'READY' }, profile = { name: 'GBU-54', stations: '3-4-5-7', release: 'SGL 1' }
  const steer = { number: 12, name: 'A LONG NAME ON', bearing: 2, range: 123 * MILE, time: 5000, altitude: 9999 }
  for (const [mode, more] of [['GUNS', {}], ['NAV', { steer }], ['CCIP', { profile }], ['CCRP', { profile, steer }], ['CCIP', { profile, missile }], ['AIR', { profile }]] as [Mode, Partial<State>][]) {
    const { words } = drawn(attack({ altitude: 9000, radar: null, path: toward(0, -89), shot: null, mode, ...more }), looking(-89)) // the ladder's numbers apart
    const boxes = words.filter((w) => w.turn === 0).map(box)
    expect(boxes.length).toBeGreaterThan(9)
    for (const [i, a] of boxes.entries()) {
      expect(Math.min(a.left - FIELD.left, FIELD.right - a.right), a.said).toBeGreaterThan(0)
      for (const b of boxes.slice(i + 1)) expect(crossed(a, b), `${mode}: ${a.said} and ${b.said}`).toBe(false)
    }
  }
})

// The cockpit's points file (tools/a10/cockpit) stays out of git until it ships, so a
// clone without it skips this; AIR_A10C_COCKPIT names another build's.
const built = `${process.env.AIR_A10C_COCKPIT ?? fileURLToPath(new URL('../assets/a10c-cockpit-new', import.meta.url))}.json`

test.skipIf(!existsSync(built))('every word of it falls where the pilot sees the glass clear', () => {
  const { eye, combiner, window } = JSON.parse(readFileSync(built, 'utf8')).cockpit as { eye: number[]; combiner: number[][][]; window: { rise: number; floor: number; side: number }[] }
  const [foot, , head] = combiner[0], { floor, side } = window.find((w) => w.rise === 0)!, off: string[] = []
  const lean = (head[0] - foot[0]) / (head[1] - foot[1]) // forward for each metre up it
  const steer = { number: 1, name: 'PMDY', bearing: 0.04, range: 11 * MILE, time: 104, altitude: 1064 }, missile = { toward: null, range: 4 * MILE, least: 2 * MILE, most: 7 * MILE, status: 'READY' }
  for (const more of [{}, { mode: 'NAV' }, { mode: 'CCIP', missile }] as Partial<State>[]) for (const word of drawn(attack({ steer, path: toward(0, -89), shot: null, ...more }), looking(-89)).words.map(box))
    for (const x of [word.left, word.right]) for (const y of [word.low, word.high]) {
      const away = (foot[0] - eye[0] + lean * (eye[1] - foot[1])) / (1 - lean * y), up = eye[1] + away * y, across = Math.abs(away * x)
      if (up < floor || up > head[1] || across > side) off.push(`${more.mode ?? 'GUNS'} ${word.said}: ${across.toFixed(4)} across, ${up.toFixed(4)} up`)
    }
  expect(off).toEqual([])
})

test('the ladder’s numbers keep off those at the sides, however far the jet drifts', () => {
  const steps = new Set(['5', '10', '15', '20', '25']) // the climb it reads, its number and its sign, is no step
  let kept = 0
  for (let drift = -5; drift <= 5; drift += 0.25) for (const scale of [1, 1.8]) {
    const { words } = drawn(attack({ path: toward(drift, -12), shot: null }), looking(-8), scale), rungs = words.filter((w) => steps.has(w.said) && w.align === 'center').map(box)
    const sides = words.filter((w) => w.align !== 'center').map(box)
    for (const a of rungs) for (const b of sides) expect(crossed(a, b), `${drift} across: ${a.said} and ${b.said}`).toBe(false)
    kept += rungs.length
  }
  expect(kept).toBeGreaterThan(200)
})

test('drawn larger than life, what lies on the world keeps its place and its size there', () => {
  const s = attack({ depression: 90 }), head = looking(-16, 12), scale = 1.8, out = seen(scale), once = drawn(s, head), more = drawn(s, head, scale)
  const near = (a: number[], b: number[]) => Math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-9
  // the gun's ring: where it strikes, and as wide against the target
  const ring = once.rings.find(([, , r]) => Math.abs(r / D - 1.43) < 0.02)!, grown = more.rings.find((one) => near(out(one), ring) && Math.abs(one[2] * scale - ring[2]) < 1e-9)
  expect(ring).toBeDefined()
  expect(grown).toBeDefined()
  // the path marker, a symbol: there too, and larger
  const marker = once.rings.find(([, , r]) => Math.abs(r / D - 0.24) < 0.01)!
  expect(more.rings.some((one) => near(out(one), marker) && one[2] === marker[2])).toBe(true)
  // the gun's cross at its bore
  const cross = (d: typeof once, lay: (p: number[]) => number[]) => d.lines.some(([a, b, c, e]) => b === e && Math.abs(a + c) < 1e-12 && near(lay([0, b]), [0, -Math.tan(BORE)]))
  expect(cross(once, (p) => p)).toBe(true)
  expect(cross(more, out)).toBe(true)
  // the ladder's bars: at the same heights over the horizon, longer
  const bars = (d: typeof once, lay: (p: number[]) => number[]) => d.lines.map(([a, b, c, e]) => [lay([a, b]), lay([c, e])].map(([x, y]) => (Math.asin((head.forward.y + head.right.y * x + head.up.y * y) / Math.hypot(1, x, y)) / D))).filter(([a, b]) => Math.abs(a + 20) < 0.05 && Math.abs(b + 20) < 0.05).length
  expect(bars(once, (p) => p)).toBeGreaterThan(3)
  expect(bars(more, out)).toBeGreaterThan(3)
  // the numbers stay where they were, for the pen to enlarge
  const speed = (d: typeof once) => d.words.find((w) => w.said === '323')
  expect(speed(more)).toEqual(speed(once))
})
