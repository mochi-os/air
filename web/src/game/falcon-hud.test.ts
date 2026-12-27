// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { expect, test } from 'vitest'
import { FIELD, LEGIBLE, clip, draw, type State } from './falcon-hud'
import type { Head, Pen, Vector } from './visor'

const D = Math.PI / 180, KNOT = 0.514444, FOOT = 0.3048, MILE = 1852
const deg = (tangent: number) => Math.atan(tangent) / D

// flown is a jet heading north, pitched up and rolled right, degrees, in a world of
// x ahead, y up and z to the right.
function flown(pitch = 0, roll = 0): Head {
  const c = Math.cos(pitch * D), s = Math.sin(pitch * D), p = Math.cos(roll * D), q = Math.sin(roll * D)
  return { forward: { x: c, y: s, z: 0 }, right: { x: s * q, y: -c * q, z: p }, up: { x: -s * p, y: c * p, z: q } }
}
// off is the direction at angles right of and over the jet's own line, degrees.
function off(jet: Head, right: number, up: number): Vector {
  const v = [1, Math.tan(right * D), Math.tan(up * D)], size = Math.hypot(...v)
  const sum = (k: 'x' | 'y' | 'z') => (jet.forward[k] * v[0] + jet.right[k] * v[1] + jet.up[k] * v[2]) / size
  return { x: sum('x'), y: sum('y'), z: sum('z') }
}
const level = flown()
const flying = (over: Partial<State> = {}): State => ({
  path: off(level, 0, -3), heading: 279 * D, airspeed: 443 * KNOT, mach: 0.82, load: 0.7, peak: 9.1, alpha: 3 * D, altitude: 12070 * FOOT, radar: 10860 * FOOT, floor: 500 * FOOT,
  arm: 'SIM', mode: 'NAV', weapon: null, landing: false, target: null, zone: null, seeker: null, shots: [], aim: null, ready: false, steer: null, pull: false, warning: '', entry: null, time: 0, ...over,
})
interface Drawn { lines: number[][]; rings: number[][]; words: { words: string; x: number; y: number; size: number; turn: number }[] }
// drawn is all of it in degrees off the gun cross as it is seen, scale times larger than life; what is written in
// pieces about a comma, a point or a colon is one word again, from the middle of its first to the middle of its last
function drawn(state: State, jet = level, scale = 1): Drawn {
  const x_ = (x: number) => deg(x * scale), y_ = (y: number) => deg(LEGIBLE.middle + (y - LEGIBLE.middle) * scale)
  const out: Drawn = { lines: [], rings: [], words: [] }
  const pen: Pen = {
    line: (a, b, c, d) => void out.lines.push([x_(a), y_(b), x_(c), y_(d)]),
    ring: (x, y, radius) => void out.rings.push([x_(x), y_(y), deg(radius * scale)]),
    text: (words, x, y, size, _align, turn) => {
      const last: Drawn['words'][0] | undefined = out.words[out.words.length - 1], one = { words, x: x_(x), y: y_(y), size: deg(size * scale), turn }
      if (last && last.y === one.y && (/^[,.:]$/.test(words) || /[,.:]$/.test(last.words))) last.words += words
      else out.words.push(one)
    },
  }
  draw(pen, state, jet, scale)
  return out
}
const said = (d: Drawn) => d.words.map((w) => w.words)

test('the numbers read as the film writes them', () => {
  const words = said(drawn(flying({ steer: { bearing: 57 * D, range: 1200 * MILE, time: 722 * 60 + 48, number: 6 } })))
  for (const each of ['443', 'C', '12,070', '279', '0.7', 'SIM', '0.82', '9.1', 'R', '10,860', 'AL', '500', 'XXX', '722:48', '06', '50', '40', '12,5', '11,5', '27', '29']) expect(words).toContain(each)
  expect(words).not.toContain('12,0') // the box covers it
})

test('a height under ten thousand feet keeps its first nought on the scale only', () => {
  const words = said(drawn(flying({ altitude: 8740 * FOOT, radar: 640 * FOOT })))
  for (const each of ['8,740', '08,0', '09,5', '640']) expect(words).toContain(each)
})

test('a lock reads in miles, and in hundreds of feet inside one', () => {
  const at = (range: number) => said(drawn(flying({ mode: 'MSL', target: { toward: off(level, 2, -3), range, closure: 0 } })))
  expect(at(2.45 * MILE)).toContain('F002.4')
  expect(at(5130 * FOOT)).toContain('F 051')
  expect(at(12.3 * MILE)).toContain('F012.3')
})

test('the lines of the ladder lie on the world', () => {
  const jet = flown(16)
  const note = drawn(flying({ path: off(jet, 0, -1.5) }), jet).words.filter((w) => w.words === '15')
  expect(note).toHaveLength(2)
  for (const w of note) {
    expect(w.y).toBeCloseTo(-1.4, 1) // a degree under the nose, and its number a little under it
    expect(Math.abs(w.x)).toBeCloseTo(2.43, 1)
  }
})

test('the ladder leans with the horizon and never through a dive or a climb straight up', () => {
  const jet = flown(5, 30)
  for (const w of drawn(flying({ path: off(jet, 0, -2) }), jet).words.filter((w) => w.words === '5')) expect(w.turn / D).toBeCloseTo(30, 0)
  for (const pitch of [-90, 90]) for (const line of drawn(flying({ path: flown(pitch).forward }), flown(pitch)).lines) for (const v of line) expect(Number.isFinite(v)).toBe(true)
})

test('a horizon out of sight is dashed at the side it lies on, clear of one circle', () => {
  // how far the dashes' line stands from the circle's middle, on the flat glass, and which way
  const t = (degrees: number) => Math.tan(degrees * D)
  const dashes = (pitch: number, roll = 0) => {
    const jet = flown(pitch, roll)
    return drawn(flying({ path: jet.forward }), jet).lines.map((line) => line.map(t)).flatMap(([a, b, c, d]) => {
      const long = Math.hypot(c - a, d - b), nx = -(d - b) / long, ny = (c - a) / long, away = a * nx + (b + t(7.04)) * ny
      return Math.abs(long - t(1.25)) < t(0.1) && Math.abs(Math.abs(away) - t(7.94)) < t(0.02) ? [{ x: nx * Math.sign(away), y: ny * Math.sign(away) }] : []
    })
  }
  expect(dashes(0)).toHaveLength(0)
  for (const [pitch, roll, x, y] of [[40, 0, 0, -1], [-40, 0, 0, 1], [40, 90, 1, 0], [-40, 90, -1, 0]]) {
    const found = dashes(pitch, roll)
    expect(found.length).toBeGreaterThan(5)
    for (const way of found) {
      expect(way.x).toBeCloseTo(x, 1)
      expect(way.y).toBeCloseTo(y, 1)
    }
  }
})

test('the steer point stands aside of the flight path, three degrees at most, its tail toward it', () => {
  const ring = (bearing: number, jet = level) => {
    const d = drawn(flying({ path: off(jet, 0, -3), steer: { bearing: (279 + bearing) * D, range: 9000, time: 60, number: 2 } }), jet)
    const [x, y, r] = d.rings.find((one) => Math.abs(one[2] - 0.17) < 0.01)!
    const tail = d.lines.find(([a, b]) => Math.abs(Math.hypot(a - x, b - y) - r) < 0.01)!
    return { x, y, tail: Math.atan2(tail[2] - x, tail[3] - y) / D }
  }
  const near = ring(1.5), right = ring(140), left = ring(-100)
  expect(near.x).toBeCloseTo(1.5, 1)
  expect(right.x).toBeCloseTo(2.95, 1)
  expect(right.tail).toBeCloseTo(140, 0)
  expect(left.x).toBeCloseTo(-2.95, 1)
  expect(left.tail).toBeCloseTo(-100, 0)
  const leaning = ring(140, flown(0, 90)) // rolled right, the world's right is up
  expect(leaning.y).toBeCloseTo(-0.05, 1)
})

test('a lock off the glass is pointed at, with how far off it is', () => {
  const on = drawn(flying({ mode: 'MSL', target: { toward: off(level, 3, -4), range: 5000, closure: 100 } }))
  expect(on.lines.filter(([a, b, c, d]) => [a, c].every((v) => Math.abs(v - 3) < 0.35) && [b, d].every((v) => Math.abs(v + 4) < 0.35))).toHaveLength(6)
  const away = drawn(flying({ mode: 'MSL', target: { toward: { x: 0, y: 0, z: 1 }, range: 5000, closure: 100 } }))
  expect(said(away)).toContain('90')
})

test('the missile scale takes the least round number of miles that holds the target and its reach', () => {
  const top = (range: number, most: number) => said(drawn(flying({ mode: 'MSL', heading: 0, airspeed: 0, altitude: 0, target: { toward: off(level, 0, -4), range: range * MILE, closure: 0 }, zone: { least: 0, sure: 1, most: most * MILE } })))
  expect(top(4, 8)).toContain('10')
  expect(top(14, 18)).toContain('20')
  expect(top(14, 32)).toContain('40')
})

test('a capital stands as high as on the film, and a number written about a comma keeps within its box', () => {
  const pieces: { words: string; x: number; y: number; size: number }[] = [], lines: number[][] = []
  draw({ line: (...line) => void lines.push(line.map(deg)), ring: () => {}, text: (words, x, y, size) => void pieces.push({ words, x: deg(x), y: deg(y), size: deg(size) }) } as Pen, flying(), level)
  for (const one of pieces) expect(one.size * 0.7).toBeCloseTo(0.47, 2)
  const box = lines.filter(([a, b, c, d]) => a === c && a > 8 && Math.abs(b - d) > 0.6)[0][0] // its far side
  const inside = pieces.filter((one) => Math.abs(one.y + 6.05) < 0.01 && one.x > 6.8)
  expect(inside.map((one) => one.words)).toEqual(['12', ',', '070'])
  const [first, , last] = inside
  const edge = (one: (typeof inside)[0], side: number) => Math.tan(one.x * D) + (side * one.words.length * 0.55 * Math.tan(one.size * D)) / 2 // a letter takes 0.55 of the font's size
  expect(deg(edge(first, -1))).toBeGreaterThan(6.85) // clear of the point at 6.69
  expect(deg(edge(last, 1))).toBeLessThan(box)
  expect(deg(edge(last, -1) - edge(first, 1))).toBeCloseTo(0.08, 2) // the comma's room
})

test('drawn larger, the letters grow and what lies on the world stays on it', () => {
  const jet = flown(6, 20), scale = 1.6
  const s = flying({ mode: 'MSL', path: off(jet, 1, -4), target: { toward: off(jet, 3, -5), range: 9000, closure: 100 }, seeker: off(jet, 3, -5) }), once = drawn(s, jet), large = drawn(s, jet, scale)
  const middle = (d: Drawn, x: number, y: number, r: number) => d.lines.filter(([a, b, c, e]) => Math.hypot((a + c) / 2 - x, (b + e) / 2 - y) < r)
  expect(large.words.find((w) => w.words === 'SIM')!.size).toBeCloseTo(scale * once.words.find((w) => w.words === 'SIM')!.size, 1)
  for (const d of [once, large]) {
    expect(middle(d, 0, 0, 0.8).length).toBeGreaterThanOrEqual(4) // the gun cross on the gun's line
    expect(middle(d, 3, -5, 0.01).length).toBeGreaterThanOrEqual(2) // the two that cross the target's square
    expect(d.rings.some(([x, y]) => Math.hypot(x - 1, y + 4) < 0.01)).toBe(true) // the flight path's marker
    expect(d.rings.some(([x, y, r]) => Math.hypot(x, y + 5.79) < 0.01 && Math.abs(r - 7.5) < 0.05)).toBe(true) // the missile's circle, an angle
  }
  const heights = (d: Drawn) => d.words.filter((w) => w.words === '5' && Math.abs(w.turn) > 0.1).length
  expect(heights(once)).toBeGreaterThan(0)
  const shots = [1, 2, 3].map((k) => ({ toward: off(level, 0, -k * 2), half: 0.01 })), wings = (d: Drawn) => d.lines.filter((l) => l.every((v, i) => i % 2 || Math.abs(Math.abs(v) - deg(0.01)) < 0.02)).length
  expect(wings(drawn(flying({ mode: 'GUN', shots })))).toBe(4)
  expect(wings(drawn(flying({ mode: 'GUN', shots }), level, scale))).toBe(4) // the funnel as wide as the wings
})

test('nothing is drawn outside the field', () => {
  const jet = flown(-20, 65)
  const d = drawn(flying({ mode: 'MSL', landing: true, path: off(jet, 14, 3), steer: { bearing: 0, range: 5000, time: 10, number: 1 }, pull: true }), jet)
  for (const [a, b, c, e] of d.lines) {
    for (const x of [a, c]) expect(Math.abs(x)).toBeLessThanOrEqual(deg(FIELD.right) + 1e-9)
    for (const y of [b, e]) expect(y >= deg(FIELD.bottom) - 1e-9 && y <= deg(FIELD.top) + 1e-9).toBe(true)
  }
  expect(said(d)).toContain('FLYUP')
  expect(clip(-1, 1, 1, 1)).toBeNull()
})

test('the switches take off what they name', () => {
  const plain = { scales: 1, marker: 2, ground: false, reticle: null, test: false }, all = drawn(flying())
  expect(drawn(flying({ shown: plain }))).toEqual(all)
  const bare = drawn(flying({ shown: { ...plain, scales: 0 } }))
  expect(said(bare)).not.toContain('12,5')
  for (const each of ['443', '12,070', '279']) expect(said(bare)).toContain(each)
  const round = (d: Drawn) => d.rings.some((one) => Math.abs(one[2] - 0.28) < 0.01)
  expect(round(all)).toBe(true)
  const marked = drawn(flying({ shown: { ...plain, marker: 1 } })), none = drawn(flying({ shown: { ...plain, marker: 0 } }))
  expect([round(marked), said(marked).includes('5')]).toEqual([true, false])
  expect([round(none), said(none).includes('5')]).toEqual([false, false])
  expect(said(all)).toContain('5')
  expect(said(drawn(flying({ radar: 640 * FOOT, shown: { ...plain, ground: true } })))).toContain('01,0')
  expect(said(drawn(flying({ radar: null, shown: { ...plain, ground: true } })))).toContain('12,070')
  const ring = drawn(flying({ shown: { ...plain, reticle: 0.1 } })).rings.find((one) => Math.abs(one[2] - 1.43) < 0.01)!
  expect(ring[1]).toBeCloseTo(-0.1 / D, 1)
  expect(said(drawn(flying({ shown: { ...plain, test: true } })))).toEqual([])
})

test('the climb is marked beside its scale, up for climbing, and gives way to a missile’s range', () => {
  const all = { scales: 2, marker: 2, ground: false, reticle: null, test: false }
  const caret = (climb: number, mode: State['mode'] = 'NAV') => drawn(flying({ climb, mode, shown: all })).lines.find((line) => Math.abs(line[2] - 5.25) < 0.01)?.[3]
  expect(caret(0)).toBeCloseTo(-6.05, 1)
  expect(caret(5)!).toBeGreaterThan(-6)
  expect(caret(-5)!).toBeLessThan(-6.1)
  expect(caret(500)!).toBeLessThan(-3)
  expect(caret(0, 'MSL')).toBeUndefined()
})

test('the gun shows its funnel, and its dot only with a lock', () => {
  const shots = [1, 2, 3].map((k) => ({ toward: off(level, 0, -k), half: 0.02 / k })), aim = off(level, 0, -2)
  const dot = (d: Drawn) => d.rings.filter((r) => Math.abs(r[2] - 0.25) < 0.01).length
  const open = drawn(flying({ mode: 'GUN', shots, aim }))
  expect(dot(open)).toBe(0)
  expect(open.lines.filter(([a, , c]) => Math.abs(a) < 1.2 && Math.abs(c) < 1.2 && Math.sign(a) === Math.sign(c) && a !== c).length).toBeGreaterThanOrEqual(4)
  expect(dot(drawn(flying({ mode: 'GUN', shots, aim, target: { toward: aim, range: 700, closure: 0 } })))).toBe(1)
})

test('a bomb shows where it would land, or waits at the glass’s edge', () => {
  const rings = (d: Drawn, x: number, y: number) => d.rings.filter((r) => Math.hypot(r[0] - x, r[1] - y) < 0.05).map((r) => r[2])
  const near = drawn(flying({ mode: 'AG', aim: off(level, 2, -11) })), line = near.lines.find(([a, b, c, d]) => Math.hypot(a, b + 3) < 0.35 && Math.hypot(c - 2, d + 11) < 0.55)
  expect(rings(near, 2, -11).map((r) => r.toFixed(2)).sort()).toEqual(['0.05', '0.45'])
  expect(line).toBeDefined() // from the flight path's marker to the ring
  const far = drawn(flying({ mode: 'AG', aim: off(level, 0, -30) }))
  const edge = deg(FIELD.bottom) + 0.45
  expect(rings(far, 0, edge).map((r) => r.toFixed(2))).toEqual(['0.45']) // the ring, without its dot
  expect(far.lines.length).toBe(near.lines.length + 1) // and the bar across its line
  for (const mode of ['NAV', 'MSL', 'GUN'] as const) expect(rings(drawn(flying({ mode, aim: off(level, 2, -11) })), 2, -11)).toEqual([])
  expect(drawn(flying({ mode: 'AG', aim: null })).rings.filter((r) => Math.abs(r[2] - 0.45) < 0.02)).toEqual([])
})
