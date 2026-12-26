// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it, vi } from 'vitest'
import type { Aircraft } from '../cycle'
import { MAIN } from '../h125-rotors'
import { CYCLE, motion } from './h125'

// flight.ts asks it for one function, and the package needs a page
vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))

// The points file is built and kept out of git: without one there is nothing to move.
const [points] = Object.values(import.meta.glob<Aircraft>('../../assets/h125-new.json', { import: 'default', eager: true }))

describe.skipIf(!points)("the H125's motion in the model viewer", () => {
  it('starts at rest, takes every part through its travel and stops its rotors again', () => {
    const m = motion(points)
    const reads = Object.entries(points.joints).flatMap(([name, { drive, keys, morphs }]) => [{ drive, keys }, ...Object.values(morphs ?? {})].filter((r) => r.drive && r.drive !== 'stores' && r.keys).map((r) => ({ name, drive: r.drive as string, keys: r.keys as number[][] })))
    const drives = [...new Set(reads.map((r) => r.drive))], least: Record<string, number> = {}, most: Record<string, number> = {}
    for (const drive of drives) if (!drive.startsWith('rotor.main.speed')) expect(m.value(drive, ''), drive).toBeCloseTo(0, 6)
    const past = new Set<string>() // what goes beyond its travel
    let fastest = 0
    for (let t = 0; t < CYCLE - 0.5; t += 1 / 60) {
      m.step(1 / 60)
      fastest = Math.max(fastest, m.value('rotor.main.speed', '') ?? 0)
      for (const { name, drive, keys } of reads) {
        const v = m.value(drive, name) as number
        least[drive] = Math.min(least[drive] ?? v, v)
        most[drive] = Math.max(most[drive] ?? v, v)
        if (!drive.endsWith('.speed') && !(v >= keys[0][0] - 1e-9 && v <= keys[keys.length - 1][0] + 1e-9)) past.add(`${name} ${drive} ${v}`)
      }
    }
    expect([...past]).toEqual([])
    expect(fastest).toBeCloseTo(MAIN.speed, 1)
    expect(m.value('rotor.main.speed', '')).toBeCloseTo(0, 6)
    expect(drives.filter((drive) => most[drive] - least[drive] < 0.005)).toEqual(['rotor.tail.seesaw'])
  })
})
