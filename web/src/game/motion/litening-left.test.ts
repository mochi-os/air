// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { motion } from './litening-left'

const joints = {
  nose: { axis: [1, 0, 0], motion: 'rotate', drive: 'roll', keys: [[-180, -Math.PI], [180, Math.PI]] },
  ball: { axis: [0, 0, 1], motion: 'rotate', drive: 'pitch', keys: [[0, 0], [245, 4.276057]] },
}

describe("the targeting pod's motion in the viewer", () => {
  it('starts stowed, and takes its nose right round and its turret through all its travel and home', () => {
    const run = motion({ joints } as unknown as Parameters<typeof motion>[0])
    expect([run.value('roll', 'nose'), run.value('pitch', 'ball')]).toEqual([0, 0])
    const roll = [0], pitch = [0]
    for (let i = 0; i < 60 * 40; i++) {
      run.step(1 / 60)
      roll.push(+run.value('roll', 'nose')!.toFixed(6))
      pitch.push(+run.value('pitch', 'ball')!.toFixed(6))
    }
    expect([Math.min(...roll), Math.max(...roll)]).toEqual([-180, 180])
    expect([Math.min(...pitch), Math.max(...pitch)]).toEqual([0, 245])
    expect(pitch.slice(pitch.indexOf(245)).some((p) => p < 1)).toBe(true)
    // a turret slews, it does not jump
    for (const list of [roll, pitch]) for (let i = 1; i < list.length; i++) expect(Math.abs(list[i] - list[i - 1])).toBeLessThan(1)
  })
})
