// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { Relief } from './land'
import { ironwood, shrub, trees_read } from './trees'

const read = (name: string) => readFileSync(fileURLToPath(new URL(`../../public/maps/midway/${name}`, import.meta.url)))

describe('the trees', () => {
  it('stand on the land, as tall as trees are', () => {
    const map = JSON.parse(read('map.json').toString())
    const islands = JSON.parse(read('land.json').toString()).fields.map((f: never) => new Relief(f)) as Relief[]
    const file = read('trees.bin')
    const trees = trees_read(file.buffer.slice(file.byteOffset, file.byteOffset + file.byteLength) as ArrayBuffer, map.trees[0], map.trees[1])
    expect(trees.length).toBe(file.byteLength / 6)
    const afloat = trees.filter((t) => islands.every((i) => i.at(t.x, t.z) === null))
    expect(afloat.length).toBeLessThan(trees.length / 500)
    for (const t of trees) expect(t.height > 1 && t.height < 32 && t.radius > 1 && t.radius < 11).toBe(true)
  })

  it('are built a metre tall and a metre round, to be drawn out to each one', () => {
    for (const geometry of [ironwood(30, 4, 0.72, 5, 3), ironwood(16, 1, 1.25, 3, 3), shrub(9)]) {
      geometry.computeBoundingBox()
      const { min, max } = geometry.boundingBox!
      expect(max.y).toBeGreaterThan(0.85)
      expect(max.y).toBeLessThan(1.35)
      expect(Math.max(-min.x, max.x, -min.z, max.z)).toBeGreaterThan(0.8)
      expect(Math.max(-min.x, max.x, -min.z, max.z)).toBeLessThan(1.6)
      expect((geometry.getAttribute('position').array as Float32Array).every(Number.isFinite)).toBe(true)
    }
  })
})
