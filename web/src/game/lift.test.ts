// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it, vi } from 'vitest'
import { SIZE, STATE } from './flight'
import { follow, read, ready, rest, single, spin, stop, stowed, value } from './lift'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))
vi.mock('./preload', () => ({ asset: async () => new Uint8Array() }))
vi.mock('../assets/flight.wasm?url', () => ({ default: 'flight.wasm' }))
vi.mock('../assets/wasm_exec.js?url', () => ({ default: 'wasm_exec.js' }))

const STAGES = { doors: 3, clutch: 9, nozzle: 2.5 }

describe('powered lift', () => {
  it('is read from the engine slots a one-engined jet leaves idle', () => {
    const words = Array.from({ length: SIZE }, (_, i) => i / 1000)
    const lifted = read(words, STATE)
    // the core's slots 1 and 3 (world flight/lift.go Keep): vane, nozzle, converted; roll, swing, the nozzle's share
    expect(lifted).toMatchObject({ converted: 0.118, vane: 0.016, nozzle: 0.017, swing: 0.021, fan: 0 })
    single(words, STATE)
    expect([words[16], words[17], words[46], words[118]]).toEqual([words[14], words[15], words[45], words[117]])
    rest(words, STATE)
    expect([16, 17, 18, 19, 20, 21, 118, 119, 120].every((i) => words[i] === 0)).toBe(true)
    expect(words[STATE.engine]).toBe(0.014)
  })

  it('follows a jet known by its record through a conversion and back', () => {
    const lifted = stowed(), seen: number[][] = []
    for (let t = 0; t < 40; t += 0.1) {
      follow(lifted, t < 20, 30, 0.1, STAGES)
      spin(lifted, 0.1, STAGES)
      seen.push(['doors', 'vane', 'nozzle', 'fan'].map((part) => value(part, lifted, STAGES)!))
    }
    const [doors, , nozzle] = seen[28]
    expect(doors).toBeGreaterThan(0.95) // the doors first
    expect(nozzle).toBe(0)
    expect(seen[115][2]).toBe(0) // the nozzle stays while the clutch closes
    expect(seen[190][0]).toBe(1)
    expect(seen[190][2]).toBeCloseTo(85, 5) // slow: nearly straight down
    expect(Math.min(...seen.map((s) => s[1]))).toBeGreaterThanOrEqual(41.7499)
    expect(Math.max(...seen.map((s) => Math.abs(s[3])))).toBeLessThanOrEqual(Math.PI + 1e-9)
    expect(seen[390].slice(0, 3).map((v) => +v.toFixed(6))).toEqual([0, 41.75, 0])
  })

  it('stands converted, its lever down, for a takeoff run from a ship', () => {
    const words = Array.from({ length: SIZE }, () => 9)
    rest(words, STATE)
    ready(words, STATE)
    expect(value('doors', read(words, STATE), STAGES)).toBe(1)
    expect(value('vane', read(words, STATE), STAGES)).toBeCloseTo(41.75, 6)
    expect([...words.slice(STATE.engine + 3, STATE.engine + 8), ...words.slice(STATE.rundown + 1, STATE.rundown + 4)]).toEqual([0, 0, 0, 0, 0, 1, 0, 0])
    const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const push = source.slice(source.indexOf('\nfunction flight_push(){'), source.indexOf('\n// mains_fore_aft'))
    expect(push.indexOf('lift_ready(b,STATE);')).toBeGreaterThan(push.indexOf('engine_rest(b,STATE);'))
    const lever = /\n\t\{ (const hk=[^\n]*ownship\.hook=hk;) \}/.exec(source)?.[1]
    const down = (st: string, lift: object | undefined) => {
      const ownship = { hook: 9 }
      new Function('st', 'ownship', 'airframe', lever!)(st, ownship, () => ({ lift }))
      return ownship.hook
    }
    expect([down('carrier', STAGES), down('deck', STAGES), down('runway', STAGES), down('carrier', undefined), down('groove', undefined)]).toEqual([1, 0, 0, 0, 1])
  })

  // A jet is handed to the core with its engines set two by two (engine.ts
  // flight_push), which on a one-engined jet would start the lift converting.
  it('starts a one-engined jet with its engine at power and its lift at rest', () => {
    const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const body = /\n\t\{ (const spool=cold_start[^\n]*\n[^\n]*engine_rest\(b,STATE\);) \}/.exec(source)?.[1]
    expect(body).toBeDefined()
    const started = (engines: number, cold: boolean) => {
      const words = Array.from({ length: SIZE }, () => 9)
      new Function('STATE', 'IDLE', 'cold_start', 'ownship', 'airframe', 'engine_rest', 'b', body!)(STATE, 0.2, cold, { throttle: 0.5 }, () => ({ engines }), rest, words)
      return [...words.slice(STATE.engine, STATE.engine + 8), ...words.slice(STATE.rundown, STATE.rundown + 4)].map((v) => +v.toFixed(9))
    }
    expect(started(1, false)).toEqual([0.6, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    expect(started(1, true)).toEqual([0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0])
    expect(started(2, false).slice(0, 4)).toEqual([0.6, 0, 0.6, 0]) // both of a twin's
  })

  // The speed brake's key, on a jet its lift carries, brings it to a stop until the throttle is moved.
  it('stops the jet on the speed brake until the throttle moves or the lift is let go', () => {
    const at = (converted: number) => ({ ...stowed(), converted })
    const it = { from: null }
    expect(stop(it, null, undefined, true, true, 0.8)).toBe('') // any other jet's speed brake is its own
    expect(stop(it, at(0.8), STAGES, true, true, 0.8)).toBe('') // and this one's, until the lift carries it
    expect(stop(it, at(0.9), STAGES, true, false, 0.8)).toBe('')
    expect(stop(it, at(0.9), STAGES, true, true, 0.8)).toBe('begin')
    expect(stop(it, at(1), STAGES, true, true, 0.804)).toBe('')
    expect(stop(it, at(1), STAGES, true, true, 0.81)).toBe('end') // one press of a throttle key
    expect(stop(it, at(1), STAGES, true, true, 0.81)).toBe('begin')
    expect(stop(it, at(1), STAGES, true, false, 0.81)).toBe('') // the key again
    expect(it.from).toBeNull()
    expect(stop(it, at(1), STAGES, true, true, 0.5)).toBe('begin')
    expect(stop(it, at(1), STAGES, false, true, 0.5)).toBe('end') // converting back
    expect(stop(it, at(1), STAGES, false, true, 0.5)).toBe('')
  })

  it('sets the throttle to its middle as it begins, unless a physical lever has it, and puts the switch in as it ends', () => {
    const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const brake = /\nfunction lift_brake\(\)\{[\s\S]*?\} \}\n/.exec(source)?.[0] ?? ''
    expect(source).toMatch(/\n\tlift_brake\(\);\n\}\n/) // last of what reads the hands, after the throttle's keys
    const jet = (levers: Record<string, unknown>) =>
      new Function('lift_stop', 'pad_levers', `let atc_on=true; const lift_stopping={ from:null }, airframe=()=>({ lift:${JSON.stringify(STAGES)} });
        const ownship={ throttle:1, burner:0.4, lifted:{ converted:1 }, hookTarget:1, speedbrakeTarget:1 }; ${brake}
        return { step(changes){ Object.assign(ownship,changes); lift_brake(); return { ...ownship, atc:atc_on }; } };`)(stop, levers) as {
        step: (changes?: object) => { throttle: number; burner: number; speedbrakeTarget: number; atc: boolean }
      }
    const keys = jet({})
    expect(keys.step()).toMatchObject({ throttle: 0.5, burner: 0, speedbrakeTarget: 1, atc: false })
    expect(keys.step()).toMatchObject({ throttle: 0.5, speedbrakeTarget: 1 })
    expect(keys.step({ throttle: 0.51 })).toMatchObject({ throttle: 0.51, speedbrakeTarget: 0 })
    const levers = { throttle: { armed: true }, speedbrake: { armed: true, rest: 0 as number | undefined } }
    const stick = jet(levers)
    expect(stick.step()).toMatchObject({ throttle: 1, burner: 0.4, speedbrakeTarget: 1 })
    expect(stick.step({ burner: 0.3 })).toMatchObject({ speedbrakeTarget: 0 })
    expect(levers.speedbrake).toEqual({ armed: false, rest: undefined }) // a brake lever left aft has to be pushed forward first
  })
})
