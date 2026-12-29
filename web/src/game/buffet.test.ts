// Mochi Air app: How buffet shakes the pilot's eye, tested
// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { airframe } from './airframes'
import { pace, REACH, type Rhythm, Shaking, sound } from './buffet'

const HORNET: Rhythm = { modes: [5.6, 9.3, 15], hum: 44 }

// even is a repeatable run of even random numbers (mulberry32).
function even(seed: number): () => number {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

// drawn is the shaking at so many frames a second.
function drawn(rate: number, seconds: number, strength: number): { up: number[]; side: number[]; fore: number[] } {
  const shaking = new Shaking(even(7)), run = { up: [] as number[], side: [] as number[], fore: [] as number[] }
  for (let i = 0; i < rate * seconds; i++) {
    const { up, side, fore } = shaking.step(1 / rate, strength, HORNET)
    if (i > rate * 2) { run.up.push(up); run.side.push(side); run.fore.push(fore) }
  }
  return run
}
const size = (run: number[]) => Math.sqrt(run.reduce((sum, v) => sum + v * v, 0) / run.length)

// alike is how alike the shaking is to itself so many frames later, 1 to -1.
function alike(run: number[], later: number): number {
  let sum = 0
  for (let i = later; i < run.length; i++) sum += run[i] * run[i - later]
  return sum / (run.length - later) / size(run) ** 2
}

describe('the shaking of the seat', () => {
  it('is the same at any frame rate', () => {
    const runs = [30, 60, 150].map((rate) => ({ rate, up: drawn(rate, 900, 0.6).up }))
    for (const { rate, up } of runs) {
      expect(size(up) / size(runs[0].up), `its size at ${rate}`).toBeCloseTo(1, 1)
      for (const frames of [1, 2, 3, 6]) expect(Math.abs(alike(up, (frames * rate) / 30) - alike(runs[0].up, frames)), `${frames}/30 s on, at ${rate}`).toBeLessThan(0.06)
    }
  })

  it('swings at the airframe’s own frequencies, the quick ones first and the slow ones at its hardest', () => {
    const crossings = (strength: number) => {
      const { up } = drawn(240, 300, strength)
      return up.filter((v, i) => i > 0 && v > 0 !== up[i - 1] > 0).length / 2 / 298
    }
    expect(pace(0.1, HORNET)).toBeCloseTo(15)
    expect(pace(0.56, HORNET)).toBeCloseTo(8.3, 0)
    expect(pace(1, HORNET)).toBeCloseTo(5.6)
    expect(crossings(0.15)).toBeGreaterThan(1.5 * crossings(1))
  })

  it('grows with its strength, mostly up and down', () => {
    const light = drawn(60, 300, 0.3), hard = drawn(60, 300, 1)
    expect(size(light.up)).toBeGreaterThan(0.001)
    expect(size(light.up)).toBeLessThan(0.0014)
    expect(size(hard.up)).toBeGreaterThan(2.5 * size(light.up))
    expect(size(hard.up)).toBeGreaterThan(2 * size(hard.side))
    expect(size(hard.side)).toBeGreaterThan(1.5 * size(hard.fore))
  })

  it('never moves the eye past its reach', () => {
    expect(REACH).toBeLessThan(0.01)
    const wild = new Shaking(even(3)), furthest = { plain: 0, wild: 0 }
    for (let i = 0; i < 20000; i++) {
      const { up, side, fore } = wild.step(1 / 60, 40, HORNET)
      furthest.plain = Math.max(furthest.plain, Math.hypot(up, side, fore))
    }
    let turn = 0
    const extreme = new Shaking(() => (turn++ % 2 ? 0 : 1 - 1e-12))
    for (let i = 0; i < 200; i++) {
      const { up, side, fore } = extreme.step(1, 1, HORNET)
      furthest.wild = Math.max(furthest.wild, Math.hypot(up, side, fore))
    }
    expect(furthest.plain).toBeGreaterThan(0.007)
    expect(furthest.plain).toBeLessThanOrEqual(REACH)
    expect(furthest.wild).toBeGreaterThan(0.0085)
    expect(furthest.wild).toBeLessThanOrEqual(REACH)
  })

  it('tells at once, stands still while no time passes, and stops with its cause', () => {
    const shaking = new Shaking(even(5))
    for (let i = 0; i < 60; i++) expect(Math.hypot(...Object.values(shaking.step(1 / 60, 0, HORNET)))).toBe(0)
    const knock = { ...shaking.step(1 / 60, 0.8, HORNET) }
    expect(Math.hypot(knock.up, knock.side, knock.fore)).toBeGreaterThan(0.0005)
    expect(shaking.step(0, 0.8, HORNET)).toEqual(knock)
    expect(Math.abs(shaking.step(1 / 60, 0, HORNET).up)).toBe(0)
  })
})

describe('what is heard of it', () => {
  it('is a rumble at its beat, and a hum of its own from half strength', () => {
    expect(sound(0.3, 0, HORNET)).toEqual({ rumble: 0.27, beat: pace(0.3, HORNET), hum: 0 })
    expect(sound(1, 0, HORNET).hum).toBeCloseTo(1.1)
    expect(sound(0, 1, HORNET), 'rough air shakes no fin').toMatchObject({ rumble: 0.9, hum: 0 })
    expect(sound(1, 0, { modes: HORNET.modes }).hum).toBe(0)
  })
})

describe('the F/A-18C', () => {
  it('shakes at its wing’s, its fuselage’s and its fins’ frequencies', () => {
    expect(airframe('fa18c').shake).toEqual(HORNET)
  })
})
