// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { motion } from './j20'

describe("the J-20's bays in the viewer", () => {
  it('move a launcher only past a door that stands open, and go through every pose', () => {
    const run = motion({ joints: {} })
    const seen = new Set<string>()
    let [main, last] = [0, 0]
    for (let i = 0; i < 60 * 14; i++) {
      run.step(1 / 60)
      const [door, rail] = ['door', 'rail'].map((part) => run.value(`bay.left.${part}`, '')!)
      if (rail !== last) expect(door).toBe(1)
      last = rail
      main = Math.max(main, run.value('bay.main', '')!)
      if (door % 1 === 0 && rail % 1 === 0) seen.add(`${door}${rail}`)
      expect([run.value('bay.right.door', ''), run.value('bay.right.rail', '')]).toEqual([door, rail])
    }
    expect([...seen].sort()).toEqual(['00', '01', '10', '11']) // shut, shut over the launcher, open, open with it out
    expect(main).toBe(1)
  })
})
