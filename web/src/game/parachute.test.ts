// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { readFileSync } from 'node:fs'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))
vi.mock('./preload', () => ({ asset: async () => new Uint8Array() }))
vi.mock('../assets/flight.wasm?url', () => ({ default: 'flight.wasm' }))
vi.mock('../assets/wasm_exec.js?url', () => ({ default: 'wasm_exec.js' }))

import type { Parachute } from './airframes'
import data from './airframes.json'
import { demise, report, told } from './fate'
import { SIZE, STATE } from './flight'
import { control, ditch, gentle, hung } from './parachute'

const source = readFileSync(new URL('./engine.ts', import.meta.url), 'utf8')
const canopy: Parachute = { full: 8, sink: 10, short: [0, 0, 0], long: [0, 0, 0], cut: 8, drop: 1 }

function pulled(seconds: number, torn = 0): Float64Array {
  const state = new Float64Array(SIZE)
  state[STATE.engine + 4] = seconds
  state[STATE.engine + 5] = torn
  return state
}

describe('the parachute', () => {
  it('is read from the third engine’s slot', () => {
    expect(hung(pulled(3.5, 0.25))).toEqual({ seconds: 3.5, torn: 0.25 })
    expect(hung(pulled(0))).toEqual({ seconds: 0, torn: 0 })
  })

  it('lets an aircraft down whole once it is full, and no harder than it stands', () => {
    expect(gentle(canopy, pulled(60), 8.6)).toBe(true)
    expect(gentle(canopy, pulled(8), 10)).toBe(true)
    expect(gentle(canopy, pulled(7.9), 8.6)).toBe(false)
    expect(gentle(canopy, pulled(60), 10.1)).toBe(false)
    expect(gentle(undefined, pulled(60), 1)).toBe(false)
  })

  it('lets it on into the sea at its own rate, under and up again to where it floats', () => {
    for (const over of [3, 1.2, 0.5, 0.2, -0.3]) { // over a trough, or into a crest
      expect(ditch(over, 0)).toBeCloseTo(over, 12)
      for (let s = 0; s < 6; s += 0.01) expect(Math.abs(ditch(over, s + 0.01) - ditch(over, s))).toBeLessThan(0.01 * 8.41) // never faster than it fell, and never a jump
      expect(Math.abs(ditch(over, 3))).toBeLessThan(0.001) // at rest before the menu comes up
    }
    expect(ditch(3, 0.25)).toBeCloseTo(3 - 0.25 * 8.4, 9) // through the air at the rate it came down
    const under = Math.min(...Array.from({ length: 300 }, (_, i) => ditch(3, i / 100)))
    expect(under).toBeGreaterThan(-0.6)
    expect(under).toBeLessThan(-0.3)
  })

  it('ends the flight as a landing under the parachute, not a crash, and only once', () => {
    // every line the frame runs on a contact, between the ship's blow and the touchdown's verdict
    const lines = source.split('\n').filter((line) => line.startsWith('\tif(out[STATE.contact]>=0){'))
    expect(lines.length).toBeGreaterThan(0)
    const ended = (seconds: number, sink: number, left = false) => {
      const out = pulled(seconds), said: unknown[][] = []
      out[STATE.contact] = 1
      out[STATE.velocity + 1] = -sink
      const place = { copy: () => {} }
      new Function('out', 'STATE', 'gentle', 'airframe', 'crash_ownship', 'abandoned', 'ownship', `const flight_clear=()=>{}, datum=()=>null, own_aircraft=()=>"sr22"; ${lines.join('\n')}`)(out, STATE, gentle, () => ({ parachute: canopy }), (...why: unknown[]) => said.push(why), () => left, { group: { position: place } })
      return said
    }
    expect(ended(60, 8.6)).toEqual([['parachute', '', true]])
    expect(ended(60, 14)).toEqual([['probe']])
    expect(ended(0, 8.6)).toEqual([['probe']])
    expect(ended(60, 8.6, true)).toEqual([]) // a match's, which the server judges
  })

  it('is what the eject control pulls on the aircraft that have one, and no other', () => {
    const kinds = Object.keys(data.aircraft)
    expect(kinds.filter((kind) => control(kind) === 'parachute').sort()).toEqual(['sr22', 'sr22t'])
    expect(control('fa18c')).toBe('seat')
  })
})

describe('the pull', () => {
  // The branch as the key handler runs it.
  const branch = /\n\t\tif\(ch===key_of\("eject"\) && control\(own_aircraft\(\)\)!=="seat"\)\{[\s\S]*?\n\t\t\}/.exec(source)?.[0] ?? ''
  const pull = (state: { kind?: string; armed?: boolean; flag?: boolean; waiting?: boolean; dialing?: boolean; lost?: boolean }) => {
    expect(branch).not.toBe('')
    return new Function('state', `let seat_armed=state.armed??true, net_waiting=!!state.waiting, eject_flag=!!state.flag, ejected=false, canopy_gone=false; const notices=[];
      const ch="E", MULTIPLAYER=!!state.dialing, net=null, own_aircraft=()=>state.kind??"parachute", control=k=>k; const key_of=()=>"E", lost=()=>!!state.lost, notice=n=>notices.push(n), translate=s=>s;
      ${branch}
      return { eject_flag, ejected, canopy_gone, notices };`)(state)
  }

  it('keeps the pilot aboard and the cabin closed', () => {
    expect(pull({})).toEqual({ eject_flag: true, ejected: false, canopy_gone: false, notices: ['PARACHUTE OUT'] })
  })

  it('is blocked by the pin', () => {
    expect(pull({ armed: false })).toEqual({ eject_flag: false, ejected: false, canopy_gone: false, notices: ['PARACHUTE PINNED'] })
  })

  it('is made once, and never before a match is flying or after the life has ended', () => {
    for (const state of [{ flag: true }, { waiting: true }, { dialing: true }, { lost: true }]) expect(pull(state).notices).toEqual([])
  })

  it('does nothing on an aircraft with neither a seat nor a parachute', () => {
    expect(pull({ kind: '' })).toEqual({ eject_flag: false, ejected: false, canopy_gone: false, notices: [] })
  })

  it('reaches the flight core, and is let go with the life', () => {
    expect(source).toMatch(/dump:fuel_dump, eject:eject_flag,[^\n]* port:secured\[0\]/)
    expect(source).toMatch(/battle_rig\(\); ejected=false; eject_flag=false;/)
  })
})

describe('the end under it', () => {
  it('is no crash, whoever is credited', () => {
    expect(demise('parachute', '', false)).toEqual({ text: 'DOWN BY PARACHUTE' })
    expect(demise('parachute', 'BANDIT', false)).toEqual({ text: 'DOWN BY PARACHUTE' })
    expect(report('parachute', '', 'Alpha')).toEqual({ text: '{victim} came down by parachute', values: { victim: 'Alpha' } })
  })

  it('credits whoever shot the aircraft up, as an ejection does', () => {
    expect(report(told('parachute', 'Bravo'), 'Bravo', 'Alpha')).toEqual({ text: '{killer} destroyed {victim}', values: { killer: 'Bravo', victim: 'Alpha' } })
  })
})
