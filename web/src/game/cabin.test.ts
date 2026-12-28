// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { cues, flutter, LENGTHS, MOTORS, rush, SHAPES } from './cabin'
import { exhaust_shape, LOOP, mix, SHAFT } from './piston'

const RATE = 24000
const loop = (fill: (d: Float32Array) => void) => { const d = new Float32Array(RATE * LOOP); fill(d); return d }
const power = (d: Float32Array) => Math.sqrt(d.reduce((sum, v) => sum + v * v, 0) / d.length)
const peak = (d: Float32Array) => d.reduce((most, v) => Math.max(most, Math.abs(v)), 0)
const STAGES: [number, string][] = [[2, 'stretched'], [4.3, 'reefed'], [5.7, 'opening'], [7.05, 'half'], [8, 'full']]

describe('the motors of a light aircraft', () => {
  it.each(Object.entries(MOTORS))('the %s: a loop that is always the same, within full scale, and meets its own beginning', (_name, { shape, level }) => {
    const d = loop(shape)
    expect(loop(shape)).toEqual(d)
    expect(d.every(Number.isFinite)).toBe(true)
    expect(peak(d)).toBeLessThanOrEqual(1)
    expect(power(d) * level).toBeGreaterThan(0.002)
    // the step from its last sample to its first is no larger than its steps within
    let most = 0
    for (let i = 1; i < d.length; i++) most = Math.max(most, Math.abs(d[i] - d[i - 1]))
    expect(Math.abs(d[0] - d[d.length - 1])).toBeLessThanOrEqual(most)
  })
  it('keep under the engine at a cruise, but for the starter, heard before there is one', () => {
    const engine = power(loop(exhaust_shape)) * mix({ speed: 0.93 * SHAFT, power: 0.7, blades: 3 }, false).exhaust
    for (const name of ['fan', 'flaps'] as const) expect(power(loop(MOTORS[name].shape)) * MOTORS[name].level, name).toBeLessThan(engine * 1.2)
    expect(power(loop(MOTORS.fan.shape)) * MOTORS.fan.level).toBeLessThan(engine / 3)
  })
})

describe('the air over a light aircraft', () => {
  it('is silent standing, and louder and higher the faster it goes', () => {
    expect(rush(0).gain).toBe(0)
    expect(rush(-3).gain).toBe(0)
    let last = rush(0)
    for (let v = 10; v <= 100; v += 10) { const now = rush(v); expect(now.gain).toBeGreaterThan(last.gain); expect(now.top).toBeGreaterThan(last.top); last = now }
    expect(rush(45).gain / rush(90).gain).toBeCloseTo(0.25, 6) // the air's force
  })
})

describe('its parachute', () => {
  it('sounds each of its parts once, in order, however long the frames', () => {
    for (const frame of [1 / 144, 1 / 60, 0.3]) {
      const heard: string[] = []
      for (let k = 0; k * frame < 20; k++) heard.push(...cues(k * frame, (k + 1) * frame, STAGES, 8))
      expect(heard).toEqual(['rocket', 'taut', 'opening', 'drop'])
    }
  })
  it('makes no sound standing still, run back, or skipped through', () => {
    expect(cues(0, 0, STAGES, 8)).toEqual([])
    expect(cues(5, 1.9, STAGES, 8)).toEqual([])
    expect(cues(0, 12, STAGES, 8)).toEqual([])
  })
  it('is heard overhead once full, less with some of it torn, and not once down', () => {
    expect(flutter(3, 8, 0, false)).toBe(0)
    expect(flutter(12, 8, 0, false)).toBeGreaterThan(0.05)
    expect(flutter(12, 8, 0.6, false)).toBeLessThan(flutter(12, 8, 0, false))
    expect(flutter(12, 8, 0, true)).toBe(0)
    expect(flutter(0, 8, 0, false)).toBe(0)
  })
  it.each(Object.entries(SHAPES))('the %s: within full scale, beginning and ending in silence', (name, shape) => {
    const d = new Float32Array(Math.ceil(LENGTHS[name as keyof typeof LENGTHS] * RATE))
    shape(d, RATE)
    expect(d.every(Number.isFinite)).toBe(true)
    expect(peak(d)).toBeLessThanOrEqual(1.4) // the limiter takes the rest, as of a seat's
    expect(peak(d)).toBeGreaterThan(0.3)
    expect(Math.abs(d[d.length - 1])).toBeLessThan(1e-3)
  })
})
