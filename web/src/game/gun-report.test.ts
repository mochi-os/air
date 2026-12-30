// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { audio_battery, audio_gun, BLAST_REACH, burst_length, follow } from './audio'
import { burst_shape, stream_shape } from './shots'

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

describe("a ship's fast gun", () => {
  it('fires its rounds at its rate, whole ones, within what the bus takes', () => {
    let state = 1
    vi.spyOn(Math, 'random').mockImplementation(() => (state = (state * 48271) % 2147483647) / 2147483647)
    const rounds = 38
    const data = new Float32Array(Math.round((RATE * rounds) / 75))
    stream_shape(data, RATE, 75)
    const every = RATE / 75
    let [shots, between] = [0, 0]
    for (let n = 0; n < rounds; n++) {
      shots += loud(data, n * every, (n + 0.2) * every)
      between += loud(data, (n + 0.7) * every, (n + 0.98) * every)
    }
    expect(shots).toBeGreaterThan(1.5 * between)
    expect(Math.max(...data.map(Math.abs))).toBeLessThan(1.8)
    vi.restoreAllMocks()
  })

  it('runs one burst into the next, and starts afresh after a pause', () => {
    expect(follow(10, -Infinity)).toEqual({ at: 10, on: false })
    expect(follow(10.5, 10.5067)).toEqual({ at: 10.5067, on: true }) // told a frame early or late
    expect(follow(10.55, 10.5067)).toEqual({ at: 10.5067, on: true })
    expect(follow(12, 10.5)).toEqual({ at: 12, on: false })
    expect(follow(10, 10.5)).toBeNull() // still sounding: the world runs fast
  })

  it('is heard as far as a burst is, and no further', () => {
    const log = sounded()
    audio_battery('1 gun', 38, 75, BLAST_REACH + 1, 0, 0, 0)
    audio_battery('1 gun', 0, 75, 100, 0, 0, 0)
    expect(log).toEqual([])
    audio_battery('1 gun', 38, 75, BLAST_REACH - 100, 0, 0, 0)
    expect(log).toEqual(['battery'])
  })
})
