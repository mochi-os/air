// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { describe, expect, it, vi } from 'vitest'
import { airframe } from './airframes'
import { STATE } from './flight'
import { read, single } from './lift'
import { FRAGMENT } from './ocean'
import { lever, rotorcraft, taken, told } from './rotorcraft'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))

// A helicopter's rotors have the words a jet's second engine has (rotorcraft.ts): what the
// engine does with those of an aircraft with one engine leaves them as the flight core gave them.
const source = readFileSync('src/game/engine.ts', 'utf8')
const words = () => Float64Array.from({ length: 136 }, (_, i) => i / 200)

describe("a helicopter's words in the engine", () => {
  const body = /\nfunction one_engine\([^]*?\n\tengine_single\(words,STATE\); \}/.exec(source)?.[0]
  const one = new Function('airframe', 'rotorcraft', 'lift_read', 'engine_single', 'STATE', `${body}; return one_engine;`)(airframe, rotorcraft, read, single, STATE) as (st: { aircraft: string }, state: null, words: Float64Array) => void

  it("keep its rotor's speed and the air through it, which no engine's reading takes the place of", () => {
    const own = words()
    one({ aircraft: 'h125' }, null, own)
    expect([...own]).toEqual([...words()])
  })
  it("another's with one engine are still made that engine's", () => {
    const own = words()
    one({ aircraft: 'sr22' }, null, own)
    expect([own[STATE.engine + 2], own[STATE.engine + 3], own[STATE.rundown + 1]]).toEqual([own[STATE.engine], own[STATE.engine + 1], own[STATE.rundown]])
  })

  it('hand a flight begun in the air the lever its blades stand at, and a jet its own', () => {
    const line = /\n(\t\township\.throttle=rotor_lever\([^\n]*)\n\t\t\{ const entry=mission_start\(\);/.exec(source)?.[1]
    const own = words()
    own[STATE.trailing] = (7.75 * Math.PI) / 180
    const start = (aircraft: string) => new Function('ownship', 'rotor_lever', 'flight_get', 'STATE', `${line}\n return ownship.throttle`)({ aircraft, throttle: 0.85 }, lever, () => own, STATE) as number
    expect(start('h125')).toBeCloseTo(0.5, 6)
    expect(start('fa18c')).toBe(0.85)
  })
  it("trim a flight begun in a match's wind at its speed through the air, which the server gives over the ground", () => {
    const body = /\nfunction laid_speed\(\)[^]*?\n\treturn [^\n]*/.exec(source)?.[0]
    const push = source.slice(source.indexOf('\nfunction flight_push(){'), source.indexOf('\n// mains_fore_aft'))
    expect(push).toMatch(/\n\tif\(!test_active && !ownship\.grounded && laid_speed\(\)>50\)\{/)
    expect(push).toMatch(/flight_level\([^\n]*, laid_speed\(\), FUEL\(\)\);/)
    const laid = (match: boolean, speed: number) => new Function('MULTIPLAYER', 'ownship', 'flight_wind', `${body}\n return laid_speed()`)(match, { pos: { x: 1, y: 600, z: 2 }, vel_dir: { x: 0.6, y: 0, z: 0.8 }, speed }, () => ({ x: 0.6 * 13, y: 0, z: 0.8 * 13 })) as number
    expect(laid(true, 73)).toBeCloseTo(60, 6) // downwind
    expect(laid(false, 60)).toBe(60) // a start of our own
  })
  it("keep the pilot's lever when a match's server puts the aircraft back in its place", () => {
    const snap = /if\(Math\.hypot\(dx,dy,dz\)>20\)(\{[^\n]*? \})   \/\/ way off/.exec(source)?.[1]
    const ownship = { throttle: 0.7 }
    new Function('ownship', 'own', 'apply_own_state', 'flight_push', snap!)(ownship, {}, () => {}, () => (ownship.throttle = 0.5))
    expect(ownship.throttle).toBe(0.7)
  })

  it('come back whole in a replay, the exhaust still hot and the rotor at its own speed', () => {
    const written = /propeller:(rotor_told\(ownship\.aircraft,out,STATE\)\?\?\[[^\]]*\]\|\|0,[^}]*\])\}/.exec(source)?.[1]
    const block = /\t\{ const s=slung\(p\.Parachute\);[^]*?\n\trotor_taken\([^\n]*/.exec(source)?.[0]
    expect(written && block).toBeTruthy()
    const flown = words(), tell = (aircraft: string) => new Function('ownship', 'rotor_told', 'out', 'STATE', `return ${written}`)({ aircraft }, told, flown, STATE) as number[]
    const replay = (channel: number[]) => {
      const o = new Float64Array(136)
      new Function('o', 'p', 'n', 'slung', 'rotor_taken', 'STATE', block!)(o, { Propeller: channel.join('|') }, (_: string, v: number) => v, () => null, taken, STATE)
      return o
    }
    const own = replay(tell('h125'))
    for (let i = 0; i < 8; i++) expect(own[STATE.engine + i], `word ${i}`).toBe(flown[STATE.engine + i])
    for (let i = 0; i < 4; i++) expect(own[STATE.engine_harm + i]).toBe(flown[STATE.engine_harm + i])
    expect([own[STATE.rundown], own[STATE.flap]]).toEqual([flown[STATE.rundown], flown[STATE.flap]])
    const piston = replay(tell('sr22'))
    expect([piston[STATE.engine], piston[STATE.engine + 2], piston[STATE.engine + 6]]).toEqual([flown[STATE.engine], flown[STATE.engine], 0])
  })

  it('raise its dust and spray once a step, after the contrails', () => {
    expect(source.match(/\bwash_effects\(dt\)/g)).toHaveLength(2) // the function, and its one call
    expect(source).toMatch(/\n\tcontrail_effects\(\); wash_effects\(dt\);/)
  })

  it('lay their wash on the sea through uniforms the engine gives it', () => {
    const sea = FRAGMENT({ shadow: '', atmosphere: '', sky: '', clock: '', wake: '' })
    expect(sea.match(/\bwash_at\(/g)).toHaveLength(2) // the function, and its one call
    expect(sea.indexOf('sampler2D u_water,u_foam')).toBeLessThan(sea.indexOf('void wash_at(')) // which reads the foam's pattern
    for (const name of ['u_washes', 'u_wash_run', 'u_wash_count']) expect(source.split(`${name}:{value:`), name).toHaveLength(2)
    for (const taken of ['+wash_ruffled;', 'lean+=wash_lean;', 'max(wake_foam,wash_foam)']) expect(sea).toContain(taken)
  })
})
