// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import type { Aircraft } from '../cycle'
import { motion } from './rafale'

const file = fileURLToPath(new URL('../../assets/rafale-new.json', import.meta.url))

describe.runIf(existsSync(file))('the Rafale in motion', () => {
  it('takes each surface to the ends of the flight model’s throw, by the names its joints read', () => {
    const { joints, motion: times } = JSON.parse(readFileSync(file, 'utf8')) as Aircraft
    const moving = motion({ joints, motion: times }), ends: Record<string, number[]> = {}
    const drives = new Set(Object.values(joints).map((joint) => joint.drive))
    for (let k = 0; k < 3000; k++) {
      moving.step(1 / 100)
      for (const drive of ['canard.left', 'canard.right', 'trailing.left', 'aileron.right', 'rudder', 'slat']) {
        const degrees = (moving.value(drive, '')! * 180) / Math.PI, [low, high] = ends[drive] ?? [0, 0]
        ends[drive] = [Math.min(low, degrees), Math.max(high, degrees)]
      }
    }
    for (const [drive, [low, high]] of Object.entries({ 'canard.left': [-50, 20], 'canard.right': [-50, 20], 'trailing.left': [-25, 25], 'aileron.right': [-25, 25], rudder: [-30, 30], slat: [0, 20] })) {
      expect(drives.has(drive), drive).toBe(true)
      expect(Math.abs(ends[drive][0] - low), drive).toBeLessThan(1.1) // a step of a hundredth of a second turns it 1 degree
      expect(Math.abs(ends[drive][1] - high), drive).toBeLessThan(1.1)
    }
  })
})
