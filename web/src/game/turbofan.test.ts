// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import airframes from './airframes.json'
import { change, LENGTH, RATE, skewness } from './noise'
import { crackle_shape, engine, haystack, inside, lobe, outside, roar, roar_shape, shaft } from './turbofan'

const radians = (degrees: number) => (degrees * Math.PI) / 180
const dry = { power: 1, reheat: 0 }
const lit = { power: 1, reheat: 1 }
const whole = (o: ReturnType<typeof outside>) => 20 * Math.log10(Math.hypot(o.roar, o.crackle, o.hiss, o.fan))
const from = (kind: string, w: typeof dry, degrees: number, speed = 0) => outside(engine(kind), w, radians(degrees), speed)

describe('turbofan', () => {
  it('is as loud by the angle as an F/A-18 at full dry power was measured', () => {
    // NASA TM-1999-209529: overall dB by the angle off the nose, one engine, 687 m/s
    const measured = [[31, 127.1], [61, 127.9], [90, 129.6], [111, 133.8], [134, 142.5], [156, 139.6]]
    for (const [angle, level] of measured) expect(Math.abs(whole(from('fa18c', dry, angle)) - whole(from('fa18c', dry, 134)) - (level - 142.5))).toBeLessThan(1.5)
  })

  it('swings its loudest to the side in reheat, and closes on the tail at low power', () => {
    const loudest = (w: typeof dry) => Array.from({ length: 19 }, (_, n) => n * 10).reduce((a, b) => (lobe(engine('fa18c'), w, b) > lobe(engine('fa18c'), w, a) ? b : a))
    expect(loudest(lit)).toBeLessThan(loudest(dry))
    expect(loudest(dry)).toBeLessThan(loudest({ power: 0.25, reheat: 0 }))
  })

  it('whines as it comes and roars as it goes', () => {
    const approach = { power: 0.4, reheat: 0 }
    const ahead = from('fa18c', approach, 10, 70)
    const behind = from('fa18c', approach, 140, 70)
    expect(ahead.fan).toBeGreaterThan(2 * Math.hypot(ahead.roar, ahead.crackle))
    expect(Math.hypot(behind.roar, behind.crackle)).toBeGreaterThan(2 * behind.fan)
    expect(from('fa18c', dry, 10).fan).toBe(0) // its own jet drowns it
    expect(from('a10c', dry, 10).fan).toBeGreaterThan(from('a10c', dry, 10).roar) // but not a fan that is most of the engine
  })

  it('is brightest to the side and lowest behind, and lower still in reheat', () => {
    // the loudest third of an octave, Hz: 1,250 to 1,600 abeam, 500 at 134 degrees, 125 at 156
    expect(from('fa18c', dry, 90).pitch).toBeGreaterThan(1250)
    expect(from('fa18c', dry, 90).pitch).toBeLessThan(1600)
    expect(from('fa18c', dry, 134).pitch).toBeCloseTo(500, -1.5)
    expect(from('fa18c', dry, 156).pitch).toBeLessThan(200)
    expect(from('f35a', lit, 135).pitch).toBeLessThan(0.6 * from('f35a', dry, 135).pitch)
  })

  it('is louder with every step of the throttle, and an A-10 quieter than an F-16', () => {
    const e = engine('su57')
    const steps = [0.1, 0.3, 0.6, 1].map((power) => roar(e, { power, reheat: 0 })).concat(roar(e, { power: 1, reheat: 0.5 }), roar(e, lit))
    for (let n = 1; n < steps.length; n++) expect(steps[n]).toBeGreaterThan(steps[n - 1])
    const quieter = whole(from('f16c52', dry, 120, 130)) - whole(from('a10c', dry, 120, 130)) - 3
    expect(quieter).toBeGreaterThan(5)
    expect(shaft({ power: 1, reheat: 1, turning: 0 })).toBe(0)
  })

  it('crackles in reheat as a real one does, and does not without it', () => {
    const torn = new Float32Array(LENGTH)
    crackle_shape(torn)
    const smooth = new Float32Array(LENGTH)
    roar_shape(smooth)
    expect(skewness(change(torn))).toBeGreaterThan(3)
    expect(Math.abs(skewness(change(smooth)))).toBeLessThan(0.2)
    expect(from('fa18c', lit, 120).crackle).toBeGreaterThan(from('fa18c', lit, 120).roar)
    expect(from('fa18c', { power: 0.3, reheat: 0 }, 120).crackle).toBe(0)
    expect(RATE).toBeGreaterThan(16000)
  })

  it('falls away from its loudest pitch as the F404 does', () => {
    // an octave holds twice what the one below it does, 3 dB, over the strength of its pitches
    const octave = (n: number) => haystack(500 * 2 ** n, 500) + 3 * n
    for (const [n, level] of [[-2, -9], [-1, -2], [1, -2], [2, -6], [3, -9], [4, -13]]) expect(Math.abs(octave(n) - level)).toBeLessThan(1.6)
  })

  it('loses its roar in the seat past the speed of sound', () => {
    expect(inside(engine('f22'), dry, 1.3).rumble).toBeLessThan(0.7 * inside(engine('f22'), dry, 0.8).rumble)
  })

  it('knows the engines of every aircraft that has jets', () => {
    const kinds = Object.keys(airframes.aircraft).filter((kind) => !/^(sr22|h125)/.test(kind))
    expect(kinds.length).toBeGreaterThan(10)
    for (const kind of kinds) if (kind !== 'fa18c') expect(engine(kind), kind).not.toBe(engine('fa18c'))
  })
})
