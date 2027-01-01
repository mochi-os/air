// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { expect, test } from 'vitest'
import { FIELD, LEGIBLE, clip, draw, type Contact, type State, type Weapon } from './combiner'
import { CAPITAL } from './station'
import type { Head, Pen, Vector } from './visor'

const D = Math.PI / 180
const toward = (azimuth: number, elevation: number): Vector => ({ x: Math.cos(elevation * D) * Math.cos(azimuth * D), y: Math.sin(elevation * D), z: Math.cos(elevation * D) * Math.sin(azimuth * D) })
// looking is the jet's own axes at a heading, pitch and roll.
function looking(heading: number, pitch: number, roll: number): Head {
  const level: Vector = { x: -Math.sin(heading * D), y: 0, z: Math.cos(heading * D) }
  const upright: Vector = { x: -Math.sin(pitch * D) * Math.cos(heading * D), y: Math.cos(pitch * D), z: -Math.sin(pitch * D) * Math.sin(heading * D) }
  const mix = (a: Vector, b: Vector, across: number, along: number): Vector => ({ x: a.x * across + b.x * along, y: a.y * across + b.y * along, z: a.z * across + b.z * along })
  return { forward: toward(heading, pitch), right: mix(level, upright, Math.cos(roll * D), -Math.sin(roll * D)), up: mix(level, upright, Math.sin(roll * D), Math.cos(roll * D)) }
}
const enemy: Contact = { letter: 'A', toward: toward(2, -1), kind: 'hostile', chosen: 1, ranged: true, range: 12000, closure: 400, aspect: 140 * D, drift: 0 }
const medium: Weapon = { name: 'MRAAM', kind: 'medium', count: 4, armed: true, ready: true, toward: null, aim: toward(1, -2), least: 1500, most: 40000, sure: 20000, chance: 0.8 }
const flying = (over: Partial<State> = {}): State => ({
  nose: toward(0, 4), path: toward(0, 1), heading: 0, airspeed: 200, mach: 0.97, load: 1, available: 9, altitude: 6000, radar: 500, slip: 0, landing: false, approach: null, throttle: null,
  steer: { name: '3', bearing: 20 * D, range: 40000 }, rounds: { medium: 4, short: 2, gun: 150 }, weapon: medium, contacts: [enemy], warning: '', ...over,
})
interface Drawn { lines: [number, number, number, number][]; rings: [number, number, number][]; words: { said: string; x: number; y: number; size: number }[] }
function drawn(s: State, head = looking(0, 4, 0), scale = 1): Drawn {
  const out: Drawn = { lines: [], rings: [], words: [] }
  const unsound: unknown[] = [] // looked at once a drawing: an expect for every number took seconds
  const sound = (...list: number[]) => { if (!list.every(Number.isFinite)) unsound.push(list) }
  const pen: Pen = {
    line(...list) { sound(...list); out.lines.push(list) },
    ring(...list) { sound(...list); out.rings.push(list) },
    text(said, x, y, size, _align, turn) { sound(x, y, size, turn); if (/NaN|undefined|Infinity/.test(said)) unsound.push(said); out.words.push({ said, x, y, size }) },
  }
  draw(pen, s, head, scale)
  expect(unsound).toEqual([])
  return out
}
const words = (s: State, head?: Head) => drawn(s, head).words.map((w) => w.said)

test('it draws in any attitude and any state, no line past its field', () => {
  const states = [
    flying(), flying({ contacts: [], weapon: null, steer: null, radar: null }),
    flying({ landing: true, approach: toward(1, -3), throttle: { now: 0, wanted: 1 }, warning: 'BINGO' }),
    flying({ load: -4, available: 0, altitude: -40, slip: 2, contacts: [{ ...enemy, range: 0, closure: -900, aspect: 0, drift: null, ranged: false }, { ...enemy, chosen: 0, kind: 'friend' }] }),
    flying({ weapon: { ...medium, kind: 'gun', toward: toward(0, 0), most: 0, least: 0, sure: 0, chance: null } }), flying({ weapon: { ...medium, kind: 'short', toward: toward(3, 1), ready: false } }),
    flying({ path: toward(180, 0), weapon: { ...medium, aim: toward(180, 0) }, contacts: [{ ...enemy, toward: toward(180, -4) }] }), // backward, and a target dead astern
  ]
  for (const s of states)
    for (const pitch of [-90, -45, 0, 30, 90])
      for (const roll of [0, 90, 180])
        for (const [x0, y0, x1, y1] of drawn({ ...s, nose: toward(0, pitch) }, looking(0, pitch, roll)).lines)
          for (const [x, y] of [[x0, y0], [x1, y1]]) {
            expect(Math.abs(x)).toBeLessThanOrEqual(FIELD.x + 1e-9)
            expect(y).toBeGreaterThanOrEqual(FIELD.low - 1e-9)
            expect(y).toBeLessThanOrEqual(FIELD.high + 1e-9)
          }
})

test('its letters stand as high as the pictures have them, a word no wider than its box', () => {
  const out = drawn(flying()), high = (said: string) => out.words.find((w) => w.said === said)!.size * CAPITAL
  expect(high('0.97') / D).toBeCloseTo(0.46, 3)
  expect(high('M') / D).toBeCloseTo(0.36, 3)
  const { x, size } = out.words.find((w) => w.said === 'MRAAM 4')!, right = x + 7 * 0.55 * size // the font's own advance
  const end = Math.max(...out.lines.filter(([a, b, c, d]) => a === c && b !== d && a > x && a < x + 0.06 && Math.abs((b + d) / 2 - out.words.find((w) => w.said === 'MRAAM 4')!.y) < 1e-9).map(([a]) => a))
  expect(end).toBeGreaterThan(right)
  expect(end - right).toBeLessThan(0.3 * D)
})

test('drawn larger than life, what lies on the world stays on it and the rest grows', () => {
  const s = flying({ path: toward(1, 2), nose: toward(0, 4) }), head = looking(0, 4, 25), once = drawn(s, head), scale = 1.8, out = drawn(s, head, scale)
  const seen = ([x, y]: number[]) => [x * scale, LEGIBLE.middle + (y - LEGIBLE.middle) * scale] // as the pen lays it
  const near = (a: number[], b: number[]) => Math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-9
  const [ring] = once.rings.filter(([, , r]) => Math.abs(r - Math.tan(0.25 * D)) < 1e-12)
  const same = out.rings.filter(([x, y]) => near(seen([x, y]), ring))
  expect(same.map(([, , r]) => r * scale)).toEqual([expect.closeTo(ring[2] * scale, 12), expect.closeTo(Math.tan(2.5 * D), 12)]) // the marker grows, the steering's tolerance is an angle
  const letter = (d: Drawn) => d.words.find((w) => w.said === 'A')!, middle = (d: Drawn) => d.lines.filter(([a, b, c, e]) => a === c && Math.abs(a - letter(d).x) < 0.03 && Math.abs(b - e) > 0.03)
  const square = (d: Drawn) => { const m = middle(d); return [(m[0][0] + m[1][0]) / 2, (m[0][1] + m[0][3]) / 2] }
  expect(near(seen(square(out)), square(once))).toBe(true)
  const speed = (d: Drawn) => d.words.find((w) => w.said === '389')!
  expect(speed(out)).toEqual(speed(once)) // laid out as ever, for the pen to enlarge
  // the horizon passes through the same places, its bars longer
  const level = (d: Drawn, k: number) => d.lines.map(([a, b, c, e]) => (k === 1 ? [a, b, c, e] : [...seen([a, b]), ...seen([c, e])])).filter(([a, b, c, e]) => {
    const up = (x: number, y: number) => head.forward.y + head.right.y * x + head.up.y * y
    return Math.abs(up(a, b)) < 1e-9 && Math.abs(up(c, e)) < 1e-9
  })
  const long = (list: number[][]) => list.map(([a, b, c, e]) => Math.hypot(a - c, b - e)).sort((a, b) => b - a)
  expect(level(once, 1)).toHaveLength(2)
  expect(level(out, scale)).toHaveLength(2)
  expect(long(level(out, scale))[1]).toBeGreaterThan(1.7 * long(level(once, 1))[1])
})

test('the ladder and the horizon stop short of the figures they would cross, however the jet is rolled', () => {
  const across = (d: Drawn) => d.words.filter((w) => ['0.97', '389', '19.6', '1.6', '+1.0'].includes(w.said)).flatMap((w) => {
    const wide = w.said.length * 0.55 * w.size, high = (w.size * CAPITAL) / 2, left = w.said === '0.97' ? w.x - wide / 2 : w.x - wide
    // a long bar, not the marks that belong to the figures
    return d.lines.filter(([a, b, c, e]) => Math.hypot(a - c, b - e) > 0.012).filter(([a, b, c, e]) => {
      // the shares of the way along it between which it is over the figure's width, and over its height
      const over = (from: number, to: number, low: number, top: number) => (from === to ? (from > low && from < top ? [0, 1] : [1, 0]) : [(low - from) / (to - from), (top - from) / (to - from)].sort((m, n) => m - n))
      const [x, y] = [over(a, c, left, left + wide), over(b, e, w.y - high, w.y + high)]
      return Math.min(x[1], y[1], 1) - Math.max(x[0], y[0], 0) > 1e-6
    }).map(() => w.said)
  })
  let bars = 0
  for (const scale of [1, 1.8]) for (const roll of [0, 20, 90, 200]) for (let pitch = -10; pitch <= 60; pitch += 1) {
    const out = drawn(flying({ contacts: [], weapon: null, nose: toward(0, pitch), path: toward(0, pitch - 3) }), looking(0, pitch, roll), scale)
    expect(across(out), `${pitch} up, rolled ${roll}`).toEqual([])
    bars += out.lines.length
  }
  expect(bars).toBeGreaterThan(5000)
})

test('the weapons left are counted in a fight, the one selected boxed, and none once its last has gone', () => {
  const counts = ['MRAAM 4', 'S 2', 'G 150'], all = drawn(flying()), none = drawn(flying({ weapon: null })), away = drawn(flying({ weapon: null, rounds: null }))
  const boxed = (out: typeof all) => counts.filter((said) => {
    const w = out.words.find((one) => one.said === said)!
    return out.lines.some(([a, b, c, d]) => a === c && Math.min(b, d) < w.y && Math.max(b, d) > w.y && a > w.x - 0.5 * D && a < w.x)
  })
  const said = (out: typeof all) => out.words.map((w) => w.said)
  expect(said(all)).toEqual(expect.arrayContaining(counts))
  expect(said(none)).toEqual(expect.arrayContaining(counts))
  expect([boxed(all), boxed(none)]).toEqual([['MRAAM 4'], []])
  for (const each of counts) expect(said(away)).not.toContain(each)
})

test('a line is cut where it leaves the field, and dropped when it never enters', () => {
  const across = clip(-1, 0, 1, 0)!
  for (const [i, edge] of [-FIELD.x, 0, FIELD.x, 0].entries()) expect(across[i]).toBeCloseTo(edge, 12)
  expect(clip(-1, 1, 1, 1)).toBeNull()
  expect(clip(0, 0, 0.01, 0.01)).toEqual([0, 0, 0.01, 0.01])
})

test('the path marker and a target lie on the world, whichever way the jet is rolled', () => {
  const s = flying({ path: toward(1, 2), weapon: null })
  for (const roll of [0, 40, -120]) {
    const head = looking(0, 4, roll), to = (v: Vector) => {
      const along = v.x * head.forward.x + v.y * head.forward.y + v.z * head.forward.z
      return [(v.x * head.right.x + v.y * head.right.y + v.z * head.right.z) / along, (v.x * head.up.x + v.y * head.up.y + v.z * head.up.z) / along]
    }
    const [x, y] = to(s.path), [a, b] = to(enemy.toward), out = drawn(s, head)
    expect(out.rings.some(([p, q]) => Math.hypot(p - x, q - y) < 1e-9)).toBe(true)
    const letter = out.words.find((w) => w.said === 'A')!
    expect(letter.x).toBeCloseTo(a, 9)
    expect(letter.y - b).toBeGreaterThan(0) // above its square
    expect(letter.y - b).toBeLessThan(Math.tan(2 * D))
  }
})

test('the jet writes its height in thousands, and its height above the ground only when low', () => {
  expect(words(flying({ altitude: 19430 * 0.3048 }))).toEqual(expect.arrayContaining(['19.4', '30']))
  expect(words(flying({ altitude: 999.9 * 0.3048 }))).toEqual(expect.arrayContaining(['1.0', '00']))
  expect(words(flying({ radar: 1700 * 0.3048 }))).toContain('R')
  expect(words(flying({ radar: 6000 * 0.3048 }))).not.toContain('R')
  expect(words(flying())).toEqual(expect.arrayContaining(['0.97', '389'])) // Mach and knots
})

test('SHOOT stands only for a weapon that is live and has its shot', () => {
  expect(words(flying())).toContain('SHOOT')
  expect(words(flying({ weapon: { ...medium, armed: false } }))).not.toContain('SHOOT')
  expect(words(flying({ weapon: { ...medium, ready: false } }))).not.toContain('SHOOT')
  expect(words(flying())).toContain('NE') // nearer than it can escape
  expect(words(flying({ contacts: [{ ...enemy, range: 30000 }] }))).not.toContain('NE')
})

test('a target off the glass is pointed at from the middle, with how far off it lies', () => {
  const s = flying({ contacts: [{ ...enemy, toward: toward(60, 4) }] }), out = drawn(s)
  expect(out.words.map((w) => w.said)).toContain('60')
  expect(out.words.map((w) => w.said)).not.toContain('A')
  expect(out.words.find((w) => w.said === '60')!.x).toBeGreaterThan(0)
  expect(words(flying({ contacts: [{ ...enemy, chosen: 0, toward: toward(60, 4) }] }))).not.toContain('60')
})

test('the gun has a sight without a target: the line its rounds fly along, a dot on it at half a mile', () => {
  const shots = [250, 480, 710, 940, 1170, 1400].map((range, k) => ({ toward: toward(0.2 * k, 3 - 0.3 * k), range }))
  const gun = (over: Partial<Weapon>) => drawn(flying({ contacts: [], weapon: { ...medium, name: 'GUN', kind: 'gun', aim: null, chance: null, shots, ...over } }))
  const without = gun({ shots: [] }), seen = gun({}), more = seen.lines.length - without.lines.length
  expect(more).toBe(5)
  const [x, y, radius] = seen.rings.find((ring) => !without.rings.some((one) => one.join() === ring.join()))!
  expect([Math.atan(x) / D, Math.atan(y) / D].map((v) => Math.round(v * 10) / 10)).toEqual([0.6, 2.1 - 4]) // off the jet's own line, 4 degrees up
  expect(radius).toBeCloseTo(Math.tan(0.08 * D), 3)
  expect(gun({ armed: false }).lines.length).toBe(gun({ armed: false, shots: [] }).lines.length)
  expect(gun({ toward: toward(0, 2) }).rings.length).toBe(without.rings.length + 1) // a target's own sight in its place
  expect(gun({ toward: toward(0, 2) }).lines.length).toBe(without.lines.length + 24)
})
