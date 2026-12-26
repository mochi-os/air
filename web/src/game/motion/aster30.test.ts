// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { motion } from './aster30'

type Points = Parameters<typeof motion>[0]
const points = {
  joints: {
    fin: { motion: 'rotate', axis: [0, 1, 0], drive: 'control', keys: [[-Math.PI, -Math.PI], [Math.PI, Math.PI]] },
    fin_tip: { motion: 'rotate', axis: [1, 0, 0], drive: 'open', keys: [[0, 2.4], [1, 0]] },
    booster: { motion: 'slide', axis: [-1, 0, 0], drive: 'part', keys: [[0, 0], [1, 6]] },
  },
} as unknown as Points

describe("Aster 30's motion", () => {
  it('starts at rest, and moves the fins and the booster fully, each while the other rests', () => {
    const moving = motion(points)
    expect([moving.value('open', ''), moving.value('part', '')]).toEqual([1, 0])
    let [folded, parted, steered] = [1, 0, 0]
    for (let i = 0; i < 40 * 60; i++) {
      moving.step(1 / 60)
      const [open, part] = [moving.value('open', '')!, moving.value('part', '')!]
      expect(open === 1 || part === 0).toBe(true)
      folded = Math.min(folded, open)
      parted = Math.max(parted, part)
      steered = Math.max(steered, Math.abs(moving.value('control', '')!))
    }
    expect([folded, parted]).toEqual([0, 1])
    expect((steered * 180) / Math.PI).toBeCloseTo(20, 0)
  })
})
