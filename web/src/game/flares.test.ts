// Mochi Air: illumination flares' light, tested
// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { FADE, fresh, hangs, LAMPS, POWER, share } from './flares'

const flare = (x: number, y = 300) => ({ position: { x, y, z: 0 } })
const EYE = { x: 0, y: 1000, z: 0 }

describe("the flares' lamps", () => {
  it('go to the flares burning nearest the eye, and come up over the fade', () => {
    const lamps = fresh<ReturnType<typeof flare>>(), far = flare(9000), near = flare(100), middle = flare(2000)
    share(lamps, [far, near, middle], EYE, FADE / 2)
    expect(lamps).toHaveLength(LAMPS)
    expect(lamps.map((lamp) => lamp.flare)).toEqual([near, middle])
    expect(lamps.map((lamp) => lamp.level)).toEqual([0.5, 0.5])
    share(lamps, [far, near, middle], EYE, FADE)
    expect(lamps.map((lamp) => lamp.level)).toEqual([1, 1])
  })
  it('leave a flare that is no longer among the nearest only once they have faded', () => {
    const lamps = fresh<ReturnType<typeof flare>>(), left = flare(0), right = flare(1000), ahead = flare(5000)
    share(lamps, [left, right, ahead], EYE, FADE)
    const moved = { x: 6000, y: 1000, z: 0 }
    share(lamps, [left, right, ahead], moved, FADE / 2)
    expect(lamps.find((lamp) => lamp.flare === left)!.level).toBeCloseTo(0.5)
    expect(lamps.some((lamp) => lamp.flare === ahead)).toBe(false)
    share(lamps, [left, right, ahead], moved, FADE)
    expect(lamps.map((lamp) => lamp.flare)).toEqual(expect.arrayContaining([right, ahead]))
    expect(lamps.find((lamp) => lamp.flare === right)!.level).toBe(1) // never moved
  })
  it('go dark with a flare that is out, and none is held twice', () => {
    const lamps = fresh<ReturnType<typeof flare>>(), one = flare(0)
    share(lamps, [one], EYE, FADE)
    expect(lamps.map((lamp) => lamp.flare)).toEqual([one, null])
    share(lamps, [], EYE, 0)
    expect(lamps).toEqual(fresh())
  })
  it('light the ground under a flare more than the moon does, and a kilometre off less', () => {
    const MOON = 0.32
    expect(POWER / 300 ** 2).toBeGreaterThan(MOON * 2)
    expect(POWER / 1000 ** 2).toBeLessThan(MOON)
    expect(POWER / 1000 ** 2).toBeGreaterThan(MOON / 5) // and still seen
  })
})

describe('the way a flare hangs', () => {
  it('is along its fall until its parachute opens, then straight down', () => {
    const falling = { x: 60, y: -80, z: 0 }
    expect(hangs(falling, 0)).toEqual({ x: 0.6, y: -0.8, z: 0 })
    const half = hangs(falling, 0.5)
    expect(Math.hypot(half.x, half.y, half.z)).toBeCloseTo(1)
    expect(half.y).toBeLessThan(-0.8)
    expect(hangs({ x: 3, y: -2.5, z: 1 }, 1)).toEqual({ x: 0, y: -1, z: 0 })
    expect(hangs({ x: 0, y: 5, z: 0 }, 0.5)).toEqual({ x: 0, y: -1, z: 0 }) // the two undo each other
    expect(hangs({ x: 0, y: 0, z: 0 }, 0)).toEqual({ x: 0, y: -1, z: 0 })
  })
})
