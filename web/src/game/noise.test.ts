// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { change, coloured, dice, skewness, steepened } from './noise'

const RATE = 24000
const laid = (power: (pitch: number) => number, seed = 1) => {
  const d = new Float32Array(1 << 15)
  coloured(d, RATE, power, 0.2, seed)
  return d
}
const loud = (d: Float32Array) => Math.sqrt(d.reduce((sum, v) => sum + v * v, 0) / d.length)
// level is a loop's power about one pitch, dB, over a tenth of an octave.
function level(d: Float32Array, pitch: number): number {
  let sum = 0
  let n = 0
  for (let k = Math.ceil((pitch / 1.035) * (d.length / RATE)); (k * RATE) / d.length < pitch * 1.035; k++, n++) {
    let a = 0
    let b = 0
    for (let i = 0; i < d.length; i++) {
      a += d[i] * Math.cos((2 * Math.PI * k * i) / d.length)
      b += d[i] * Math.sin((2 * Math.PI * k * i) / d.length)
    }
    sum += a * a + b * b
  }
  return 10 * Math.log10(sum / n)
}

describe('noise', () => {
  it('has the spectrum and the strength it is given', () => {
    const slope = laid((pitch) => (pitch < 60 ? -100 : -20 * Math.log10(pitch / 100)))
    expect(loud(slope)).toBeCloseTo(0.2, 4)
    expect(level(slope, 400) - level(slope, 1600)).toBeGreaterThan(9)
    expect(level(slope, 400) - level(slope, 1600)).toBeLessThan(15)
    expect(level(slope, 40)).toBeLessThan(level(slope, 400) - 40)
  })
  it('runs into its own start, is the same for a seed and another for another', () => {
    const one = laid((pitch) => -20 * Math.log10(pitch))
    const steps = change(one).map(Math.abs)
    expect(steps[0]).toBeLessThan(4 * loud(change(one)))
    expect(laid((pitch) => -20 * Math.log10(pitch))).toEqual(one)
    const [flat, other] = [1, 2].map((seed) => laid(() => 0, seed)) // as many pitches as there are, so that two by chance alike are far off
    expect(Math.abs(flat.reduce((sum, v, i) => sum + v * other[i], 0) / flat.length)).toBeLessThan(0.1 * loud(flat) * loud(other))
    const random = dice(5)
    const draws = Array.from({ length: 2000 }, random)
    expect(Math.min(...draws)).toBeGreaterThanOrEqual(0)
    expect(Math.max(...draws)).toBeLessThan(1)
    expect(draws.reduce((sum, v) => sum + v, 0) / draws.length).toBeCloseTo(0.5, 1)
  })
  it('steepens into shocks, which rise at once and fall slowly, as strong as before', () => {
    const wave = laid((pitch) => (pitch < 100 || pitch > 700 ? -60 : 0))
    expect(Math.abs(skewness(change(wave)))).toBeLessThan(0.2)
    const before = loud(wave)
    steepened(wave, 14)
    expect(loud(wave)).toBeCloseTo(before, 4)
    expect(skewness(change(wave))).toBeGreaterThan(3)
    expect(wave.every(Number.isFinite)).toBe(true)
  })
})
