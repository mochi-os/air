// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { beforeAll, describe, expect, it } from 'vitest'
import { type Layout, running } from './rotorcraft'

// A helicopter's start with its engine running, given to the flight core itself (the built wasm
// run under node, as autopilot-core.test.ts does): the core holds the state's layout, and only it
// can say that the words make a turning rotor. Without a built core the suite is skipped.
const assets = fileURLToPath(new URL('../assets/', import.meta.url))
const built = existsSync(assets + 'flight.wasm') && existsSync(assets + 'wasm_exec.js')
interface Core { init(world: string): string; set(state: Uint8Array): string; get(state: Uint8Array): string; frame(input: Uint8Array, output: Uint8Array): string }
let core: Core
const ROOM = 256, WORDS = 17 // more words than the core has, however its state grows; and a frame's inputs
const layout: Layout = { engine: 14, rundown: 117, stabilator: 22 }, TAIL = 122 // flight.ts STATE, which this suite cannot load
const state = new Float64Array(ROOM), bytes = new Uint8Array(state.buffer)

// after: the drive a while after a start with the lever down, high over the sea.
function after(seconds: number, compose: (words: Float64Array) => void, yaw = 0) {
  expect(core.init(JSON.stringify({ aircraft: 'h125', environment: { seed: 1 }, world: { sea: 3 } }))).toBe('')
  core.get(bytes)
  state[1] = 1500
  state[3] = state[4] = state[5] = 0
  state[13] = 300
  compose(state)
  expect(core.set(bytes)).toBe('')
  const input = new Float64Array(WORDS), sent = new Uint8Array(input.buffer)
  input[7] = 4
  input[2] = yaw
  let least = Infinity, most = 0
  for (let i = 0; i < seconds * 60; i++) {
    input[6] = i + 1
    core.frame(sent, bytes)
    const rotor = state[layout.engine + 2]
    least = Math.min(least, rotor)
    most = Math.max(most, rotor)
  }
  return { gas: state[layout.engine], least, most, governor: state[layout.rundown] }
}

it('is set for a hover as the core has it standing, last of a ground start', () => {
  const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  expect(engine).toMatch(/\n\tflight_set\(b\); if\(ownship\.speed<1\) flight_poise\(\);[^\n]*\n\tsync_core\(flight_get\(\)\);\n\}/)
})

describe.skipIf(!built)("a helicopter's start, against the flight core", () => {
  beforeAll(async () => {
    const require = createRequire(import.meta.url)
    require(assets + 'wasm_exec.js')
    const g = globalThis as unknown as { Go: new () => { importObject: WebAssembly.Imports; run(instance: WebAssembly.Instance): Promise<void> }; air_flight?: Core }
    const go = new g.Go()
    const { instance } = await WebAssembly.instantiate(readFileSync(assets + 'flight.wasm'), go.importObject)
    void go.run(instance)
    for (let k = 0; k < 500 && !g.air_flight; k++) await new Promise((resolve) => setTimeout(resolve, 10))
    core = g.air_flight as Core
  }, 30000)

  it('keeps its rotor turning and its engine governed', () => {
    const run = after(3, (words) => expect(running('h125', words, layout)).toBe(true))
    expect(run.least).toBeGreaterThan(0.95)
    expect(run.most).toBeLessThan(1.1)
    expect(run.gas).toBeGreaterThan(0.6)
  })

  it('keeps the tail blades where the pedals put them, which the HUD view shows', () => {
    const blades = (yaw: number) => { after(2, (words) => running('h125', words, layout), yaw); return (state[TAIL] * 180) / Math.PI }
    expect(blades(-1)).toBeCloseTo(-6, 1) // h125-systems.ts, pedals
    expect(blades(1)).toBeCloseTo(21, 1)
  })

  it('stands stopped from cold', () => {
    const run = after(3, (words) => running('h125', words, layout, true))
    expect(run.gas).toBe(0)
    expect(run.most).toBeLessThan(0.1)
    expect(run.governor).toBeLessThan(0.9)
  })
})
