// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { motion } from './j35'

type Points = Parameters<typeof motion>[0]
const files = import.meta.glob<Points>('../../assets/j35{,-new}.json', { import: 'default', eager: true })
const points = files['../../assets/j35.json'] ?? files['../../assets/j35-new.json'] // none in a clone without the model
const DEGREE = Math.PI / 180

describe.skipIf(!points)("the J-35's motion", () => {
  const drives = () => [...new Set(Object.values(points.joints).flatMap((joint) => [joint.drive, ...Object.values(joint.morphs ?? {}).map((morph) => morph.drive)]).filter((drive) => drive !== undefined))]
  // each drive's least and most over two minutes, and whatever is asked of every frame
  const watch = (frame: (value: (drive: string) => number | undefined) => void = () => {}) => {
    const moving = motion(points)
    const ends: Record<string, [number, number]> = {}
    for (let i = 0; i < 120 * 60; i++) {
      moving.step(1 / 60)
      frame((drive) => moving.value(drive, ''))
      for (const drive of drives()) {
        const value = moving.value(drive, '')
        if (value !== undefined) ends[drive] = [Math.min(ends[drive]?.[0] ?? value, value), Math.max(ends[drive]?.[1] ?? value, value)]
      }
    }
    return ends
  }
  it('takes every part from end to end, but the stores and what moves only on the ground', () => {
    const ends = watch()
    const still = ['bar', 'oleo.left', 'oleo.nose', 'oleo.right', 'steering', 'stores', 'wheel.left', 'wheel.nose', 'wheel.right']
    expect(drives().filter((drive) => !ends[drive] || ends[drive][0] === ends[drive][1]).sort()).toEqual(still)
    for (const drive of ['bay.left', 'bay.right', 'canopy', 'fold', 'gear.doors', 'gear.main', 'gear.nose', 'hook', 'probe']) {
      expect(ends[drive][0], drive).toBeCloseTo(0, 1)
      expect(ends[drive][1], drive).toBeCloseTo(1, 1)
    }
    const throws = { 'aileron.left': [-25, 35], 'trailing.right': [-20, 35], rudder: [-30, 30], slat: [0, 25], 'stabilator.left': [-24, 12] }
    for (const [drive, [low, high]] of Object.entries(throws)) {
      expect(Math.abs(ends[drive][0] / DEGREE - low), drive).toBeLessThan(2)
      expect(Math.abs(ends[drive][1] / DEGREE - high), drive).toBeLessThan(2)
    }
  })
  it('opens a bay in 0.9 s and shuts it in 1.2, as the core does', () => {
    const moving = motion(points)
    moving.step(0.45)
    expect(moving.value('bay.left', '')).toBeCloseTo(0.5, 6)
    moving.step(0.45 + 0.6)
    expect(moving.value('bay.right', '')).toBeCloseTo(0.5, 6)
  })
  it('folds the wings only with the ailerons neutral', () => {
    let folding = 0
    watch((value) => {
      if (!value('fold')) return
      folding++
      expect([value('aileron.left'), value('aileron.right')]).toEqual([0, 0])
    })
    expect(folding).toBeGreaterThan(600)
  })
})
