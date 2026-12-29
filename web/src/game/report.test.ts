// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { dice } from './noise'
import { BOOM, boom_shape, boomed, detonation_shape, lasts, type Medium, rolling, sized, splashed } from './report'

const RATE = 8000
const burst = (size: number, medium: Medium) => {
  const d = new Float32Array(Math.round(RATE * lasts(size, medium)))
  detonation_shape(d, RATE, size, medium, dice(5))
  return d
}
const energy = (d: Float32Array, from = 0, to = Infinity) => d.slice(from * RATE, Math.min(to * RATE, d.length)).reduce((sum, v) => sum + v * v, 0)
// bright is how much of a sound is in its sample to sample changes: high for a hiss, low for a rumble
const bright = (d: Float32Array) => energy(d.map((v, i) => v - (d[i - 1] ?? 0))) / energy(d)

describe('report', () => {
  it('lays a bigger burst lower and longer', () => {
    const small = burst(0.5, 'air')
    const great = burst(8, 'air')
    expect(bright(great)).toBeLessThan(0.7 * bright(small))
    expect(energy(great, 0.5) / energy(great)).toBeGreaterThan(2 * (energy(small, 0.5) / energy(small)))
    expect(sized(0.1)).toBe(0.5)
    expect(sized(5)).toBe(4)
    expect(sized(1)).toBe(1)
  })

  it('goes on after a burst on the ground, the sea or a ship as the air alone does not', () => {
    const sharp = (medium: Medium) => burst(1, medium).map((v, i, d) => v - (d[i - 1] ?? 0))
    const edge = (medium: Medium) => energy(sharp(medium), 0, 0.02)
    const after = (medium: Medium) => energy(sharp(medium), 1, 2) // what comes down after it hisses and rings over the rumble
    for (const medium of ['ground', 'sea'] as const) expect(after(medium), medium).toBeGreaterThan(2 * after('air'))
    expect(energy(burst(1, 'ship'), 0.3, 2)).toBeGreaterThan(1.5 * energy(burst(1, 'air'), 0.3, 2)) // her hull rings on
    expect(edge('sea')).toBeLessThan(0.3 * edge('air')) // the water takes the crack
  })

  it('rolls from afar, less high up, and not at all beside it', () => {
    expect(rolling(50, 0)).toBe(0)
    expect(rolling(3000, 0)).toBe(1)
    expect(rolling(3000, 9000)).toBeLessThan(0.5)
  })

  it('booms twice', () => {
    const d = new Float32Array(RATE * BOOM)
    boom_shape(d, RATE, dice(3))
    const mean = (from: number) => d.slice(from, from + 8).reduce((sum, v) => sum + v, 0) / 8 // over a millisecond, the hiss of a crack left out
    const jumps = Array.from({ length: d.length - 24 }, (_, i) => [mean(i + 16) - mean(i), (i + 12) / RATE]).filter(([jump]) => jump > 0.35).map(([, at]) => at)
    expect(Math.abs(d[0])).toBeLessThan(0.1)
    expect(mean(8)).toBeGreaterThan(0.4) // the nose's
    expect(jumps.some((at) => at > 0.095 && at < 0.105)).toBe(true) // the tail's
    expect(jumps.every((at) => at < 0.11)).toBe(true)
    expect(boomed(1000, 1.2)).toBeGreaterThan(boomed(8000, 1.2))
  })

  it('hears no splash from far off', () => {
    expect(splashed(3000)).toBe(0)
    expect(splashed(100, 1)).toBeGreaterThan(splashed(600, 1))
  })
})
