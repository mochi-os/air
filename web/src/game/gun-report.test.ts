// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { audio_gun, burst_length, burst_shape } from './audio'

const RATE = 48000

// loud is the sound's strength over a stretch, root mean square.
const loud = (data: Float32Array, from: number, to: number) => {
  let sum = 0
  for (let i = Math.floor(from); i < Math.floor(to); i++) sum += data[i] ** 2
  return Math.sqrt(sum / (Math.floor(to) - Math.floor(from)))
}

const sounded = () => {
  const log: string[] = []
  ;(globalThis as unknown as { dev_sounds: string[] }).dev_sounds = log
  return log
}

describe("a slower gun's report", () => {
  beforeEach(() => {
    audio_gun(false)
    let state = 1 // the same noise every run
    vi.spyOn(Math, 'random').mockImplementation(() => (state = (state * 48271) % 2147483647) / 2147483647)
  })
  afterEach(() => vi.restoreAllMocks())

  it.each([25, 85 / 3, 42])('counts out %f rounds a second', (rate) => {
    const length = burst_length(rate)
    const data = new Float32Array(Math.round(RATE * length))
    burst_shape(data, RATE, rate)
    const count = Math.round(length * rate)
    expect(count / length).toBeCloseTo(rate, 9) // whole shots, so the loop runs on in time
    const every = data.length / count
    let shots = 0 // over all of them: the rumble can swell in one shot's quiet end
    let between = 0
    for (let n = 0; n < count; n++) {
      const start = n * every
      shots += loud(data, start, start + 0.15 * every)
      between += loud(data, start + 0.7 * every, start + 0.98 * every)
    }
    expect(shots).toBeGreaterThan(2 * between)
    expect(Math.max(...data.map(Math.abs))).toBeLessThan(1.1)
  })

  it('winds down only with turning barrels', () => {
    const log = sounded()
    audio_gun(true, 85 / 3)
    audio_gun(false, 85 / 3)
    expect(log).toEqual(['gunloop'])
    audio_gun(true, 100)
    audio_gun(false, 100)
    expect(log).toEqual(['gunloop', 'gunloop', 'gunspin'])
  })
})
