// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { airframe } from './airframes'
import { reading, SPEEDS, type Table } from './speeds'

const fa18c = SPEEDS.fa18c
// A table of the reading's own, which no survey changes
const sample: Table = {
  weights: [11200, 15600],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-ab', cells: ['vertical', [229, 219], [192, 259]] },
    { id: 'vy-mil', cells: [[562, 576], [445, 387], [342, 348]] },
    { id: 'vy-ab', cells: [[600, 530], [463, 475], [354, 273]] },
    { id: 'vs1', cells: [[159, 186], [159, 187], [161, 191]] },
    { id: 'vapp', cells: [[126, 148], [126, 147], null] },
  ],
}
const row = (id: string, table = sample) => table.rows.find((r) => r.id === id)!.cells
const middle = (30 + 4572) / 2 // halfway between sea level and 15,000 ft

describe('the speeds reference', () => {
  it('carries the F/A-18C survey: its two weights in kg, its three altitudes in m, and three cells a row', () => {
    expect(fa18c.weights).toEqual([11372, 21770])
    expect(fa18c.altitudes).toEqual([30, 4572, 9144])
    expect(fa18c.rows.map((r) => r.id)).toEqual(['vx-mil', 'vx-ab', 'vy-mil', 'vy-ab', 'vyse', 'glide', 'corner', 'sustained', 'tightest', 'vs1', 'vs0', 'vapp', 'vne'])
    for (const r of fa18c.rows) expect(r.cells, r.id).toHaveLength(3)
  })

  it('gives every jet the same rows, each speed one its flight model can fly', () => {
    const others = ['h125', 'sr22', 'sr22t'] // a helicopter and propeller aircraft have rows of their own
    for (const [kind, table] of Object.entries(SPEEDS)) {
      if (others.includes(kind)) continue
      const plain: Record<string, string> = { 'vx-mil': 'vx', 'vy-mil': 'vy', vyse: 'vyse-mil' }
      const rows = fa18c.rows
        .map((r) => r.id)
        .filter((id) => id !== 'vyse' || airframe(kind).engines !== 1) // a jet of one engine has no climb on one of two
        .filter((id) => airframe(kind).boost || !id.endsWith('-ab'))
        .map((id) => (airframe(kind).boost ? id : (plain[id] ?? id))) // one without reheat has a single climb of each kind
      expect(table.rows.map((r) => r.id), kind).toEqual(rows)
      expect(table.weights[0], kind).toBeLessThan(table.weights[1])
      const speeds = (id: string, at: number) => table.rows.find((r) => r.id === id)!.cells[at] as readonly [number, number]
      for (const at of [0, 1, 2]) {
        for (const r of table.rows) if (Array.isArray(r.cells[at])) for (const speed of r.cells[at] as readonly number[]) expect(speed, `${kind} ${r.id}`).toBeGreaterThan(60)
        for (const k of [0, 1]) {
          const stall = speeds('vs1', at)[k]
          for (const id of ['glide', 'corner', 'sustained', 'tightest']) expect(speeds(id, at)[k], `${kind} ${id}`).toBeGreaterThan(stall)
          expect(speeds('vne', at)[k], kind).toBeGreaterThan(speeds('corner', at)[k])
        }
      }
    }
  })

  it('reads the never-exceed speed the same at any weight, by altitude alone', () => {
    expect(reading(fa18c, row('vne', fa18c), 11200, 30)).toEqual({ figure: 739, light: 739, heavy: 739 })
    expect(reading(fa18c, row('vne', fa18c), 21770, 30)).toEqual({ figure: 739, light: 739, heavy: 739 })
    expect(reading(fa18c, row('vne', fa18c), 13400, middle)).toEqual({ figure: 758, light: 758, heavy: 758 })
    expect(reading(fa18c, row('vne', fa18c), 13400, 9144)).toEqual({ figure: 804, light: 804, heavy: 804 })
  })

  it("reads the jet's weight between the light and heavy speeds", () => {
    expect(reading(sample, row('vy-mil'), 11200, 30)).toEqual({ figure: 562, light: 562, heavy: 576 })
    expect(reading(sample, row('vy-mil'), 15600, 30)).toEqual({ figure: 576, light: 562, heavy: 576 })
    expect(reading(sample, row('vy-mil'), 13400, 30)).toEqual({ figure: 569, light: 562, heavy: 576 })
    expect(reading(sample, row('vy-ab'), 13400, 30)).toEqual({ figure: 564, light: 600, heavy: 530 }) // the heavier jet's speed the lower
  })

  it("goes with the weight's square root, as a stall does", () => {
    const stall: Table = { weights: [10000, 22500], altitudes: [30, 4572, 9144], rows: [] }
    expect(reading(stall, [[100, 150], [100, 150], [100, 150]], 15625, 30)).toEqual({ figure: 125, light: 100, heavy: 150 })
  })

  it('reads in another unit, rounded once', () => {
    // 568.6 kt between the two, 1,053.05 km/h: 569 kt's would read 1,054
    expect(reading(sample, row('vy-mil'), 13184, 30, 1.852)).toEqual({ figure: 1053, light: 1041, heavy: 1067 })
    expect(reading(sample, row('vx-ab'), 11200, 1000, 1.852)).toBe('vertical')
  })

  it('reads the end a jet is past, in weight or altitude', () => {
    expect(reading(sample, row('vy-mil'), 9000, 30)).toMatchObject({ figure: 562 })
    expect(reading(sample, row('vy-mil'), 21770, 30)).toMatchObject({ figure: 576 })
    expect(reading(sample, row('vy-mil'), 11200, -40)).toEqual({ figure: 562, light: 562, heavy: 576 })
    expect(reading(sample, row('vy-mil'), 11200, 12000)).toEqual({ figure: 342, light: 342, heavy: 348 })
  })

  it('interpolates both speeds between the survey altitudes', () => {
    expect(reading(sample, row('vy-mil'), 13400, middle)).toEqual({ figure: 492, light: 504, heavy: 482 })
    expect(reading(sample, row('vs1'), 11200, (4572 + 9144) / 2)).toEqual({ figure: 160, light: 160, heavy: 189 })
  })

  it('gives a cell it cannot interpolate to the nearer survey altitude', () => {
    expect(reading(sample, row('vx-ab'), 11200, 1000)).toBe('vertical')
    expect(reading(sample, row('vx-ab'), 11200, 3500)).toEqual({ figure: 229, light: 229, heavy: 219 })
    expect(reading(sample, row('vapp'), 11200, 6000)).toEqual({ figure: 126, light: 126, heavy: 147 })
    expect(reading(sample, row('vapp'), 11200, 8000)).toBeNull()
  })
})
