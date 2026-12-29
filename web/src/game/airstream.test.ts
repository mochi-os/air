// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { airstream, pressure } from './airstream'

const decibels = (a: number, b: number) => 20 * Math.log10(a / b)

describe('airstream', () => {
  it('grows 12 dB with each doubling of speed', () => {
    expect(decibels(airstream(180, 0).gain, airstream(90, 0).gain)).toBeCloseTo(12, 0)
  })

  it('is quieter high up at the same speed', () => {
    expect(airstream(250, 11000).gain).toBeLessThan(0.4 * airstream(250, 0).gain)
    expect(pressure(100, 0)).toBeCloseTo(6125, 0)
  })

  it('shakes harder near the speed of sound', () => {
    const over = (mach: number) => airstream(mach * 295, 11000).gain / pressure(mach * 295, 11000)
    expect(decibels(over(0.98), over(0.8))).toBeGreaterThan(2)
    expect(over(1.3)).toBeCloseTo(over(0.8), 5)
  })

  it('roars with the gear out, lower', () => {
    expect(airstream(75, 0, 1).gain).toBeGreaterThan(2 * airstream(75, 0, 0).gain)
    expect(airstream(75, 0, 1).top).toBeLessThan(airstream(75, 0, 0).top)
  })
})
