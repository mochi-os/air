// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { type Building, type Pier, facing, town_build, wings } from './buildings'

const { buildings, piers } = JSON.parse(readFileSync(fileURLToPath(new URL('../../public/maps/midway/pmdy.json', import.meta.url)), 'utf8')) as { buildings: Building[]; piers: Pier[] }
const area = (points: number[][]) => Math.abs(points.reduce((s, p, k) => s + p[0] * points[(k + 1) % points.length][1] - points[(k + 1) % points.length][0] * p[1], 0)) / 2

const bounds = (geometry: THREE.BufferGeometry) => {
  geometry.computeBoundingBox()
  return geometry.boundingBox!
}

describe('the buildings', () => {
  it('finds the wings of an L, and no more than its outline holds', () => {
    const outline = [[0, 0], [20, 0], [20, 8], [8, 8], [8, 30], [0, 30]]
    const way = facing(outline)
    const parts = wings(outline, way)
    expect(parts).toHaveLength(2)
    expect(parts.map(([a, b, c, d]) => Math.round((b - a) * (d - c))).sort((a, b) => a - b)).toEqual([160, 240])
  })

  it('covers every pitched building with its roof, to its ridge and no higher', () => {
    for (const b of buildings.filter((b) => b.roof !== 'flat')) {
      const { roofs } = town_build([b], [], () => 2)
      const box = bounds(roofs)
      expect(box.max.y, JSON.stringify(b.points[0])).toBeCloseTo(2 + (b.base ?? 0) + b.ridge!, 1)
      const xs = b.points.map((p) => p[0])
      expect(box.min.x).toBeLessThan(Math.min(...xs) + 0.1)
      expect(box.max.x).toBeGreaterThan(Math.max(...xs) - 0.1)
    }
  })

  it('faces every wall out, and stands it to the eaves', () => {
    const square: Building = { points: [[0, 0], [10, 0], [10, 10], [0, 10]], wall: 'block', roof: 'flat', height: 8, colour: '#ffffff', top: '#888888' }
    for (const points of [square.points, [...square.points].reverse()]) {
      const { walls } = town_build([{ ...square, points }], [], () => 3)
      const geometry = walls.get('block')!
      const at = geometry.getAttribute('position')
      const n = geometry.getAttribute('normal')
      for (let k = 0; k < at.count; k++) expect((at.getX(k) - 5) * n.getX(k) + (at.getZ(k) - 5) * n.getZ(k)).toBeGreaterThan(4.9)
      expect(bounds(geometry).max.y).toBeCloseTo(11, 5)
    }
  })

  it('makes the whole of the town without a hole in its numbers', () => {
    const { walls, roofs } = town_build(buildings, piers, () => 3)
    for (const geometry of [...walls.values(), roofs])
      for (const name of ['position', 'normal', 'uv', 'color']) expect((geometry.getAttribute(name).array as Float32Array).every(Number.isFinite), name).toBe(true)
    expect(buildings.length).toBeGreaterThan(50)
    for (const b of buildings) expect(area(b.points)).toBeGreaterThan(0.5) // the power plant's stacks the least
  })
})
