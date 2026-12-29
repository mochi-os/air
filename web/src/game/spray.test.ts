// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { type Jet, plunge, spray } from './spray'

// a bow going up and down so far, m, every eight seconds, on a ship steaming along x
const riding =
  (height: number, speed: number) =>
  (time: number, at: [number, number, number]): [number, number, number] => [at[0] + speed * time, at[1] + height * Math.cos((Math.PI * time) / 4), at[2]]
// a bow that opens from nothing at the stem to nine metres either side, 28 m aft of it
const bow = { stern: -74, stem: 74, sides: Array.from({ length: 38 }, (_, i) => [-Math.min(9, 1.3 * (37 - i) * 1.3), Math.min(9, 1.3 * (37 - i) * 1.3)]) }
const thrown = (height: number, speed: number, time: number): Jet[] => {
  const out: Jet[] = []
  spray(bow, 1, time, riding(height, speed), { x: -8, z: 0 }, 1, out)
  return out
}

describe('the spray off a bow', () => {
  it('comes as the bow drops, not as it lifts, and is the same for everyone', () => {
    expect(thrown(3, 15, 82.5).length).toBeGreaterThan(20) // two seconds and a half into a cycle: just past the fastest of the drop
    expect(thrown(3, 15, 87.5)).toEqual([]) // and as it comes up again
    expect(thrown(3, 15, 82.5)).toEqual(thrown(3, 15, 82.5))
  })

  it('is none on a bow that hardly moves, or one that lies stopped', () => {
    for (const time of [81, 82, 83]) {
      expect(thrown(0.4, 15, time)).toEqual([])
      expect(thrown(3, 0, time)).toEqual([])
    }
    expect(plunge([74, 4, 0], 82, riding(3, 15))).toBeGreaterThan(plunge([74, 4, 0], 82, riding(2, 15)))
  })

  it('goes up from the sea on both sides of her, and falls back', () => {
    const drops = thrown(3, 15, 82.8)
    expect(drops.some((p) => p.z > 0) && drops.some((p) => p.z < 0)).toBe(true)
    expect(drops.some((p) => p.gone < 0.2 && p.foot[1] > 0) && drops.some((p) => p.foot[1] < 0)).toBe(true) // its newest rising from its foot, and some of the rest coming down head first
    for (const p of drops) {
      expect(p.y).toBeGreaterThan(-5)
      expect(p.y).toBeLessThan(10)
      expect(p.x).toBeLessThan(74 + 15 * 82.8 + 1) // never ahead of her
      const aft = 74 + 15 * 82.8 - p.x
      expect(Math.abs(p.z)).toBeGreaterThan(Math.min(9, (1.69 / 4) * aft) - 0.5) // and never inside her side
    }
  })
})
