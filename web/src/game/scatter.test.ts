// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { scatter } from './scatter'

const SIDE = 32
const pattern = scatter(SIDE)

/** The power of each wave across the square, against white noise's 1. */
function power(values: ArrayLike<number>) {
  const waves: { radius: number; power: number }[] = []
  for (let v = -SIDE / 2; v < SIDE / 2; v++)
    for (let u = -SIDE / 2; u < SIDE / 2; u++) {
      if (!u && !v) continue
      let real = 0
      let imaginary = 0
      for (let k = 0; k < values.length; k++) {
        const angle =
          (2 * Math.PI * (u * (k % SIDE) + v * Math.floor(k / SIDE))) / SIDE
        real += values[k] * Math.cos(angle)
        imaginary += values[k] * Math.sin(angle)
      }
      waves.push({
        radius: Math.hypot(u, v),
        power: ((real * real + imaginary * imaginary) / values.length) * 12,
      })
    }
  return waves
}

describe("the clouds' jitter", () => {
  it('holds every value once, in even steps', () => {
    const sorted = [...pattern].sort((a, b) => a - b)
    expect(sorted).toHaveLength(SIDE * SIDE)
    sorted.forEach((value, k) =>
      expect(value).toBeCloseTo((k + 0.5) / (SIDE * SIDE), 6)
    )
  })

  it('leaves no broad blotches and no lattice, whose stripes looked like cloth', () => {
    const waves = power(pattern)
    const broad = waves.filter((wave) => wave.radius < SIDE / 5)
    expect(
      broad.reduce((sum, wave) => sum + wave.power, 0) / broad.length
    ).toBeLessThan(0.05)
    const tallest = (all: typeof waves) =>
      Math.max(...all.map((wave) => wave.power))
    expect(tallest(waves)).toBeLessThan(15)
    // Interleaved gradient noise, which it replaced.
    const lattice = Array.from(pattern, (_, k) => {
      const inner = (0.06711056 * (k % SIDE) + 0.00583715 * Math.floor(k / SIDE)) % 1
      return (52.9829189 * inner) % 1
    })
    expect(tallest(power(lattice))).toBeGreaterThan(60)
  })
})
