// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'

import { blowing, type Disc, hovering, MOST, outflow, puffs, raised, running, SEA, type Surface } from './rotorcraft-wash'

const DISC: Disc = { radius: 5.345, above: 1.9, load: 23.4 } // an H125 of 2,100 kg
const STILL = { x: 0, z: 0 }

// chance is the same row of numbers from 0 to 1 every time.
function chance(): () => number {
  let seed = 11
  return () => (seed = (seed * 16807) % 2147483647) / 2147483647
}

// second is all that is raised in a second of 60 frames.
function second(surface: Surface, speed: number, share = 1) {
  const random = chance(), all = []
  let rest = 0
  for (let i = 0; i < 60; i++) {
    const some = puffs(DISC, surface, speed, 1 / 60, rest, random, share)
    rest = some.rest
    all.push(...some.puffs)
  }
  return all
}

describe("a helicopter's wash", () => {
  it('is drawn through the disc as momentum theory has it', () => {
    expect(hovering(DISC, 0)).toBeCloseTo(9.68, 2) // √(T / 2ρA)
    expect(hovering(DISC, 40)).toBeCloseTo(9.68 ** 2 / 40, 1) // fast, v²/V
  })

  it("runs out over the ground at the disc's loading one diameter off, and slower with the distance", () => {
    const { speed } = outflow(DISC, hovering(DISC, 0), 0, STILL)
    const pressure = (out: number) => 0.5 * 1.225 * blowing(DISC, speed, out) ** 2
    expect(pressure(10.69)).toBeCloseTo(23.4 * 9.80665, 0)
    expect(pressure(21.38)).toBeCloseTo((23.4 * 9.80665) / 4, 0)
    expect(blowing(DISC, speed, 0)).toBe(0)
  })

  it('loses little from three radii up and nearly all from sixty', () => {
    const from = (radii: number) => outflow(DISC, 9.68, radii * DISC.radius, STILL).speed / 19.36
    expect(from(3)).toBeGreaterThan(0.9)
    expect(from(60)).toBeLessThan(0.13)
  })

  it('is left behind a rotor that goes on', () => {
    const behind = outflow(DISC, 9.68, 10, { x: 8, z: -2 })
    expect(behind.x).toBeCloseTo(-8 * (10 / 19.36), 5)
    expect(behind.z).toBeCloseTo(2 * (10 / 19.36), 5)
    expect(outflow(DISC, 0, 10, { x: 8, z: 0 })).toEqual({ speed: 0, x: -0, z: -0 })
  })

  it('raises dust and spray from a hover, and neither from a rotor that idles or passes at speed', () => {
    for (const surface of ['ground', 'water'] as const) {
      expect(second(surface, outflow(DISC, 9.68, 5, STILL).speed).length, surface).toBeGreaterThan(15)
      expect(second(surface, outflow(DISC, 2.377, 3, STILL).speed), surface).toEqual([]) // on its skids, the lever down
      expect(second(surface, outflow(DISC, hovering(DISC, 50), 10, { x: 50, z: 0 }).speed), surface).toEqual([])
      expect(second(surface, outflow(DISC, 9.68, 120, STILL).speed), surface).toEqual([])
    }
    expect(raised('water', 12)).toBeLessThan(raised('ground', 12))
  })

  it('lays it in a ring clear of the skids that runs outward', () => {
    const all = second('ground', 19)
    for (const p of all) {
      const out = Math.hypot(p.x, p.z)
      expect(out).toBeGreaterThan(DISC.radius - 0.01)
      expect(p.vx * p.x + p.vz * p.z).toBeGreaterThan(0)
      expect(p.vy).toBeGreaterThan(0)
    }
    const round = [0, 0, 0, 0]
    for (const p of all) round[(p.x > 0 ? 1 : 0) + (p.z > 0 ? 2 : 0)]++
    expect(Math.min(...round)).toBeGreaterThan(2)
  })

  it('raises as much however the time is cut up, and half as much at half the share', () => {
    const whole = puffs(DISC, 'ground', 40, 1, 0, chance()).puffs.length, cut = second('ground', 40).length
    expect(Math.abs(whole - cut)).toBeLessThan(10)
    expect(second('ground', 40, 0.5).length / cut).toBeCloseTo(0.5, 0)
  })

  it('lies on the surface as it spreads: no puff ends clear of it, nor is half of it cut off by it', () => {
    for (const surface of ['ground', 'water'] as const)
      for (const p of second(surface, 19)) {
        const wide = p.wide + p.creep * p.life, middle = p.y + p.vy / p.drag! // where the air has stopped it
        expect(p.y).toBeCloseTo(0.35 * p.wide, 6)
        expect(middle).toBeGreaterThan(0.3 * wide)
        expect(middle).toBeLessThan(0.75 * wide)
        expect(p.hides).toBeGreaterThan(0)
        expect(p.hides, 'thin enough to see the ground through').toBeLessThanOrEqual(0.3)
      }
  })

  it('leaves most of the room for smoke to what burns, with two hard hovers at the usual effects quality', () => {
    for (const surface of ['ground', 'water'] as const) {
      const held = second(surface, 19, 0.85).reduce((sum, p) => sum + p.life, 0) // a second's puffs, each for as long as it lasts
      expect(held, surface).toBeGreaterThan(50)
      expect(2 * held, surface).toBeLessThan(0.15 * 0.78 * 6000)
    }
  })

  it('runs its ripples out over the sea at the speed gravity gives them, and starts none again with a jump', () => {
    const turned = (from: number, to: number) => (((to - from) % 1) + 1) % 1
    const [short, long, wide, narrow] = running(0.01).map((v, i) => turned(running(0)[i], v) / 0.01)
    expect(short * 0.9).toBeCloseTo(1.185, 2) // √(g λ / 2π)
    expect(long * 1.6).toBeCloseTo(1.58, 2)
    expect([wide * 30, narrow * 17].map((v) => +v.toFixed(3))).toEqual([5, 5])
    for (const v of running(98765.4)) expect(v >= 0 && v < 1).toBe(true)
  })

  it("draws the sea with as many washes as it is told of, each uniform the engine's own", () => {
    expect(SEA).toContain(`u_washes[${MOST}]`)
    expect(SEA.match(/uniform [^;]+;/g)).toEqual([`uniform vec4 u_washes[${MOST}],u_wash_run;`, 'uniform int u_wash_count;'])
    expect(SEA.split('{').length).toBe(SEA.split('}').length)
    expect(SEA.split('(').length).toBe(SEA.split(')').length)
  })
})
