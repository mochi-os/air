// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

// The second core (aside.ts, reckoner.ts) answers what the game's own would:
// both are the built wasm, run side by side under node. The worker is stood in
// for by a class that runs the worker's own module here. The wasm is a build
// output (assets/flight.wasm, untracked), so without one the suite is skipped.
const assets = fileURLToPath(new URL('../assets/', import.meta.url))
const built = existsSync(assets + 'flight.wasm') && existsSync(assets + 'wasm_exec.js')

vi.mock('@mochi/web', () => ({ getErrorMessage: (error: unknown) => String(error) }))
vi.mock('./preload', () => ({ asset: async () => readFileSync(assets + 'flight.wasm') }))
vi.mock('../assets/flight.wasm?url', () => ({ default: 'flight.wasm' }))
vi.mock('../assets/wasm_exec.js?url', () => ({ default: 'wasm_exec.js' }))
type Sent = { kind: string; number?: number }
const line = vi.hoisted(() => ({ made: [] as { onmessage: ((event: { data: object }) => void) | null; onerror: ((event: object) => void) | null; sent: Sent[]; ended: boolean }[], deaf: false }))
vi.mock('./reckoner.ts?worker&inline', () => ({
  default: class {
    onmessage: ((event: { data: object }) => void) | null = null
    onerror: ((event: object) => void) | null = null
    sent: Sent[] = []
    ended = false
    constructor() {
      line.made.push(this)
    }
    postMessage(message: Sent) {
      this.sent.push(message)
      if (!line.deaf) (globalThis as unknown as { onmessage(event: object): void }).onmessage({ data: structuredClone(message) })
    }
    terminate() {
      this.ended = true
    }
  },
}))

const shooter = { position: { x: 1000, y: 7000, z: -500 }, velocity: { x: 270, y: 10, z: 20 } }
const target = { position: { x: 41000, y: 8000, z: 6000 }, velocity: { x: -240, y: 0, z: 60 } }
const near = { position: { x: 5000, y: 7400, z: 900 }, velocity: { x: 180, y: 0, z: -120 } }
const swing = { x: 4, y: 0, z: -9 }
const weather = { seed: 3, wind: { x: -30, y: 0, z: 12 }, month: 3 }

describe.skipIf(!built)('the second flight core', () => {
  let flight: typeof import('./flight')
  const scope = globalThis as unknown as Record<string, unknown>
  const later = <T>(ask: (take: (answer: T) => void) => boolean) =>
    new Promise<T>((done, refuse) => {
      if (!ask(done)) refuse(new Error('refused'))
    })
  const posted = () => new Promise((done) => setTimeout(done, 20))
  beforeAll(async () => {
    createRequire(import.meta.url)(assets + 'wasm_exec.js')
    flight = await import('./flight')
    await flight.flight_load()
    delete scope.air_flight // the worker has a scope of its own, and waits there for its own core
    scope.Worker = class {}
    scope.postMessage = (data: object) => line.made[line.made.length - 1].onmessage?.({ data })
    await import('./reckoner')
    flight.flight_reframe(0.6, -1.2)
    expect(flight.flight_init({ aircraft: 'typhoon', environment: weather })).toBe(true)
    await posted()
  }, 120000)
  afterAll(() => {
    delete scope.Worker
    delete scope.onmessage
  })
  beforeEach(() => {
    line.deaf = false
  })

  it('answers both ladders as the game’s own core does, to the last bit, in the wind and where the jet is', async () => {
    flight.flight_level(1000, 7000, -500, 1, 0.2, 270, 2000)
    const state = flight.flight_get().slice()
    state[flight.STATE.time] = 431
    flight.flight_set(state)
    for (const store of ['120c', 'meteor']) {
      const own = flight.round_ladder(shooter, target, store)
      expect(own!.max).toBeGreaterThan(own!.escape)
      expect(await later((take) => flight.round_ladder_aside(shooter, target, store, take))).toEqual(own)
      expect(flight.round_ladder(shooter, target, store, true)).not.toEqual(own) // the wind counts, so the second core has it
    }
    const own = flight.heater_ladder(shooter, near, swing, 0.7, '9m')
    expect(own!.max).toBeGreaterThan(0)
    expect(await later((take) => flight.heater_ladder_aside(shooter, near, swing, 0.7, '9m', take))).toEqual(own)
  }, 60000)

  it('gives the second core the jet’s own state with each question, its flight clock among it', async () => {
    const state = flight.flight_get().slice()
    state[flight.STATE.time] = 512
    flight.flight_set(state)
    await later((take) => flight.round_ladder_aside(shooter, target, '120c', take))
    const second = new Float64Array(flight.SIZE)
    ;(scope.air_flight as { get(bytes: Uint8Array): unknown }).get(new Uint8Array(second.buffer))
    expect(second[flight.STATE.time]).toBe(512)
    expect(second[flight.STATE.position]).toBeCloseTo(flight.flight_get()[flight.STATE.position], 6)
  }, 60000)

  it('follows the game into another frame', async () => {
    flight.flight_reframe(0.9, 0.4)
    const own = flight.round_ladder(shooter, target, '120c')
    expect(await later((take) => flight.round_ladder_aside(shooter, target, '120c', take))).toEqual(own)
  }, 60000)

  it('answers nothing for a store with no ladder, and goes on answering', async () => {
    const said = vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(await later((take) => flight.round_ladder_aside(shooter, target, 'tank', take))).toBeNull()
    expect(said).toHaveBeenCalled()
    said.mockRestore()
    expect(await later((take) => flight.round_ladder_aside(shooter, target, '120c', take))).toEqual(flight.round_ladder(shooter, target, '120c'))
  }, 60000)

  it('answers what the last mission waited for with nothing, on the one worker', async () => {
    line.deaf = true
    const waited = later((take) => flight.round_ladder_aside(shooter, target, '120c', take))
    flight.flight_init({ aircraft: 'typhoon', environment: weather })
    expect(await waited).toBeNull()
    await posted()
    expect(line.made.length).toBe(1)
  })

  it('answers with nothing when the worker dies, and refuses from then on, so the game works its own out', async () => {
    const said = vi.spyOn(console, 'warn').mockImplementation(() => {})
    line.deaf = true
    const waited = later((take) => flight.round_ladder_aside(shooter, target, '120c', take))
    line.made[0].onmessage!({ data: { kind: 'dead', message: 'the core exited' } })
    expect(await waited).toBeNull()
    expect(line.made[0].ended).toBe(true)
    const take = vi.fn()
    expect(flight.round_ladder_aside(shooter, target, '120c', take)).toBe(false)
    expect(flight.heater_ladder_aside(shooter, near, swing, 0, '9m', take)).toBe(false)
    expect(take).not.toHaveBeenCalled()
    said.mockRestore()
  })
})
