// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { Relief, eased, relief_geometry, unpack } from './land'

// The land is drawn from the same packed heights the flight core flies over:
// these are relief_test.go's, with the same answers.
const packed = btoa(String.fromCharCode(3, 0, 0, 144, 3, 144, 3, 171, 2, 0, 0, 132, 7))
const relief = () => new Relief({ name: 'test', x: 100, z: 200, step: 10, heights: packed })

describe('the land', () => {
  it('unpacks its heights as the flight core does', () => {
    expect(unpack(packed)).toEqual({ columns: 3, rows: 2, heights: Int16Array.from([0, 200, 400, -150, -150, 300]) })
    expect(() => unpack('AwAA')).toThrow() // one row, and that short
    expect(() => unpack('A4A=')).toThrow() // cut off within a number
  })

  it('stands where the flight core meets it', () => {
    const land = relief()
    for (const [x, z, height] of [
      [105, 200, 1],
      [106, 202, 0.5],
      [112, 206, 0.8],
      [116, 202, 3],
    ])
      expect(land.at(x, z)).toBeCloseTo(height, 6)
    for (const [x, z] of [
      [105, 208.5], // under the sea
      [99, 205],
      [121, 205],
      [105, 211],
    ])
      expect(land.at(x, z)).toBeNull()
  })

  it('is drawn through the same points, split the same way', () => {
    const geometry = relief_geometry(relief(), { ground: '', cover: '', x: 0, z: 0, size: 400 })
    const at = geometry.getAttribute('position')
    const index = geometry.getIndex()!
    expect(index.count).toBe(12)
    for (let k = 0; k < index.count; k += 3) {
      const [a, b, c] = [0, 1, 2].map((n) => index.getX(k + n))
      const x = (at.getX(a) + at.getX(b) + at.getX(c)) / 3
      const z = (at.getZ(a) + at.getZ(b) + at.getZ(c)) / 3
      const y = (at.getY(a) + at.getY(b) + at.getY(c)) / 3
      expect(relief().at(x, z) ?? Math.min(y, 0)).toBeCloseTo(y, 5)
      const cross = (at.getZ(b) - at.getZ(a)) * (at.getX(c) - at.getX(a)) - (at.getX(b) - at.getX(a)) * (at.getZ(c) - at.getZ(a))
      expect(cross).toBeGreaterThan(0) // it faces up
    }
  })

  it('eases a taxiway round its corners and keeps its ends', () => {
    const line = eased([[0, 0], [100, 0], [100, 100]])
    expect(line[0]).toEqual([0, 0])
    expect(line[line.length - 1]).toEqual([100, 100])
    expect(line.length).toBeGreaterThan(4)
  })
})
