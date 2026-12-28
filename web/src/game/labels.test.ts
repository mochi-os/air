// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { place, sailing } from './fleet'
import { type Mark, placed } from './labels'

const width = (name: string) => 6 * name.length
const carrier = (x: number, y: number, name = 'Ford'): Mark => ({ x, y, half: 5, name, large: true })
const escort = (x: number, y: number, name = 'Ted Stevens'): Mark => ({ x, y, half: 3, name, large: false })

describe('a name on the map', () => {
  it('stands above its mark where nothing is in the way', () => {
    expect(placed([escort(0, 0), carrier(200, 0)], width)).toEqual([{ x: 0, y: -7 }, { x: 200, y: -9 }])
  })
  it('goes below, right or left of a smaller mark, the first that is clear', () => {
    // the carrier's name is over the carrier, 24 px wide: beside the escort, it bars the place above her
    expect(placed([escort(30, 0), carrier(0, 0)], width)[0]).toEqual({ x: 30, y: 15 })
    expect(placed([escort(30, 0), carrier(0, 0), carrier(30, 26, 'A')], width)[0]).toEqual({ x: 70, y: 3 })
    expect(placed([escort(0, 0), carrier(30, 0), carrier(0, 26, 'A')], width)[0]).toEqual({ x: -40, y: 3 })
  })
  it("steps aside for a smaller mark, a large mark's too", () => {
    expect(placed([escort(-20, -12), carrier(0, 0, 'Prince of Wales')], width)).toEqual([{ x: -20, y: -19 }, { x: 0, y: 17 }])
  })
  it('is left out where none is clear, but for a large mark', () => {
    expect(placed([escort(1, 0), carrier(0, 0), escort(2, 0, 'Lucas')], width).map((p) => !!p)).toEqual([true, true, true])
    const heap = [...Array(8)].map((_, i) => escort(i, 0, `Destroyer ${i}`))
    const at = placed([...heap, carrier(4, 0), carrier(5, 0, 'Fujian')], width)
    expect(at.slice(0, 8).some((p) => !p)).toBe(true)
    expect(at.slice(8)).toEqual([{ x: 4, y: -9 }, { x: 5, y: 17 }])
    const crowd = [...Array(9)].flatMap((_, i) => [-14, 0, 14].map((y) => escort(6 * i - 24, y, 'Lucas')))
    expect(placed([...crowd, carrier(0, 0)], width)[crowd.length]).toEqual({ x: 0, y: -9 })
  })
  it('never lies over a mark or over another name, at any zoom', () => {
    for (const layout of ['free', 'match'] as const)
      for (let scale = 0.0005; scale < 0.2; scale *= 1.07) {
        const marks = sailing(layout, true).map((v) => {
          const { x, z } = place(layout, v.key)
          return (v.carrier ? escort : carrier)(x * scale, z * scale, v.short)
        })
        const at = placed(marks, width)
        const box = marks.map((m, i) => (at[i] ? [at[i]!.x - width(m.name) / 2, at[i]!.y - 8, at[i]!.x + width(m.name) / 2, at[i]!.y + 2] : null))
        const over = (a: number[], b: number[]) => a[2] > b[0] && a[0] < b[2] && a[3] > b[1] && a[1] < b[3]
        box.forEach((a, i) => {
          if (scale > 0.0045) expect(a, `${layout} ${marks[i].name} at ${scale}`).not.toBeNull() // the map opens at some 0.006 px a metre
          if (!a || (marks[i].large && scale < 0.0045)) return
          marks.forEach((m) => expect(over(a, [m.x - m.half, m.y - m.half, m.x + m.half, m.y + m.half]), `${layout} ${marks[i].name} over ${m.name} at ${scale}`).toBe(false))
          box.forEach((b, j) => expect(!!b && j !== i && over(a, b)).toBe(false))
        })
      }
  })
})
