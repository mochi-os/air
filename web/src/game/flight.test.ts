// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

// The wrappers round the flight core, against a stand-in core: what each
// answers when the core fails a call, and how often a fitting crosses to it.
// The core guards every export (world wasm guard), so a panic comes back as
// its text with nothing written to the output buffer.
vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))
vi.mock('./preload', () => ({ asset: async () => new Uint8Array() }))
vi.mock('../assets/flight.wasm?url', () => ({ default: 'flight.wasm' }))
vi.mock('../assets/wasm_exec.js?url', () => ({ default: 'wasm_exec.js' }))

import {
  battle_blast, battle_fly, battle_hulk, battle_progress, battle_racks, battle_targets, battle_wounds, JETS, flight_drift, flight_footing, flight_frame, flight_get, flight_init, flight_load,
  flight_ready, flight_stores, flight_wind, heater_ladder, joust_opening, round_ladder, round_predict, round_step, steps, SIZE, type Controls,
} from './flight'

// answer is what the named export returns next; fill is what it writes to its
// output buffer when it does not fail.
const answer: Record<string, unknown> = {}
const fill: Record<string, number[]> = {}
const calls: Record<string, unknown[][]> = {}
const PANIC = 'panic: runtime error: index out of range'
function export_(name: string, good: unknown, output = 1) {
  return (...given: unknown[]) => {
    ;(calls[name] ??= []).push(given.map((value) => (value instanceof Uint8Array ? 'bytes' : value)))
    const result = name in answer ? answer[name] : good
    if (typeof result === 'string' && result !== '') return result // a failed call writes nothing
    const bytes = given[output]
    if (bytes instanceof Uint8Array && fill[name]) new Float64Array(bytes.buffer).set(fill[name])
    return result
  }
}
const core = {
  version: () => 1,
  init: export_('init', ''),
  get: export_('get', '', 0),
  frame: export_('frame', ''),
  stores: export_('stores', ''),
  hulk: export_('hulk', true),
  racks: export_('racks', true),
  volley: export_('volley', 0),
  fly: export_('fly', 0),
  blast: export_('blast', 0),
  progress: export_('progress', null),
  targets: (words: Uint8Array, count: number) => {
    placed = [...new Float64Array(words.buffer)].slice(0, count * 11)
    return export_('targets', count)(words, count)
  },
  wounds: export_('wounds', null, 0),
  round_step: export_('round_step', null),
  round_ladder: export_('round_ladder', null),
  round_predict: export_('round_predict', null),
  heater_ladder: export_('heater_ladder', null),
  joust_opening: export_('joust_opening', null),
  wind: export_('wind', null),
  footing: export_('footing', null),
  drift: export_('drift', null),
}
let placed: number[] = [] // the words the last targets call laid
const aimed = { position: { x: 0, y: 0, z: 0 }, velocity: { x: 0, y: 0, z: 0 } }
const controls = { pitch: 0, roll: 0, yaw: 0, throttle: 0, speedbrake: 0, sequence: 0, reheat: 0, trim: 0, flap: 0, lean: 0, transfer: [0, 0], steering: 0, held: 0 } as unknown as Controls
const sent = (name: string) => calls[name] ?? []

beforeAll(async () => {
  const world = globalThis as unknown as { Go: unknown; air_flight: unknown }
  world.Go = class {
    importObject = {}
    run() {
      return new Promise<void>(() => {}) // the program never exits
    }
  }
  vi.spyOn(WebAssembly, 'instantiate').mockResolvedValue({ instance: {}, module: {} } as never)
  world.air_flight = core
  await flight_load()
  expect(flight_ready(), 'CONTROL: the stand-in core is the one the wrappers call').toBe(true)
})
beforeEach(() => {
  for (const name of Object.keys(answer)) delete answer[name]
  for (const name of Object.keys(fill)) delete fill[name]
  for (const name of Object.keys(calls)) delete calls[name]
})

// The layouts are world/wasm/battle.go's: targets reads eleven words a jet
// (placing), and wounds writes twelve a jet from hulk JETS up (wounded), then
// the count of places struck and four words a place (wounds_words).
describe("the jets that are not the bandit", () => {
  it('are placed each by its hulk, and only as many as the core has', () => {
    const aim = { position: { x: 1, y: 2, z: 3 }, quaternion: { w: 4, x: 5, y: 6, z: 7 }, velocity: { x: 8, y: 9, z: 10 } }
    battle_targets([{ hulk: JETS + 2, aim }, { hulk: JETS + 5, aim: { ...aim, velocity: undefined } }])
    expect(placed).toEqual([8, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 1, 2, 3, 4, 5, 6, 7, 0, 0, 0])
    battle_targets(Array.from({ length: 40 }, (_, n) => ({ hulk: JETS + n, aim })))
    expect(placed).toHaveLength(24 * 11)
    battle_targets([])
    expect(sent('targets').slice(-1)[0]).toEqual(['bytes', 0]) // none: the core stops looking for any
  })

  it("have their wounds read each from its own words, and where each was struck", () => {
    const words = new Array<number>(24 * 12 + 1 + 8 * 4).fill(0)
    words.splice(3 * 12, 12, 0.1, 0.2, 1, 1, 5, 0.3, 0.4, 0.9, 0.5, 6, 7, 1)
    words.splice(24 * 12, 9, 2, 9, 1, 2, 3, 29, 4, 5, 6)
    fill.wounds = words
    const read = battle_wounds()!
    expect(read.wound(JETS + 3)).toEqual({ fire: [0.1, 0.2], burning: true, killed: true, mask: 5, thrust: 0.3, wings: [0.4, 0.9], leak: 0.5, hits: 6, damaged: 7, downed: true })
    expect(read.wound(JETS + 2)).toEqual({ fire: [0, 0], burning: false, killed: false, mask: 0, thrust: 0, wings: [0, 0], leak: 0, hits: 0, damaged: 0, downed: false })
    expect(read.places).toEqual([{ hulk: 9, x: 1, y: 2, z: 3 }, { hulk: 29, x: 4, y: 5, z: 6 }])
  })

  it('have no wounds to read from a core that failed the call', () => {
    const logged = vi.spyOn(console, 'error').mockImplementation(() => {})
    answer.wounds = PANIC
    expect(battle_wounds()).toBeNull()
    logged.mockRestore()
  })
})

describe('a round\'s target', () => {
  it('goes to the core as his aircraft and what he carries outside, which his seeker sees him by', () => {
    fill.round_step = [1, 2]
    const before = sent('round_step').length
    round_step(0, 0.02, null, { ...aimed, aircraft: 'j20', laden: 1.5 })
    round_step(0, 0.02, null, null)
    const [first, second] = sent('round_step').slice(before) as unknown[][]
    expect([first[2], second[2]]).toEqual(['j20', ''])
  })
})

describe('a call the core failed', () => {
  it('is logged once a call, not once a frame', () => {
    const logged = vi.spyOn(console, 'error').mockImplementation(() => {})
    answer.round_predict = PANIC
    for (let frame = 0; frame < 3; frame++) round_predict({ ...aimed, time: 4 }, aimed, 'pl15')
    expect(logged.mock.calls).toEqual([['flight core:', 'round_predict', PANIC]])
    logged.mockRestore()
  })
  it('gives no forecast, where the shared output words still hold the last round step', () => {
    fill.round_step = [1, 2] // alive, and the seeker's phase
    expect(round_step(0, 0.02, null, null)).toMatchObject({ alive: true, phase: 2 })
    fill.round_predict = [12, 31]
    expect(round_predict({ ...aimed, time: 4, launch: { x: 7, y: 8, z: 9 } }, aimed, 'pl15'), 'CONTROL').toEqual({ active: 12, impact: 31 })
    round_step(0, 0.02, null, null)
    answer.round_predict = PANIC
    expect(round_predict({ ...aimed, time: 4 }, aimed, 'pl15')).toBeNull() // not { active: 1, impact: 2 }
  })
  it('gives no launch zone and no joust opening', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    fill.round_ladder = [1, 2, 3, 4, 5]
    expect(round_ladder(aimed, aimed, 'pl15'), 'CONTROL').toEqual({ aero: 1, max: 2, escape: 3, minimum: 4, active: 5 })
    fill.heater_ladder = [6, 7, 8, 9, 10]
    expect(heater_ladder(aimed, aimed, { x: 1, y: 0, z: 0 }, 1, 'pl10'), 'CONTROL').toEqual({ aero: 6, max: 7, escape: 8, minimum: 9, active: 10 })
    fill.joust_opening = [1, 2, 3, 4, 5, 6, 7, 8]
    expect(joust_opening(9, 'fa18c', false), 'CONTROL').toMatchObject({ apart: 5, bearing: 6 })
    answer.round_ladder = answer.heater_ladder = answer.joust_opening = PANIC
    expect(round_ladder(aimed, aimed, 'pl15')).toBeNull()
    expect(heater_ladder(aimed, aimed, { x: 1, y: 0, z: 0 }, 1, 'pl10')).toBeNull()
    expect(joust_opening(9, 'fa18c', false)).toBeNull()
  })
  it('reads still air and a still surface, not the last point asked about', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    fill.wind = [5, 0, -3]
    fill.footing = [4, 0, 9]
    fill.drift = [-16, 0, 6]
    expect(flight_wind(0, 100, 0), 'CONTROL').toEqual({ x: 5, y: 0, z: -3 })
    expect(flight_footing(0, 20, 0), 'CONTROL').toEqual({ x: 4, y: 0, z: 9 })
    expect(flight_drift(600), 'CONTROL').toEqual({ x: -16, z: 6 })
    answer.wind = answer.footing = answer.drift = PANIC
    expect(flight_wind(900, 100, 0)).toEqual({ x: 0, y: 0, z: 0 })
    expect(flight_footing(900, 20, 0)).toEqual({ x: 0, y: 0, z: 0 })
    expect(flight_drift(600)).toEqual({ x: 0, z: 0 })
  })
  it('flies no round and bursts nothing, where the battle words still hold the last burst', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    fill.blast = [1, 5, 1, 0.5, 0.25, 0.125, 3, 10, 20, 30] // a kill, its mask, one fragment, the judged miss and where
    expect(battle_blast(0, { x: 0, y: 0, z: 0 }, null, 0, 1), 'CONTROL').toMatchObject({ kill: true, mask: 5, judged: 3 })
    answer.fly = PANIC
    expect(battle_fly(0.02, false, null)).toEqual({ bandit: 0, own: 0, impacts: [], graze: null, aloft: { own: 0, bandit: 0 } })
    answer.blast = PANIC
    expect(battle_blast(0, { x: 0, y: 0, z: 0 }, null, 0, 2)).toEqual({ kill: false, mask: 0, impacts: [], judged: -1, spot: { x: 0, y: 0, z: 0 } })
  })
  it('keeps the last damage cascade, never the words of the burst or the step between', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    fill.progress = [0, 0, 1, 0, 7] // the ownship burning, its mask 7
    const before = Array.from(battle_progress(0.5, 1, false, 0).slice(0, 5))
    expect(before, 'CONTROL').toEqual([0, 0, 1, 0, 7])
    fill.fly = [9, 9, 0, 9, 9]
    battle_fly(0.02, false, null) // writes the shared battle words
    answer.progress = PANIC
    expect(Array.from(battle_progress(0.5, 2, false, 0).slice(0, 5))).toEqual(before)
  })
  it('steps nothing: the frame keeps the last state, and its controls are offered again', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    fill.frame = [100, 2000, 300]
    const flown = flight_frame(controls, 0.1)
    expect(Array.from(flown.slice(0, 3)), 'CONTROL').toEqual([100, 2000, 300])
    expect(steps.value, 'CONTROL').toBeGreaterThan(0)
    answer.frame = PANIC
    expect(Array.from(flight_frame(controls, 0.1).slice(0, 3))).toEqual([100, 2000, 300])
    expect(steps.value).toBe(0)
    answer.get = PANIC
    expect(Array.from(flight_get().slice(0, 3))).toEqual([100, 2000, 300])
    expect(flight_get().length).toBeGreaterThan(SIZE)
  })
})

// Why a round went loose (#345): the core's word 20, round.Reasons numbered
// from 1, and 0 while it guides.
describe('a round gone loose', () => {
  it("reads why from the core's word 20", () => {
    const words = (cause: number) => [1, 3, ...Array<number>(18).fill(0), cause]
    fill.round_step = words(4)
    expect(round_step(0, 0.02, null, null)).toMatchObject({ phase: 3, reason: 'gimbal' })
    fill.round_step = words(5)
    expect(round_step(0, 0.02, null, null)?.reason).toBe('battery')
    fill.round_step = words(0)
    expect(round_step(0, 0.02, null, null)?.reason).toBe('')
  })
})

// A BVR joust's start (#46), off the core's output words: a core writes eight
// (each end's block, the first end's speed and flank, the separation, the
// line's bearing, the second end's speed and flank), one built before #319 six
// (both ends the first's speed and flank), and one before #295 five (the
// classic east-west line). The words are shared with every other call, so the
// last call's must never stand in for the ones an older core leaves unwritten.
describe('the joust opening', () => {
  it('reads the line’s bearing and each end’s speed and flank from the core, as an older core’s classic line and shared draw (#295, #319)', () => {
    fill.joust_opening = [9000, 5000, 250, 1, 120000, 0.5, 300, -1]
    expect(joust_opening(7, 'j15t', true)).toEqual({ altitude: [9000, 5000], speed: [250, 300], flank: [1, -1], apart: 120000, bearing: 0.5 })
    fill.joust_opening = [8000, 6000, 260, -1, 100000, 0.25] // before #319
    expect(joust_opening(7, 'j15t', true)).toEqual({ altitude: [8000, 6000], speed: [260, 260], flank: [-1, -1], apart: 100000, bearing: 0.25 })
    fill.joust_opening = [7000, 7000, 270, 1, 90000] // before #295
    expect(joust_opening(7, 'j15t', true)).toEqual({ altitude: [7000, 7000], speed: [270, 270], flank: [1, 1], apart: 90000, bearing: 0 })
    expect(sent('joust_opening')).toEqual(Array(3).fill(['bytes', 'bytes', 'j15t', true]))
  })
})

describe("a jet's fitting", () => {
  const tips = '-1,-1,0,0', wing = '-1,2,0,0'
  it("crosses to the ownship's model when it changes, the mask every frame", () => {
    flight_init({})
    for (let frame = 0; frame < 3; frame++) flight_stores(0b1100 >> frame, tips)
    expect(sent('stores')).toEqual([[0b1100, tips, ''], [0b0110, undefined, ''], [0b0011, undefined, '']])
    flight_stores(1, wing)
    flight_stores(1, wing)
    expect(sent('stores').slice(3)).toEqual([[1, wing, ''], [1, undefined, '']])
    flight_stores(1, undefined) // before the catalogue is read: the core keeps its own
    flight_stores(1, wing)
    expect(sent('stores').slice(5)).toEqual([[1, undefined, ''], [1, undefined, '']])
    flight_stores(1, wing, '0,3,0,0') // what the dispensers have let go crosses every frame, the fitting unchanged
    expect(sent('stores').slice(7)).toEqual([[1, undefined, '0,3,0,0']])
  })
  it('crosses again to a new model, and again after a call the core did not take', () => {
    flight_init({})
    flight_stores(3, tips)
    flight_init({}) // a new mission's model holds no fitting
    flight_stores(3, tips)
    expect(sent('stores')).toEqual([[3, tips, ''], [3, tips, '']])
    answer.stores = 'uninitialised'
    flight_stores(3, wing)
    delete answer.stores
    flight_stores(3, wing)
    flight_stores(3, wing)
    expect(sent('stores').slice(2)).toEqual([[3, wing, ''], [3, wing, ''], [3, undefined, '']])
  })
  it("crosses to a hulk when it changes, each hulk's its own, and again once the hulk is rigged anew", () => {
    expect(battle_hulk(0, 'fa18c')).toBe(true)
    for (let frame = 0; frame < 2; frame++) expect(battle_racks(0, 12, tips)).toBe(true)
    battle_racks(1, 12, tips)
    battle_racks(0, 4, wing)
    expect(sent('racks')).toEqual([[0, 12, tips], [0, 12, undefined], [1, 12, tips], [0, 4, wing]])
    battle_hulk(0, 'fa18c')
    battle_racks(0, 4, wing)
    battle_racks(1, 12, tips)
    expect(sent('racks').slice(4)).toEqual([[0, 4, wing], [1, 12, undefined]])
    battle_hulk(1, 'fa18c', 12, wing) // rigged with a fitting: that one is the hulk's
    battle_racks(1, 12, wing)
    expect(sent('racks').slice(6)).toEqual([[1, 12, undefined]])
    answer.racks = false // an unrigged hulk takes nothing
    expect(battle_racks(2, 12, tips)).toBe(false)
    delete answer.racks
    battle_racks(2, 12, tips)
    expect(sent('racks').slice(7)).toEqual([[2, 12, tips], [2, 12, tips]])
  })
  it('does not take a failed rig or rack for a done one', () => {
    answer.hulk = PANIC
    expect(battle_hulk(3, 'fa18c', 0, tips)).toBe(false)
    delete answer.hulk
    answer.racks = PANIC
    expect(battle_racks(3, 1, tips)).toBe(false)
    delete answer.racks
    battle_racks(3, 1, tips)
    expect(sent('racks')).toEqual([[3, 1, tips], [3, 1, tips]])
  })
})
