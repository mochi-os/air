// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { motion as sr22 } from './sr22'
import { motion as sr22t } from './sr22t'

const DEGREE = Math.PI / 180

describe.each([
  ['sr22', sr22, 20.9],
  ['sr22t', sr22t, 20.2],
] as const)('the %s in the model viewer', (_, motion, coarse) => {
  it('moves each part through its own travel, a door only behind its turned handle', () => {
    const m = motion({ joints: {} })
    const read = (drive: string) => m.value(drive, '') ?? NaN
    const reach: Record<string, number[]> = {}
    const drives = [
      'elevator',
      'rudder',
      'aileron.right',
      'aileron.left',
      'trailing.left',
      'trailing.right',
      'door.right',
      'door.left',
      'door.baggage',
      'handle.left',
      'handle.right',
      'pitch',
      'propeller',
      'propeller.speed',
      'parachute',
    ]
    for (const drive of drives)
      expect(read(drive), drive).toBeCloseTo(
        drive === 'propeller.speed' ? 3 : 0,
        9
      ) // starts at rest
    for (let i = 0; i < 60 * 30; i++) {
      m.step(1 / 60)
      for (const drive of drives) (reach[drive] ??= []).push(read(drive))
      expect(read('aileron.left')).toBe(-read('aileron.right'))
      for (const side of ['left', 'right'])
        if (read(`door.${side}`) > 1e-9)
          expect(read(`handle.${side}`)).toBeCloseTo(45 * DEGREE, 9)
    }
    const travel = (drive: string) => [
      Math.min(...reach[drive]) / DEGREE,
      Math.max(...reach[drive]) / DEGREE,
    ]
    const near = (drive: string, low: number, high: number) => {
      expect(Math.abs(travel(drive)[0] - low), `${drive} low`).toBeLessThan(1.4)
      expect(Math.abs(travel(drive)[1] - high), `${drive} high`).toBeLessThan(
        1.4
      )
    }
    near('elevator', -25, 15) // trailing edge down is positive
    near('rudder', -20, 20)
    near('aileron.right', -12.5, 12.5)
    near('trailing.right', 0, 35.5)
    near('door.left', 0, 80)
    near('door.baggage', 0, 100)
    near('pitch', 0, coarse)
    expect(travel('parachute')).toEqual([0, 0])
    // the blades below 32 rad/s and the disc above it, each for some seconds
    expect(
      reach['propeller.speed'].filter((v) => v < 32).length
    ).toBeGreaterThan(300)
    expect(
      reach['propeller.speed'].filter((v) => v > 32).length
    ).toBeGreaterThan(300)
  })
})
