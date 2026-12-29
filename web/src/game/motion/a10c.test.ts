// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it, vi } from 'vitest'

import { type Aircraft } from '../cycle'
import { BRAKE, FLAP, motion, SLAT, SURFACES } from './a10c'

// flight.ts asks it for one function, and the package needs a page
vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))

const local = (path: string) => fileURLToPath(new URL(path, import.meta.url))
const core = local('../../../../../../world/games/air/aircraft/a10c/a10c.go')
const model = ['../../assets/a10c.json', '../../assets/a10c-new.json'].map(local).find(existsSync) ?? ''

describe("the A-10C's motion", () => {
  it.skipIf(!existsSync(core))("moves the surfaces through the flight core's throws at its rates", () => {
    const source = readFileSync(core, 'utf8')
    const numbers = (name: string) => source.match(new RegExp(`^\\s*c\\.${name} = ([^/\\n]+)`, 'm'))![1].split(',').map((v) => parseFloat(v))
    const [up, down] = numbers('Throw\\.Down, c\\.Throw\\.Up')
    const [aileron_up, aileron_down] = numbers('Throw\\.Aileron\\.Up, c\\.Throw\\.Aileron\\.Down')
    const [elevator, aileron, rudder] = numbers('Rate\\.Stabilator, c\\.Rate\\.Aileron, c\\.Rate\\.Rudder')
    const [throws] = numbers('Throw\\.Rudder')
    expect(SURFACES).toEqual({
      elevator: { low: -up, high: down, rate: elevator },
      aileron: { low: -aileron_up, high: aileron_down, rate: aileron },
      rudder: { low: -throws, high: throws, rate: rudder },
    })
    expect(FLAP).toEqual({ limit: numbers('Throw\\.Trailing\\.Down')[0], rate: numbers('Rate\\.Trailing')[0] })
    expect([BRAKE, SLAT]).toEqual([numbers('Rate\\.Brake')[0], numbers('Rate\\.Slat')[0]])
  })

  it.skipIf(!existsSync(model))("moves every drive of the model within its joints' travel, the nose leg only past its open door", () => {
    const points = JSON.parse(readFileSync(model, 'utf8')) as Aircraft
    const a10c = motion(points)
    const ends: Record<string, [number, number]> = {}
    for (let i = 0; i < 60 * 60; i++) {
      a10c.step(1 / 60)
      for (const { drive } of Object.values(points.joints)) {
        if (!drive) continue
        const value = a10c.value(drive, '')!
        const [low, high] = ends[drive] ?? [value, value]
        ends[drive] = [Math.min(low, value), Math.max(high, value)]
      }
      if (a10c.value('gear.nose', '')! > 1e-3) expect(a10c.value('gear.doors', '')!).toBeGreaterThan(0.999)
    }
    for (const [name, { drive, keys }] of Object.entries(points.joints)) {
      if (!drive || !keys) continue
      const [low, high] = ends[drive]
      expect(low, name).toBeGreaterThanOrEqual(keys[0][0] - 1e-9)
      expect(high, name).toBeLessThanOrEqual(keys[keys.length - 1][0] + 1e-9)
      if (!/^(oleo|wheel|steering)/.test(drive)) expect(high - low, name).toBeGreaterThan(0.1)
    }
  })
})
