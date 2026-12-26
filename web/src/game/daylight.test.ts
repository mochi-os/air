// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { beforeAll, describe, expect, it } from 'vitest'
import { type Tables, type Vector, GROUND, haze, radiance, sunlight, tables, transmittance } from './atmosphere'
import { at, HEIGHTS, height, ladder, ROWS } from './daylight'

const AEROSOL = haze((28.2 * Math.PI) / 180, (-177.35 * Math.PI) / 180, new Date('2026-03-04T00:00:00Z'))
const SEA = [0.035, 0.05, 0.075]
const luminance = (v: number[]) => v[0] * 0.2126 + v[1] * 0.7152 + v[2] * 0.0722
const sine = (degrees: number) => Math.sin((degrees * Math.PI) / 180)
const toward = (degrees: number): Vector => [Math.sqrt(1 - sine(degrees) ** 2), sine(degrees), 0]

let air: Tables
const made = (degrees: number) => {
  const steps = ladder(air, sine(degrees), AEROSOL)
  for (;;) {
    const step = steps.next()
    if (step.done) return step.value
  }
}
beforeAll(() => {
  air = tables(AEROSOL)
})

describe('the light by height', () => {
  it("holds the sun's own beam at each height", () => {
    const table = made(30)
    expect(table.length).toBe(HEIGHTS * ROWS * 4)
    for (const i of [0, 7, HEIGHTS - 1]) {
      const beam = sunlight(air, height(i), toward(30))
      at(table, 0, height(i)).forEach((v, c) => expect(v).toBeCloseTo(beam[c], 5))
    }
  })

  it('grows whiter and stronger in the beam, and dimmer from the sky, with height', () => {
    const table = made(30)
    const [low, high] = [at(table, 0, 0), at(table, 0, 12000)]
    expect(luminance(high)).toBeGreaterThan(luminance(low))
    expect(high[2] / high[0]).toBeGreaterThan(low[2] / low[0])
    expect(luminance(at(table, 1, 12000))).toBeLessThan(luminance(at(table, 1, 0)))
  })

  // The table's five faces against the sky and sea summed finely over the whole sphere, for faces turned every way.
  it.each([
    [60, 30],
    [30, 1200],
    [10, 5000],
  ])('is right for faces turned every way, sun at %i°, %i m up', (degrees, metres) => {
    const table = made(degrees)
    const sun = toward(degrees)
    const sea = SEA.map((v, c) => (v * (at(table, 0, 0)[c] * sun[1] + at(table, 1, 0)[c])) / Math.PI)
    const light: [Vector, number][] = []
    for (let i = 0; i < 40; i++)
      for (let j = 0; j < 48; j++) {
        const y = (2 * (i + 0.5)) / 40 - 1
        const level = Math.sqrt(1 - y * y)
        const turn = (2 * Math.PI * (j + 0.5)) / 48
        const way: Vector = [level * Math.cos(turn), y, level * Math.sin(turn)]
        const seen = radiance(air, way, metres, sun, AEROSOL).slice()
        if (y < 0) {
          const whole = transmittance(air.optical, GROUND + 0.001, -y)
          const above = transmittance(air.optical, GROUND + metres / 1000, -y)
          for (let c = 0; c < 3; c++) seen[c] += (sea[c] * whole[c]) / Math.max(above[c], 1e-6)
        }
        light.push([way, luminance(seen)])
      }
    const off = Array.from({ length: 26 }, (_, k) => {
      const y = 1 - (2 * (k + 0.5)) / 26
      const level = Math.sqrt(1 - y * y)
      const n = [level * Math.cos(k * 2.39996), y, level * Math.sin(k * 2.39996)]
      const truth = light.reduce((sum, [d, l]) => sum + l * Math.max(d[0] * n[0] + d[1] * n[1] + d[2] * n[2], 0), 0)
      const share = (row: number) => luminance(at(table, row, metres))
      const told = n[1] ** 2 * share(n[1] > 0 ? 1 : 2) + n[0] ** 2 * share(n[0] > 0 ? 3 : 4) + n[2] ** 2 * share(5)
      return told / ((truth * 4 * Math.PI) / light.length) - 1
    })
    const sizes = off.map(Math.abs).sort((a, b) => a - b)
    expect(Math.abs(off.reduce((a, b) => a + b) / off.length)).toBeLessThan(0.1)
    expect(sizes[Math.floor(sizes.length * 0.85)]).toBeLessThan(0.3)
  })
})
