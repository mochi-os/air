// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The display unit's autopilot flown on the game's own flight core, whose
// propeller swings, rolls and pitches the aircraft as the power changes: the
// tests' own small aeroplane (perspective/craft.ts) has none of that.
import { existsSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))
vi.mock('./preload', () => ({ asset: async () => new Uint8Array() }))
vi.mock('../assets/flight.wasm?url', () => ({ default: 'flight.wasm' }))
vi.mock('../assets/wasm_exec.js?url', () => ({ default: 'wasm_exec.js' }))

import { SR22, SR22T } from './cirrus'
import { SIZE, STATE } from './flight'
import { D, FOOT, KNOT } from './perspective/paint'
import { flight } from './perspective/testing'
import { begin, press, release, step } from './perspective/unit'

const at = (name: string) => fileURLToPath(new URL(`../assets/${name}`, import.meta.url))
const TRIM = 31, ELEVATOR = 25 * D, STICK = 115 * KNOT
interface Core { init: (given: string) => string; level: (...at: number[]) => void; frame: (input: Uint8Array, output: Uint8Array) => string }
interface Go { importObject: WebAssembly.Imports; run: (instance: WebAssembly.Instance) => Promise<void> }

async function core(): Promise<Core> {
  const held = globalThis as unknown as { Go: new () => Go; air_flight?: Core }
  if (!held.air_flight) {
    createRequire(import.meta.url)(at('wasm_exec.js'))
    const go = new held.Go(), { instance } = await WebAssembly.instantiate(readFileSync(at('flight.wasm')), go.importObject)
    void go.run(instance)
    while (!held.air_flight) await new Promise((next) => setTimeout(next, 5))
  }
  return held.air_flight
}

const turned = (q: Float64Array, v: [number, number, number]): [number, number, number] => {
  const [w, x, y, z] = q, t = [2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])]
  return [v[0] + w * t[0] + y * t[2] - z * t[1], v[1] + w * t[1] + z * t[0] - x * t[2], v[2] + w * t[2] + x * t[1] - y * t[0]]
}

describe.runIf(existsSync(at('flight.wasm')))('the autopilot on the flight core', () => {
  it.each(['sr22', 'sr22t'] as const)('holds the %s level, straight and in trim as its power changes, and lets go without a jump', async (kind) => {
    const c = await core(), input = new Float64Array(17), out = new Float64Array(SIZE + 16), RATE = 30
    const wires = [new Uint8Array(input.buffer), new Uint8Array(out.buffer)] as const
    expect(c.init(JSON.stringify({ aircraft: kind, environment: { seed: 1 }, world: { sea: 0 } }))).toBe('')
    c.level(0, 1000, 0, 0, -1, 157 * KNOT, 150)
    expect(out.length).toBeGreaterThan(STATE.cas) // the core's figures after the state
    let time = 0, sequence = 0, before = [0, 0, 0], side = 0, quickening = 0, last = 150 * KNOT
    const pass = () => {
      input[6] = ++sequence
      input[7] = 240 / RATE
      expect(c.frame(...wires)).toBe('')
      time += 1 / RATE
    }
    const told = () => {
      const q = out.slice(STATE.attitude, STATE.attitude + 4), fore = turned(q, [1, 0, 0]), right = turned(q, [0, 0, 1]), up = turned(q, [0, 1, 0])
      const v = [...out.slice(STATE.velocity, STATE.velocity + 3)], a = v.map((x, k) => (x - before[k]) * RATE), airspeed = out[STATE.cas]
      side += (-(a[0] * right[0] + (a[1] + 9.81) * right[1] + a[2] * right[2]) / 9.81 - side) * 0.3 // as the game gives it (engine.ts station_fill)
      quickening += ((airspeed - last) * RATE - quickening) * 0.1
      before = v
      last = airspeed
      const heading = Math.atan2(fore[0], -fore[2])
      return flight({
        time: 1734441546 + time, place: { latitude: 28 * D, longitude: -177 * D, altitude: out[1] }, pressure: out[1], setting: 101325, height: out[1],
        pitch: Math.asin(fore[1]), roll: -Math.atan2(right[1], up[1]), heading, track: heading, airspeed, true: out[STATE.mach] * 338, speed: Math.hypot(v[0], v[2]), climb: v[1],
        quickening, slip: side, trim: -out[TRIM] / (ELEVATOR * Math.min(1, (STICK / airspeed) ** 2)), trimming: true,
      })
    }
    input[3] = 0.6
    input[16] = 0.12
    pass()
    before = [...out.slice(STATE.velocity, STATE.velocity + 3)]
    const world = { database: null, relief: null, variation: () => 0 }, u = begin(kind === 'sr22' ? SR22 : SR22T, told(), 'M-OCHI', world)
    let bank = 0, height = 0
    const fly = (seconds: number) => {
      bank = height = 0
      const from = out[1]
      for (let n = 0; n < seconds * RATE; n++) {
        const f = told()
        step(u, f, world, 1 / RATE)
        const h = u.servo.hands
        input[0] = h.pitch
        input[1] = h.roll
        input[2] = h.yaw
        input[9] = h.trim
        pass()
        bank = Math.max(bank, Math.abs(f.roll))
        height = Math.max(height, Math.abs(out[1] - from))
      }
    }
    press(u, 'AP')
    press(u, 'ALT')
    fly(15)
    input[3] = 0.45
    const trim = out[TRIM]
    fly(45)
    expect(bank / D).toBeLessThan(3)
    expect(height / FOOT).toBeLessThan(30)
    expect((trim - out[TRIM]) / D).toBeGreaterThan(0.1) // slower, nose up
    expect(Math.abs(u.servo.hands.pitch)).toBeLessThan(0.03)
    const pitch = told().pitch
    release(u)
    fly(4)
    expect(u.servo.hands.pitch).toBe(0)
    expect(Math.abs(told().pitch - pitch) / D).toBeLessThan(4)
  }, 60000)
})
