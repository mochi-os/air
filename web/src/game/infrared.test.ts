// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { expect, it } from 'vitest'
import { Search, veiled, type Core, type Own, type Target, type Weather } from './infrared'

const own: Own = { aircraft: 'typhoon', position: { x: 0, y: 9000, z: 0 }, velocity: { x: 0, y: 0, z: -250 }, attitude: { w: 1, x: 0, y: 0, z: 0 }, height: 9000 }
const target = (more: Partial<Target> = {}): Target => ({ id: 7, aircraft: 'fa18c', position: { x: 0, y: 9000, z: -40000 }, velocity: { x: 200, y: 0, z: 0 }, height: 9000, reheat: 0, given: false, ...more })
const clear: Weather = { sun: null, layer: null }

// a core that finds what it is told to, a sweep in 4 s, and ranges as it is told
function core(says: { chance: number; doubt: number; way?: { x: number; y: number; z: number } }) {
  const calls: string[] = []
  const it: Core = {
    sight: (_own, _target, against, sun) => (calls.push(`sight ${against.toFixed(2)} ${sun.toFixed(2)}`), says.chance > 0 ? { chance: says.chance, sweep: 4, way: says.way ?? { x: 1, y: 0, z: 0 } } : null), // i18n-format-ok: a test's own record
    ranging: (slot, start) => (calls.push(`${start} ${slot}`), start === 'given' ? (says.doubt = 0.01) : says.doubt),
  }
  return { it, calls }
}
const run = (search: Search, from: number, to: number, at: Own = own, targets = [target()], weather = clear) => {
  let held = search.step(from, true, at, targets, weather)
  for (let t = from; t <= to; t += 0.25) held = search.step(t, true, at, targets, weather)
  return held
}

it('finds a target once its sweep has passed it, and gives a direction alone', () => {
  const says = { chance: 1, doubt: 0 }, c = core(says), search = new Search(c.it, () => 0.5)
  expect(search.step(0, true, own, [target()], clear)).toEqual([])
  const held = run(search, 0.25, 4.25)
  expect(held).toHaveLength(1)
  expect(held[0]).toMatchObject({ id: 7, range: null, velocity: null })
  expect(held[0].toward.z).toBeCloseTo(-1, 9)
  expect(c.calls.filter((one) => one.startsWith('begin'))).toEqual(['begin 0'])
})

it('passes each target once a sweep, by where it stands', () => {
  for (const [z, first] of [[0, 2], [1, 3], [-1, 1]] as const) {
    const c = core({ chance: 1, doubt: 0, way: { x: 0, y: 0, z } }), search = new Search(c.it, () => 0.5)
    if (z === 0) c.it.sight = () => ({ chance: 1, sweep: 4, way: { x: 1, y: 0, z: 0 } })
    let seen = 0
    for (let t = 0; t < 4 && !seen; t += 0.125) if (search.step(t, true, own, [target()], clear).length) seen = t
    expect(seen).toBeCloseTo(first, 1)
  }
})

it('gives a range with its error once the core has one, the motion about the jet out by the same share', () => {
  const says = { chance: 1, doubt: 0 }, search = new Search(core(says).it, () => 0.9) // out by 0.8 of the doubt
  run(search, 0, 8)
  says.doubt = 0.1
  const [held] = run(search, 8.25, 8.25)
  expect(held.range).toBeCloseTo(40000 * 1.08, 3)
  expect(held.velocity!.x).toBeCloseTo(216, 6)
  expect(held.velocity!.z).toBeCloseTo(-250 + 250 * 1.08, 6)
})

it('takes its range from another sensor that has the target', () => {
  const c = core({ chance: 1, doubt: 0 }), search = new Search(c.it, () => 0.5)
  const [held] = run(search, 0, 8, own, [target({ given: true })])
  expect(c.calls).toContain('given 0')
  expect(held.range).toBeCloseTo(40000, 6)
})

it('keeps a target it no longer sees for three sweeps: flown on where it has a range, else in the same direction', () => {
  const says = { chance: 1, doubt: 0 }, search = new Search(core(says).it, () => 0.5)
  run(search, 0, 8)
  says.chance = 0
  const moved = target({ position: { x: 8000, y: 9000, z: -40000 } })
  expect(run(search, 8.25, 16, own, [moved])[0].toward.x).toBeCloseTo(0, 9)
  expect(run(search, 16.25, 19, own, [moved])).toEqual([])

  Object.assign(says, { chance: 1, doubt: 0.01 })
  run(search, 20, 28)
  says.chance = 0
  const [held] = run(search, 28.25, 33) // five seconds at 200 m/s across
  expect(held.toward.x * held.range!).toBeCloseTo(1000, 0)
  expect(held.toward.z * held.range!).toBeCloseTo(-40000, 0)
})

it('begins a new track, with its range to find again, after losing one', () => {
  const says = { chance: 1, doubt: 0 }, c = core(says), search = new Search(c.it, () => 0.5)
  run(search, 0, 8)
  says.chance = 0
  run(search, 8.25, 24)
  says.chance = 1
  run(search, 24.25, 33)
  expect(c.calls.filter((one) => one.startsWith('begin'))).toHaveLength(2)
})

it('sees neither through cloud nor when it is off', () => {
  const layer = { base: 3000, top: 5000, cover: 1 }
  const low = target({ position: { x: 0, y: 1000, z: -20000 }, height: 1000 })
  expect(run(new Search(core({ chance: 1, doubt: 0 }).it, () => 0.5), 0, 20, own, [low], { sun: null, layer })).toEqual([])
  expect(run(new Search(core({ chance: 1, doubt: 0 }).it, () => 0.5), 0, 20, own, [target()], { sun: null, layer })).toHaveLength(1)
  const search = new Search(core({ chance: 1, doubt: 0 }).it, () => 0.5)
  run(search, 0, 8)
  expect(search.step(8.25, false, own, [target()], clear)).toEqual([])
  expect(search.step(8.5, true, own, [target()], clear)).toEqual([])
})

it('tells the core what stands behind the target and how near the sun it is', () => {
  const c = core({ chance: 1, doubt: 0 }), search = new Search(c.it, () => 0.5)
  search.step(0, true, own, [target()], { sun: { x: 0, y: 0, z: -1 }, layer: null })
  search.step(0, true, own, [target({ position: { x: 0, y: 500, z: -10000 }, height: 500 })], { sun: null, layer: { base: 600, top: 2400, cover: 0.42 } })
  search.step(0, true, { ...own, position: { x: 0, y: 200, z: 0 }, height: 200 }, [target({ position: { x: 0, y: 500, z: -10000 }, height: 500 })], { sun: null, layer: { base: 600, top: 2400, cover: 0.42 } })
  expect(c.calls).toEqual(['sight 0.00 1.00', 'sight 1.00 -1.00', 'sight 0.42 -1.00'])
})

it('hides a target by the cloud on the line, as an eye loses it', () => {
  const layer = { base: 600, top: 2400, cover: 0.42 }
  expect(veiled(9000, 3000, 20000, layer)).toBe(0)
  expect(veiled(9000, 500, 20000, layer)).toBeCloseTo(0.42, 9)
  expect(veiled(9000, 2350, 6650, layer)).toBeCloseTo(0.42 * (50 / 300), 9)
  expect(veiled(9000, 500, 20000, null)).toBe(0)
})

it('carries what it holds into another frame', () => {
  const says = { chance: 1, doubt: 0.01 }, search = new Search(core(says).it, () => 0.5)
  run(search, 0, 8)
  const turn = (v: { x: number; y: number; z: number }) => ({ x: -v.z, y: v.y, z: v.x }) // a quarter turn, and a shift
  const shift = (v: { x: number; y: number; z: number }) => ({ ...turn(v), x: turn(v).x + 5000 })
  search.carry(shift, turn)
  says.chance = 0
  const [held] = search.step(8, true, { ...own, position: shift(own.position), velocity: turn(own.velocity) }, [target({ position: shift(target().position) })], clear)
  expect(held.toward.x).toBeCloseTo(1, 9)
  expect(held.range).toBeCloseTo(40000, 6)
})

it('holds no more than the core has places for, and gives a place up with its track', () => {
  const c = core({ chance: 1, doubt: 0 }), search = new Search(c.it, () => 0.5)
  const many = Array.from({ length: 40 }, (_, id) => target({ id }))
  expect(run(search, 0, 8, own, many)).toHaveLength(32)
  expect(run(search, 8.25, 16, own, many.slice(20))).toHaveLength(20)
})
