// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { motion } from './j15t'

type Points = Parameters<typeof motion>[0]
const [points] = Object.values(import.meta.glob<Points>('../../assets/j15t-new.json', { import: 'default', eager: true })) // none in a clone without the model
const DEGREE = Math.PI / 180

describe.skipIf(!points)("the J-15T's motion", () => {
  const drives = () => [...new Set(Object.values(points.joints).flatMap((joint) => [joint.drive, ...Object.values(joint.morphs ?? {}).map((morph) => morph.drive)]).filter((drive) => drive !== undefined))]
  // whatever is asked of every frame of two minutes
  const watch = (frame: (value: (drive: string) => number) => void) => {
    const moving = motion(points)
    for (let i = 0; i < 120 * 60; i++) {
      moving.step(1 / 60)
      frame((drive) => moving.value(drive, '') ?? 0)
    }
  }
  it('takes every part from end to end, but the stores and what moves only on the ground', () => {
    const ends: Record<string, [number, number]> = {}
    watch((value) => {
      for (const drive of drives()) ends[drive] = [Math.min(ends[drive]?.[0] ?? 0, value(drive)), Math.max(ends[drive]?.[1] ?? 0, value(drive))]
    })
    const still = ['bar', 'holdback', 'oleo.left', 'oleo.nose', 'oleo.right', 'steering', 'stores', 'wheel.left', 'wheel.nose', 'wheel.right']
    expect(drives().filter((drive) => ends[drive][0] === ends[drive][1]).sort()).toEqual(still)
    for (const drive of ['canopy', 'fold', 'gear.doors', 'gear.main', 'gear.nose', 'hook', 'probe', 'speedbrake']) {
      expect(ends[drive][0], drive).toBeCloseTo(0, 1)
      expect(ends[drive][1], drive).toBeCloseTo(1, 1)
    }
    const throws = { 'aileron.left': [-20, 35], 'trailing.right': [-20, 35], 'canard.left': [-51.5, 3.5], 'stabilator.right': [-20, 15], rudder: [-25, 25], slat: [0, 30] }
    for (const [drive, [low, high]] of Object.entries(throws)) {
      expect(Math.abs(ends[drive][0] / DEGREE - low), drive).toBeLessThan(2)
      expect(Math.abs(ends[drive][1] / DEGREE - high), drive).toBeLessThan(2)
    }
  })
  it('has the flaps and ailerons down before the wings are far folded, and moves neither at a jump', () => {
    const { lowered } = points.motion.fold
    const surfaces = { 'aileron.left': 90, 'aileron.right': 90, 'trailing.left': 30, 'trailing.right': 30 }
    let folded = 0
    let before: number[] | undefined
    watch((value) => {
      const now = Object.keys(surfaces).map(value)
      if (value('fold') > 0.25) {
        folded++
        for (const angle of now) expect(angle).toBeCloseTo(lowered, 6)
      }
      if (before) Object.values(surfaces).forEach((rate, i) => expect(Math.abs(now[i] - before![i])).toBeLessThan((rate * DEGREE) / 60 + 1e-6))
      before = now
    })
    expect(folded).toBeGreaterThan(600)
  })
})
