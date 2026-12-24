// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { expect, test } from 'vitest'
import { FIELD, ONSPEED, clip, draw, inside, place, type Contact, type Head, type Pen, type State, type Vector } from './visor'

const D = Math.PI / 180
const t = (degrees: number) => Math.tan(degrees * D)

// look is a head turned to a bearing, up and rolled right, rad, in a world of x
// ahead, y up and z to the right.
function look(azimuth = 0, elevation = 0, roll = 0): Head {
  const c = Math.cos(elevation), s = Math.sin(elevation)
  const forward = { x: c * Math.cos(azimuth), y: s, z: c * Math.sin(azimuth) }
  const right = { x: -Math.sin(azimuth), y: 0, z: Math.cos(azimuth) }
  const up = { x: -s * Math.cos(azimuth), y: c, z: -s * Math.sin(azimuth) }
  const turn = (a: Vector, b: Vector, p: number, q: number) => ({ x: a.x * p + b.x * q, y: a.y * p + b.y * q, z: a.z * p + b.z * q })
  return { forward, right: turn(right, up, Math.cos(roll), -Math.sin(roll)), up: turn(up, right, Math.cos(roll), Math.sin(roll)) }
}
const flying = (over: Partial<State> = {}): State => ({
  nose: { x: 1, y: 0, z: 0 }, path: { x: 1, y: 0, z: 0 }, heading: 279 * D, airspeed: 534 * 0.514444, groundspeed: 594 * 0.514444, mach: 1.02, load: 0.9, peak: 4.6, alpha: 0.8 * D,
  altitude: 12340 * 0.3048, radar: 12300 * 0.3048, climb: 80, acceleration: 0, thrust: 1, landing: false, weapon: null, contacts: [], steer: null, warning: '', ...over,
})
interface Drawn { lines: number[][]; rings: number[][]; words: { words: string; x: number; y: number; turn: number }[] }
function drawn(state: State, head: Head): Drawn {
  const out: Drawn = { lines: [], rings: [], words: [] }
  const pen: Pen = {
    line: (...line) => void out.lines.push(line),
    ring: (...ring) => void out.rings.push(ring),
    text: (words, x, y, _size, _align, turn) => void out.words.push({ words, x, y, turn }),
  }
  draw(pen, state, head)
  return out
}
const said = (d: Drawn) => d.words.map((w) => w.words)

test('a direction lies on the visor at the tangent of its angle', () => {
  const at = place(look(), { x: Math.cos(10 * D), y: 0, z: Math.sin(10 * D) })
  expect(at.x).toBeCloseTo(t(10), 9)
  expect(at.y).toBeCloseTo(0, 9)
  expect(place(look(), { x: -1, y: 0, z: 0 }).ahead).toBe(false)
  expect(inside(place(look(), { x: Math.cos(21 * D), y: 0, z: Math.sin(21 * D) }))).toBe(false)
  expect(inside(place(look(), { x: Math.cos(19 * D), y: 0, z: Math.sin(19 * D) }))).toBe(true)
})

test('the numbers read as the photographed display does', () => {
  const words = said(drawn(flying({ steer: { bearing: 206 * D, range: 48 * 1852, time: 297 }, weapon: { name: 'AIM-9X', count: 2, armed: true, ready: false, toward: null } }), look()))
  for (const word of ['279', '534', '594', '1.02', '0.9', '0.8', '4.6', '12340', 'R 12300', '9999', '206', '48', '00:04:57', '2 AIM-9X', 'ARM']) expect(words).toContain(word)
})

test('the numbers ride with the head and the horizon stays on the world', () => {
  const ahead = drawn(flying(), look()), up = drawn(flying(), look(0, 10 * D))
  const speed = (d: Drawn) => d.words.find((w) => w.words === '534')!
  expect(speed(up)).toEqual(speed(ahead))
  // a great circle is straight on the visor: level across it at the head's own angle to the horizon, whatever the bearing
  const wide = (d: Drawn, y: number) => d.lines.filter(([, y0, , y1]) => Math.abs(y0 - y) < 1e-9 && Math.abs(y1 - y) < 1e-9).reduce((sum, [x0, , x1]) => sum + Math.abs(x1 - x0), 0)
  expect(wide(ahead, 0)).toBeGreaterThan(2 * FIELD.x) // the nose's wings and the flight path's lie on it too
  expect(wide(up, -t(10))).toBeGreaterThanOrEqual(2 * FIELD.x - 1e-6)
  expect(wide(drawn(flying(), look(60 * D)), 0)).toBeCloseTo(2 * FIELD.x, 6)
})

test('rolled, the horizon and the ladder lean the other way', () => {
  const d = drawn(flying({ path: { x: Math.cos(5 * D), y: Math.sin(5 * D), z: 0 } }), look(0, 5 * D, 30 * D))
  const number = d.words.find((w) => w.words === '5')!
  expect(number.turn).toBeCloseTo(30 * D, 6)
})

test('the ladder numbers its bars at their own angles', () => {
  const d = drawn(flying(), look())
  const five = d.words.filter((w) => w.words === '5')
  expect(five).toHaveLength(2)
  expect(five[0].y).toBeLessThan(five[1].y)
  // each stands under its bar, 5 degrees below and above the horizon
  expect(five[1].y).toBeCloseTo(t(5) - t(0.42), 2)
  expect(five[0].y).toBeCloseTo(-t(5) - t(0.42), 2)
})

test('the nose and the flight path show only where the head has them in view', () => {
  const circles = (d: Drawn) => d.rings.length
  expect(circles(drawn(flying(), look()))).toBe(1)
  expect(circles(drawn(flying(), look(90 * D)))).toBe(0)
  const side = drawn(flying({ path: { x: Math.cos(5 * D), y: 0, z: Math.sin(5 * D) } }), look())
  expect(side.rings[0][0]).toBeCloseTo(t(5), 6)
})

test('on speed, the approach bracket stands level with the flight path', () => {
  const bracket = (alpha: number) => {
    const d = drawn(flying({ landing: true, alpha }), look())
    const upright = d.lines.find(([x0, y0, x1, y1]) => x0 === x1 && x0 < 0 && x0 > -t(3) && Math.abs(Math.abs(y1 - y0) - 2 * t(1)) < 1e-9)!
    return (upright[1] + upright[3]) / 2
  }
  expect(bracket(ONSPEED)).toBeCloseTo(0, 9)
  expect(bracket(ONSPEED + 2 * D)).toBeLessThan(0)
  expect(bracket(ONSPEED - 2 * D)).toBeGreaterThan(0)
  const clean = drawn(flying(), look()).lines.length
  expect(drawn(flying({ landing: true }), look()).lines.length).toBe(clean + 4)
})

test('a chosen target outside the field is pointed to, with the angle off', () => {
  const target: Contact = { toward: { x: Math.cos(80 * D), y: 0, z: Math.sin(80 * D) }, kind: 'hostile', chosen: true, range: 9260, closure: 100 }
  const off = drawn(flying({ contacts: [target] }), look())
  expect(off.words.find((w) => w.words === '80')!.x).toBeGreaterThan(0)
  expect(said(drawn(flying({ contacts: [{ ...target, chosen: false }] }), look()))).not.toContain('80')
  const on = said(drawn(flying({ contacts: [target] }), look(80 * D)))
  expect(on).toContain('5.0')
  expect(on).toContain('194')
})

test('one behind the head is pointed to the short way, and one dead astern still somewhere', () => {
  const behind = (z: number): Contact => ({ toward: { x: -Math.sqrt(1 - z * z), y: 0, z }, kind: 'hostile', chosen: true, range: 5000, closure: 0 })
  expect(drawn(flying({ contacts: [behind(-0.5)] }), look()).words.find((w) => w.words === '150')!.x).toBeLessThan(0)
  expect(said(drawn(flying({ contacts: [behind(0)] }), look()))).toContain('180')
})

test('a round that would count says so, about the line it looks along', () => {
  const seeker = { x: Math.cos(6 * D), y: Math.sin(6 * D), z: 0 }
  const d = drawn(flying({ weapon: { name: 'AIM-9X', count: 1, armed: true, ready: true, toward: seeker } }), look())
  const shoot = d.words.find((w) => w.words === 'SHOOT')!
  expect(shoot.y).toBeCloseTo(t(6) + t(1.7), 6)
  expect(said(drawn(flying({ weapon: { name: 'AIM-9X', count: 1, armed: true, ready: false, toward: seeker } }), look()))).not.toContain('SHOOT')
})

test('a line is cut at the field, and nothing is drawn outside it', () => {
  clip(-10, 0, 10, 0)!.forEach((v, i) => expect(v).toBeCloseTo([-FIELD.x, 0, FIELD.x, 0][i], 9))
  expect(clip(-10, 5, 10, 5)).toBeNull()
  for (const head of [look(), look(40 * D, 30 * D, 1), look(-100 * D, -60 * D, 2), look(0, 89 * D)]) {
    const d = drawn(flying({ path: { x: Math.cos(20 * D), y: Math.sin(20 * D), z: 0 }, contacts: [{ toward: { x: 0, y: 0, z: 1 }, kind: 'friend', chosen: true, range: 1, closure: 0 }] }), head)
    for (const line of d.lines) for (const v of line) expect(Number.isFinite(v)).toBe(true)
    for (const [x0, y0, x1, y1] of d.lines) {
      expect(Math.max(Math.abs(x0), Math.abs(x1))).toBeLessThanOrEqual(FIELD.x + 1e-9)
      expect(Math.max(Math.abs(y0), Math.abs(y1))).toBeLessThanOrEqual(FIELD.y + 1e-9)
    }
  }
})
