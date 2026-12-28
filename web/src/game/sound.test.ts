// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { blades_shape, exhaust_shape, LOOP, mix, SHAFT } from './piston'

const RATE = 24000
const made = (length: number, fill: (d: Float32Array) => void) => {
  const d = new Float32Array(Math.ceil(length * RATE))
  fill(d)
  return d
}
// share is how much of a loop's power lies on one pitch.
const share = (d: Float32Array, pitch: number) => {
  let a = 0, b = 0, all = 0
  for (let i = 0; i < d.length; i++) {
    const p = (2 * Math.PI * pitch * i) / RATE
    a += d[i] * Math.cos(p)
    b += d[i] * Math.sin(p)
    all += d[i] * d[i]
  }
  return (2 * (a * a + b * b)) / (d.length * all)
}
const peak = (d: Float32Array) => d.reduce((most, v) => Math.max(most, Math.abs(v)), 0)

describe('a piston engine’s sound', () => {
  const exhaust = made(LOOP, exhaust_shape)

  it('fires three times a turn, the cylinders not quite alike', () => {
    expect(share(exhaust, 120)).toBeGreaterThan(0.25)
    expect(share(exhaust, 60)).toBeGreaterThan(0.0005) // the banks' difference
    expect(share(exhaust, 120)).toBeGreaterThan(5 * share(exhaust, 60))
    expect(share(exhaust, 133)).toBeLessThan(0.001)
  })

  it('sounds each blade’s passing', () => {
    for (const blades of [3, 4]) {
      const d = made(LOOP, (own) => blades_shape(own, blades))
      expect(share(d, 40 * blades), `${blades}`).toBeGreaterThan(0.25)
      expect(share(d, 40)).toBeLessThan(0.001)
      expect(peak(d)).toBeLessThan(1)
      expect(Math.abs(d.reduce((sum, v) => sum + v, 0) / d.length)).toBeLessThan(0.01)
    }
  })

  it('repeats without a click, never past full scale', () => {
    expect(peak(exhaust)).toBeLessThan(1)
    const steps = exhaust.map((v, i) => Math.abs(v - exhaust[(i + 1) % exhaust.length]))
    expect(steps[steps.length - 1]).toBeLessThanOrEqual(peak(steps.subarray(0, -1)))
  })

  it('goes with the shaft and the power, and is silent stopped', () => {
    const cruise = mix({ speed: SHAFT, power: 0.75, blades: 3 }, false)
    expect(cruise.pace).toBe(1)
    const idle = mix({ speed: 84, power: 0.05, blades: 3 }, false)
    expect(idle.exhaust).toBeLessThan(cruise.exhaust / 2)
    expect(idle.blades).toBeLessThan(cruise.blades / 10)
    const dead = mix({ speed: 180, power: 0, blades: 3 }, false) // windmilling
    expect(dead.exhaust).toBe(0)
    expect(dead.blades).toBeGreaterThan(0)
    expect(mix({ speed: 0, power: 0, blades: 3 }, true)).toMatchObject({ pace: 0, exhaust: 0, blades: 0 })
    expect(mix({ speed: SHAFT, power: 0.75, blades: 3 }, true).muffle).toBeGreaterThan(2 * cruise.muffle) // outside, nothing muffles it
  })
})
