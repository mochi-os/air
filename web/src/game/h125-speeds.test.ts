// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { H125, LIMITS } from './h125-profile'
import { reading, SPEEDS } from './speeds'

const h125 = SPEEDS.h125
const worked = (id: string, mass: number, altitude: number) => h125.worked!.find((w) => w.id === id)!.figure(mass, altitude)
const speed = (id: string, mass: number, altitude: number) => (reading(h125, h125.rows.find((r) => r.id === id)!.cells, mass, altitude) as { figure: number }).figure

describe("the H125's speeds reference", () => {
  it('orders its speeds as a helicopter flies them, at any weight and height', () => {
    for (const mass of h125.weights)
      for (const altitude of [0, 1500, 3048, 4500, 6096]) {
        const [slow, far] = [speed('descent-off', mass, altitude), speed('glide-one', mass, altitude)]
        expect(slow).toBeLessThan(far)
        if (altitude <= 3048) expect(far).toBeLessThan(worked('vne-off', mass, altitude))
        expect(worked('vne-off', mass, altitude)).toBeLessThan(worked('vne', mass, altitude))
      }
  })

  it("gives the airspeed tape's own limits, in standard air", () => {
    for (let altitude = 0; altitude < 7000; altitude += 250) {
      const outside = 15 - 0.0065 * altitude
      expect(worked('vne', 1600, altitude)).toBe(Math.round(H125.tape.never(altitude, outside)))
      expect(worked('vne-off', 1600, altitude)).toBe(Math.round(H125.tape.marks(altitude, outside)[0].to))
    }
    expect([LIMITS.on(0), LIMITS.off(0), LIMITS.on(-50)]).toEqual([155, 125, 155])
  })

  it('hovers lower the heavier it is, as the survey found it', () => {
    expect([1470, 1657, 1844].map((mass) => worked('hover', mass, 30))).toEqual([25600, 22700, 19900])
  })
})
