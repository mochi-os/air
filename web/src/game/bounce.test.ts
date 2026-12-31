// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { expanse, HALF, SHADED, share } from './bounce'

const map = JSON.parse(readFileSync(new URL('../../public/maps/midway/map.json', import.meta.url), 'utf8')) as { region_half: number }
const engine = readFileSync(new URL('./engine.ts', import.meta.url), 'utf8')

describe('the light the ground sends up', () => {
  it("lies on the map's own square, as the lagoon's picture does", () => {
    expect(HALF).toBe(map.region_half)
    const { position, uv } = expanse().attributes
    for (let k = 0; k < position.count; k++) {
      expect(uv.getX(k)).toBe((position.getX(k) + HALF) / (2 * HALF))
      expect(uv.getY(k)).toBe((position.getZ(k) + HALF) / (2 * HALF))
    }
  })

  it('reaches a face by how far down it is turned', () => {
    expect(share(1, 3)).toBe(0) // the ground itself takes none
    expect(share(0, 3)).toBe(0.5) // a fin sees as much ground as sky
    expect(share(-0.45, 4)).toBeGreaterThan(share(0, 4)) // one leaning out, more
    expect(share(-1, 1000)).toBeCloseTo(1, 4) // a belly high up, all of it
  })

  it('leaves the belly of a parked jet in the shade the jet itself lays', () => {
    expect(share(-1, 1.5)).toBeLessThan(0.1)
    expect(share(-1, SHADED)).toBeCloseTo(0.5, 6)
    expect(share(-1, 50)).toBeGreaterThan(0.95)
  })

  it('is surveyed once the runway is laid, and again when the graphics card is lost', () => {
    const world = engine.slice(engine.indexOf('async function generate_world(){'))
    expect(world.indexOf('build_airfield(af)')).toBeGreaterThan(0)
    expect(world.indexOf('bounce_lay();')).toBeGreaterThan(world.indexOf('build_airfield(af)'))
    expect(engine).toMatch(/webglcontextrestored[^\n]*bounce_lay\(\);/)
  })
})
