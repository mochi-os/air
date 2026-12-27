// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { beforeAll, describe, expect, it, vi } from 'vitest'
import { airframe } from './airframes'
import { infrared_core, flight_load, flight_ready } from './flight'
import { Search, type Own, type Target, type Track, type Weather } from './infrared'

// The pilot's infrared sensor through the built core, as the game runs it: the
// words the two sides exchange are only right if a target is found where it is.
// Skipped without a core that has the sensor (assets/flight.wasm, untracked).
const assets = fileURLToPath(new URL('../assets/', import.meta.url))
const built = existsSync(assets + 'flight.wasm') && existsSync(assets + 'wasm_exec.js') && !!airframe('typhoon').infrared?.length
vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))
vi.mock('./preload', () => ({ asset: () => Promise.resolve(readFileSync(assets + 'flight.wasm')) }))

const clear: Weather = { sun: null, layer: null }
const turned = (heading: number) => ({ w: Math.cos(heading / 2), x: 0, y: Math.sin(heading / 2), z: 0 }) // about the world's up; 0 flies along x
const at = (heading: number, more: Partial<Own> = {}): Own => ({ aircraft: 'typhoon', position: { x: 0, y: 9000, z: 0 }, velocity: { x: 250 * Math.cos(heading), y: 0, z: -250 * Math.sin(heading) }, attitude: turned(heading), height: 9000, ...more })
const target = (more: Partial<Target> = {}): Target => ({ id: 1, aircraft: 'fa18c', position: { x: 25000, y: 9000, z: 0 }, velocity: { x: 0, y: 0, z: 250 }, height: 9000, reheat: 0, given: false, ...more })

// fly steps a search ten times a second over a flight of the jet's own.
function fly(search: Search, seconds: number, own: (time: number) => Own, other: (time: number) => Target, weather = clear): Track[] {
  let held: Track[] = []
  for (let t = 0; t <= seconds; t += 0.1) held = search.step(t, true, own(t), [other(t)], weather)
  return held
}
const straight = (heading: number) => (t: number) => { const own = at(heading); own.position.x += own.velocity.x * t; own.position.z += own.velocity.z * t; return own }

describe.skipIf(!built)('the infrared sensor in the built core', () => {
  beforeAll(async () => {
    createRequire(import.meta.url)(assets + 'wasm_exec.js')
    await flight_load()
    expect(flight_ready()).toBe(true)
  }, 60000)

  it('gives the unit line to the target in the jet’s own axes', () => {
    const { way, sweep, chance } = infrared_core.sight(at(Math.PI / 2), target({ position: { x: 0, y: 9000, z: -20000 } }), 0, -1)! // heading along -z, at a target there
    expect(way.x).toBeCloseTo(1, 6)
    expect(way.z).toBeCloseTo(0, 6)
    expect(sweep).toBe(airframe('typhoon').infrared![0].sweep)
    expect(chance).toBeGreaterThan(0.9)
    const right = infrared_core.sight(at(0), target({ position: { x: 20000, y: 9000, z: 10000 } }), 0, -1)!
    expect(right.way.z).toBeCloseTo(0.4472, 3) // z to starboard
  })

  it('finds a fighter ahead and none behind, nor from a jet with no sensor', () => {
    expect(fly(new Search(infrared_core), 20, straight(0), () => target())).toHaveLength(1)
    expect(fly(new Search(infrared_core), 20, straight(Math.PI), () => target())).toHaveLength(0)
    expect(fly(new Search(infrared_core), 20, (t) => ({ ...straight(0)(t), aircraft: 'fa18c' }), () => target())).toHaveLength(0)
  })

  it('finds a range by turning, and none by flying straight at it', () => {
    const away = (t: number) => target({ position: { x: 25000 + 250 * t, y: 9000, z: 0 }, velocity: { x: 250, y: 0, z: 0 } }) // as fast as the jet, so it keeps its place ahead
    const none = fly(new Search(infrared_core), 40, straight(0), away)
    expect(none[0].range).toBeNull()
    // half a minute across the line to it after ten seconds toward it: 5 km off its first path at 28 km
    const weave = (t: number): Own => (t < 10 ? straight(0)(t) : { ...at(-Math.PI / 4), position: { x: 2500 + 177 * (t - 10), y: 9000, z: 177 * (t - 10) } })
    const [held] = fly(new Search(infrared_core), 40, weave, away)
    const true_ = Math.hypot(35000 - weave(40).position.x, weave(40).position.z)
    expect(held.doubt).toBeGreaterThan(0)
    expect(held.doubt).toBeLessThan(0.1)
    expect(Math.abs(held.range! / true_ - 1)).toBeLessThanOrEqual(held.doubt * 1.05)
  })

  it('takes a range given it, at once', () => {
    const [held] = fly(new Search(infrared_core), 12, straight(0), () => target({ given: true }))
    expect(held.range! / (25000 - 250 * 12)).toBeCloseTo(1, 1)
  })
})
