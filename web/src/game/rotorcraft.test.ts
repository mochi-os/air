// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { H125, LEVEL, lever, loops, mix, RATE, running, sounding, taken, THUMP, thump, told, type Voice } from './rotorcraft'

const all = loops(H125), made = Object.fromEntries((Object.keys(all) as Voice[]).map((name) => { const d = new Float32Array(Math.round(all[name].length * RATE)); all[name].fill(d); return [name, d] })) as Record<Voice, Float32Array>
// share is how much of a loop's power lies on one pitch.
const share = (d: Float32Array, pitch: number) => {
  let a = 0, b = 0, sum = 0
  for (let i = 0; i < d.length; i++) {
    const p = (2 * Math.PI * pitch * i) / RATE
    a += d[i] * Math.cos(p)
    b += d[i] * Math.sin(p)
    sum += d[i] * d[i]
  }
  return (2 * (a * a + b * b)) / (d.length * sum)
}
const peak = (d: Float32Array) => d.reduce((most, v) => Math.max(most, Math.abs(v)), 0)

const flown = { rotor: 1, gas: 0.94, torque: 0.75, slap: 0, speed: 57, sink: 0, shake: 0, fire: 0.8, slide: null }
const cabin = { power: true, pump: false, spark: false, brake: false }
// power is a loop's between two pitches, a share of the whole.
const between = (d: Float32Array, low: number, high: number) => {
  const step = (high - low) / 160
  let sum = 0
  for (let k = 0; k < 160; k++) sum += share(d.subarray(0, 12000), low + (k + 0.5) * step)
  return (sum * step) / (RATE / 12000)
}

describe("a helicopter's sound", () => {
  it("sounds each blade's passing at its rotor's rate, and each shaft's own tones", () => {
    expect(share(made.main, 19.3)).toBeGreaterThan(0.1) // three blades at 386 rpm
    expect(share(made.main, 24)).toBeLessThan(0.02)
    expect(share(made.tail, 67.4)).toBeGreaterThan(0.2)
    expect(share(made.gears, 99 * (386 / 60))).toBeGreaterThan(0.2) // the main gearbox's loudest
    expect(share(made.gas, 868.5)).toBeGreaterThan(0.03)
  })

  it('repeats without a click, never past full scale', () => {
    for (const [name, d] of Object.entries(made)) {
      expect(peak(d), name).toBeLessThan(1)
      const steps = d.map((v, i) => Math.abs(v - d[(i + 1) % d.length]))
      expect(steps[steps.length - 1], name).toBeLessThanOrEqual(peak(steps.subarray(0, -1)))
      expect(Math.abs(d.reduce((sum, v) => sum + v, 0) / d.length), name).toBeLessThan(0.02)
    }
  })

  it('makes each loop as loud as the next, for a gain to be a loudness', () => {
    for (const [name, d] of Object.entries(made)) if (name !== 'spark') expect(Math.sqrt(d.reduce((sum, v) => sum + v * v, 0) / d.length), name).toBeCloseTo(LEVEL, 2)
  })

  it('rushes as evenly from octave to octave as the recordings do', () => {
    const octaves = [250, 500, 1000, 2000].map((middle) => 10 * Math.log10(between(made.air, middle / Math.SQRT2, middle * Math.SQRT2)))
    expect(Math.max(...octaves) - Math.min(...octaves)).toBeLessThan(3)
  })

  it('goes with the shafts and the torque, and is silent stopped', () => {
    const still = mix({ ...flown, rotor: 0, gas: 0, torque: 0, speed: 0, fire: 0 }, false), idle = mix({ ...flown, rotor: 0.65, gas: 0.68, torque: 0.05, speed: 0 }, false), cruise = mix(flown, false)
    expect(Object.values(still.gain).every((g) => g === 0)).toBe(true)
    expect(still.air).toMatchObject({ steady: 0, beaten: 0 })
    for (const name of ['main', 'tail', 'gears'] as const) expect(idle.gain[name], name).toBeLessThan(cruise.gain[name])
    expect(cruise.pace).toMatchObject({ main: 1, tail: 1, gears: 1, gas: 0.94 })
    expect(mix({ ...flown, slap: 1 }, false).gain.main).toBeGreaterThan(cruise.gain.main)
    expect(mix({ ...flown, slap: 1 }, true).air.beaten).toBeGreaterThan(mix(flown, true).air.beaten)
  })

  it('brings the wind up with its speed, most of what is heard at its fastest', () => {
    const steady = (speed: number) => mix({ ...flown, speed }, false).air.steady
    expect(steady(40)).toBeGreaterThan(steady(0) * 1.1)
    expect(steady(70)).toBeGreaterThan(steady(0) * 1.8)
  })

  it('shakes with the rotor in the cabin alone, and not for its angle to the air', () => {
    expect(mix(flown, false).gain.shake).toBe(0)
    expect(mix({ ...flown, shake: 0.5 }, false).gain.shake).toBeGreaterThan(0.1)
    expect(mix({ ...flown, shake: 1 }, false).gain.shake).toBeGreaterThan(mix({ ...flown, shake: 0.5 }, false).gain.shake)
    expect(mix({ ...flown, shake: 1 }, true).gain.shake).toBe(0)
  })

  it('scrapes as its skids slide, and rubs as its brake holds a rotor that turns', () => {
    const scrape = (o: object) => mix({ ...flown, rotor: 0.2, ...o }, false).gain.scrape
    for (const quiet of [scrape({}), scrape({ slide: 0.1 }), scrape({ cabin }), scrape({ rotor: 0, cabin: { ...cabin, brake: true } })]) expect(quiet).toBe(0)
    expect(scrape({ slide: 6 })).toBeGreaterThan(scrape({ slide: 1 }))
    expect(scrape({ cabin: { ...cabin, brake: true } })).toBeGreaterThan(0)
  })

  it("has the compressor's rising note at a start, and the fire's roar once it is lit", () => {
    const start = (gas: number, fire: number) => mix({ ...flown, rotor: 0, torque: 0, speed: 0, gas, fire }, true)
    expect(start(0.2, 0).gain.compressor).toBeGreaterThan(0)
    expect(start(0.25, 0).pace.compressor).toBeCloseTo(1, 6)
    expect(start(0.7, 1).gain.compressor).toBe(0)
    expect(start(0.2, 0).air.steady).toBe(0)
    expect(start(0.2, 1).air.steady).toBeGreaterThan(0)
  })

  it('has its blades heard one by one as they slow', () => {
    const air = (rotor: number) => mix({ ...flown, gas: 0, fire: 0, torque: 0, speed: 0, rotor }, false).air
    expect(air(0.3).beaten).toBeGreaterThan(2 * air(0.3).steady)
    expect(air(0.3).beaten).toBeGreaterThan(2 * air(1).beaten)
  })

  it('keeps the hum, the pump and the igniters inside', () => {
    const all = { ...flown, cabin: { power: true, pump: true, spark: true, brake: true } }
    for (const name of ['hum', 'pump', 'spark'] as const) {
      expect(mix(all, false).gain[name], name).toBeGreaterThan(0)
      expect(mix(all, true).gain[name], name).toBe(0)
      expect(mix(flown, false).gain[name], name).toBe(0)
    }
  })

  it('thumps once, from silence to silence', () => {
    const d = new Float32Array(Math.round(THUMP * RATE))
    thump(d)
    expect(peak(d)).toBeLessThan(1)
    expect(peak(d)).toBeGreaterThan(0.4)
    expect(Math.abs(d[0]) + Math.abs(d[d.length - 1])).toBeLessThan(0.01)
    expect(peak(d.subarray(-2000))).toBeLessThan(0.05)
  })

  it('holds the horn for a slow rotor and breaks it for a fast one', () => {
    const over = (alarm: 'low' | 'high' | 'over') => Array.from({ length: 60 }, (_, i) => sounding(alarm, i / 60) > 0)
    expect(over('low').every(Boolean)).toBe(true)
    expect(over('over').every(Boolean)).toBe(true)
    const broken = over('high')
    expect(broken.filter(Boolean)).toHaveLength(30)
    expect(broken.filter((v, i) => i && v !== broken[i - 1])).toHaveLength(5)
    expect(sounding(null, 0)).toBe(0)
  })
})

describe("a helicopter's running start", () => {
  it("writes the drive's words and no others, and a jet's not at all", () => {
    const layout = { engine: 2, rundown: 12, stabilator: 17 }, words = new Float64Array(20).fill(7)
    expect(running('fa18c', words, layout)).toBe(false)
    expect([...words].every((v) => v === 7)).toBe(true)
    expect(running('h125', words, layout)).toBe(true)
    expect([0, 1, 10, 11, 16, 19].map((i) => words[i])).toEqual([7, 7, 7, 7, 7, 7])
    expect(words[4]).toBe(1) // the rotor at its rated speed
    expect([...words.slice(13, 16)]).toEqual([0, 0, 0])
  })
  it('is handed over with the lever where its blades stand, and a jet is not', () => {
    const at = (degrees: number) => lever('h125', [0, (degrees * Math.PI) / 180], { trailing: 1 })
    expect(at(0.5)).toBeCloseTo(0, 9)
    expect(at(7.75)).toBeCloseTo(0.5, 9)
    expect(at(20)).toBe(1)
    expect(lever('fa18c', [0, 0.1], { trailing: 1 })).toBeNull()
  })
})

describe("a helicopter's drive in a recording", () => {
  const layout = { engine: 2, rundown: 10, engine_harm: 14, flap: 18 }
  it('comes back as it was, and nothing else is written', () => {
    const flown = Array.from({ length: 20 }, (_, i) => i + 0.5), read = new Array(20).fill(-1)
    const kept = told('h125', flown, layout)!
    expect(kept.slice(0, 3)).toEqual([2.5, 3.5, 10.5]) // where a propeller's engine has its own, first
    expect(taken(kept.join('|'), read, layout)).toBe(true)
    expect(read.map((v, i) => (v === -1 ? null : v === flown[i]))).toEqual([null, null, ...Array(8).fill(true), true, null, null, null, ...Array(5).fill(true), null])
  })
  it("leaves a jet's or an older recording's words alone", () => {
    const read = new Array(20).fill(-1)
    expect(told('sr22', read, layout)).toBeNull()
    for (const channel of [undefined, '', '0.9|0.7|0.4']) expect(taken(channel, read, layout)).toBe(false)
    expect(read.every((v) => v === -1)).toBe(true)
  })
})
