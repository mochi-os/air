// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The light on what flies, sails or stands, from the same air the sky is drawn
// from (atmosphere.ts), by height: the sun's beam as the air above has left it,
// and what falls on a flat face from all round, the sky and the sea under it
// both, for a face turned each of five ways. A face turned any other way takes
// its share of the three it leans to, by the squares of its normal (CUBE).
// All of it is per unit of the sun's light outside the air.
import { type Tables, type Vector, GROUND, radiance, sunlight, transmittance } from './atmosphere'

// The heights the table holds, metres, closer together near the sea, where the
// haze lies; a reader finds a height at the root of its share of CEILING.
export const HEIGHTS = 24
export const CEILING = 20000
export const height = (i: number) => CEILING * (i / (HEIGHTS - 1)) ** 2

// The rows: the beam on a face square to it, then the light from all round on a
// face turned up, down, level toward the sun, level away from it, and level
// across it.
export const ROWS = 6

// What the sea sends back of the light on it, by colour: the water's own, and
// the sky it mirrors.
export const SEA: Vector = [0.035, 0.05, 0.075]

// The directions the light is gathered from: RINGS of a like share of the
// sphere from top to bottom, closer about the horizon, each of ROUND, drawn in
// toward the sun's side by TOWARD, where the haze's glow is narrow.
const RINGS = 14
const ROUND = 10
const TOWARD = 1.6
const DIRECTIONS = Array.from({ length: RINGS * ROUND }, (_, k) => {
  const s = (2 * (Math.floor(k / ROUND) + 0.5)) / RINGS - 1
  const v = (2 * ((k % ROUND) + 0.5)) / ROUND - 1
  const rise = Math.sign(s) * Math.abs(s) ** 1.5
  return {
    rise,
    level: Math.sqrt(1 - rise * rise),
    turn: Math.PI * Math.sign(v) * Math.abs(v) ** TOWARD,
    share:
      ((1.5 * Math.abs(s) ** 0.5 * 2) / RINGS) *
      ((2 * Math.PI * TOWARD * Math.abs(v) ** (TOWARD - 1)) / ROUND),
  }
})

// ladder makes the table, a height a step, for a sun at an elevation whose sine
// is given: ROWS rows of HEIGHTS, four floats each.
export function* ladder(t: Tables, sine: number, aerosol: number): Generator<void, Float32Array> {
  const out = new Float32Array(HEIGHTS * ROWS * 4).fill(1)
  const sun: Vector = [Math.sqrt(1 - sine * sine), sine, 0]
  const put = (row: number, i: number, v: Vector) => out.set(v, (row * HEIGHTS + i) * 4)
  let sea: Vector = [0, 0, 0]
  for (let i = 0; i < HEIGHTS; i++) {
    const at = height(i)
    const faces: Vector[] = Array.from({ length: 5 }, () => [0, 0, 0])
    const beam = sunlight(t, at, sun)
    for (const { rise, level, turn, share } of DIRECTIONS) {
      const x = level * Math.cos(turn)
      const z = level * Math.sin(turn)
      const light = radiance(t, [x, rise, z], at, sun, aerosol)
      if (rise < 0 && i) {
        const whole = transmittance(t.optical, GROUND + 0.001, -rise)
        const above = transmittance(t.optical, GROUND + at / 1000, -rise)
        for (let c = 0; c < 3; c++) light[c] += (sea[c] * whole[c]) / Math.max(above[c], 1e-6)
      } else if (rise < 0) for (let c = 0; c < 3; c++) light[c] += sea[c]
      const turned = [rise, -rise, x, -x, Math.abs(z) / 2]
      for (let f = 0; f < 5; f++) {
        if (turned[f] <= 0) continue
        for (let c = 0; c < 3; c++) faces[f][c] += light[c] * turned[f] * share
      }
    }
    if (!i) {
      // the sea's own light needs the sky's on it first, which nothing below the horizon adds to
      sea = SEA.map((v, c) => (v * (beam[c] * Math.max(sine, 0) + faces[0][c])) / Math.PI) as Vector
      for (const { rise, level, turn, share } of DIRECTIONS) {
        if (rise >= 0) continue
        const turned = [rise, -rise, level * Math.cos(turn), -level * Math.cos(turn), Math.abs(level * Math.sin(turn)) / 2]
        for (let f = 1; f < 5; f++) if (turned[f] > 0) for (let c = 0; c < 3; c++) faces[f][c] += sea[c] * turned[f] * share
      }
    }
    put(0, i, beam)
    faces.forEach((v, f) => put(f + 1, i, v))
    yield
  }
  return out
}

// at reads one row of the table at a height, as the shader does.
export function at(table: Float32Array, row: number, metres: number): Vector {
  const p = Math.sqrt(Math.min(Math.max(metres, 0) / CEILING, 1)) * (HEIGHTS - 1)
  const i = Math.min(Math.floor(p), HEIGHTS - 2)
  const f = p - i
  return [0, 1, 2].map((c) => {
    const k = (row * HEIGHTS + i) * 4 + c
    return table[k] * (1 - f) + table[k + 4] * f
  }) as Vector
}
