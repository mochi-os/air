// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import DATA from './airframes.json'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { afterEach, describe, expect, it } from 'vitest'
import { develop } from '../lib/developer'
import { MISSILES as RECORDS } from './missiles'
import { gauged } from './units'
import {
  LIMITS,
  RELEASE,
  PRESETS,
  ORDNANCE,
  air,
  amraams,
  asymmetry,
  captive,
  carried,
  developer,
  eject,
  entries,
  fitting,
  hardware,
  granted,
  heaters,
  emptied,
  left,
  mnemonic,
  stocked,
  spent,
  place_of,
  reach,
  rockets,
  taken,
  jettison,
  jammed,
  joined,
  resolve,
  seized,
  mask,
  matches,
  migrate,
  missiles_loaded,
  normalize,
  options,
  bots,
  offers,
  permitted,
  FAMILIES,
  family,
  outcome,
  outcomes,
  places,
  podded,
  request,
  tanked,
  rounds,
  shear,
  strip,
  weight,
  written,
  order,
  promote,
  put,
  kept,
  sequence,
  rearm,
  departed,
  ignite,
  adopt,
  burning,
  retain,
  masked,
  revised,
  type Catalog,
  type Fitment,
  type Loadout,
  type Rails,
  guidance,
  identity,
  magazine,
  missile,
  setup,
  standard,
} from './stores'
import { arm, DEFAULT_CONFIG, weapons_of } from '../lib/config'

afterEach(() => develop(false))

// A catalog mirroring the core's fa18c table: the rows a legal loadout names.
const FITMENTS: Fitment[] = [
  { name: '9m1', bit: 0, kind: 0, station: 1, mass: 86, area: 0.05, fuel: 0, lateral: -5.966, fixture: false },
  { name: '9m9', bit: 1, kind: 0, station: 9, mass: 86, area: 0.05, fuel: 0, lateral: 5.966, fixture: false },
  { name: 'rail2', bit: 2, kind: 4, station: 2, mass: 179, area: 0.04, fuel: 0, lateral: -3.455, fixture: true },
  { name: 'twin2', bit: 2, kind: 5, station: 2, mass: 290, area: 0.06, fuel: 0, lateral: -3.455, fixture: true },
  { name: '9m2a', bit: 4, kind: 0, station: 2, mass: 86, area: 0.05, fuel: 0, lateral: -3.808, fixture: false },
  { name: '9m2b', bit: 5, kind: 0, station: 2, mass: 86, area: 0.05, fuel: 0, lateral: -3.163, fixture: false },
  { name: 'rail8', bit: 6, kind: 4, station: 8, mass: 179, area: 0.04, fuel: 0, lateral: 3.455, fixture: true },
  { name: 'twin8', bit: 6, kind: 5, station: 8, mass: 290, area: 0.06, fuel: 0, lateral: 3.455, fixture: true },
  { name: '9m8a', bit: 8, kind: 0, station: 8, mass: 86, area: 0.05, fuel: 0, lateral: 3.808, fixture: false },
  { name: '9m8b', bit: 9, kind: 0, station: 8, mass: 86, area: 0.05, fuel: 0, lateral: 3.163, fixture: false },
  {
    name: 'pylon3',
    bit: 10,
    kind: 6,
    station: 3,
    mass: 136,
    area: 0.03,
    fuel: 0,
    lateral: -2.276,
    fixture: true,
  },
  {
    name: 'tank3',
    bit: 11,
    kind: 2,
    station: 3,
    mass: 158,
    area: 0.07,
    fuel: 1010,
    lateral: -2.265,
    fixture: false,
  },
  { name: 'pylon7', bit: 14, kind: 6, station: 7, mass: 136, area: 0.03, fuel: 0, lateral: 2.276, fixture: true },
  {
    name: 'tank7',
    bit: 15,
    kind: 2,
    station: 7,
    mass: 158,
    area: 0.07,
    fuel: 1010,
    lateral: 2.265,
    fixture: false,
  },
  { name: 'centreline5', bit: 18, kind: 7, station: 5, mass: 120, area: 0.03, fuel: 0, lateral: 0, fixture: true },
  { name: 'tank5', bit: 19, kind: 2, station: 5, mass: 158, area: 0.07, fuel: 1010, lateral: 0, fixture: false },
  { name: 'ejector4', bit: 20, kind: 8, station: 4, mass: 31, area: 0.01, fuel: 0, lateral: -1.066, fixture: true },
  { name: '120c4', bit: 21, kind: 1, station: 4, mass: 161.5, area: 0.04000000000000001, fuel: 0, lateral: -1.176, fixture: false },
  { name: 'ejector6', bit: 22, kind: 8, station: 6, mass: 31, area: 0.01, fuel: 0, lateral: 1.066, fixture: true },
  { name: '120c6', bit: 23, kind: 1, station: 6, mass: 161.5, area: 0.04000000000000001, fuel: 0, lateral: 1.176, fixture: false },
  { name: '120c2', bit: 3, kind: 1, station: 2, mass: 161.5, area: 0.05, fuel: 0, lateral: -3.441, fixture: false },
  { name: '120c8', bit: 7, kind: 1, station: 8, mass: 161.5, area: 0.05, fuel: 0, lateral: 3.441, fixture: false },
  { name: '120c3', bit: 11, kind: 1, station: 3, mass: 161.5, area: 0.05, fuel: 0, lateral: -2.263, fixture: false },
  { name: '120c7', bit: 15, kind: 1, station: 7, mass: 161.5, area: 0.05, fuel: 0, lateral: 2.263, fixture: false },
  { name: 'twin3', bit: 10, kind: 5, station: 3, mass: 290, area: 0.06, fuel: 0, lateral: -2.276, fixture: true },
  { name: 'twin7', bit: 14, kind: 5, station: 7, mass: 290, area: 0.06, fuel: 0, lateral: 2.276, fixture: true },
  { name: '120c2a', bit: 4, kind: 1, station: 2, mass: 161.5, area: 0.05, fuel: 0, lateral: -3.808, fixture: false },
  { name: '120c2b', bit: 5, kind: 1, station: 2, mass: 161.5, area: 0.05, fuel: 0, lateral: -3.163, fixture: false },
  { name: '120c8a', bit: 8, kind: 1, station: 8, mass: 161.5, area: 0.05, fuel: 0, lateral: 3.808, fixture: false },
  { name: '120c8b', bit: 9, kind: 1, station: 8, mass: 161.5, area: 0.05, fuel: 0, lateral: 3.163, fixture: false },
  {
    name: '120c3a',
    bit: 12,
    kind: 1,
    station: 3,
    mass: 161.5,
    area: 0.05,
    fuel: 0,
    lateral: -2.629,
    fixture: false,
  },
  {
    name: '120c3b',
    bit: 13,
    kind: 1,
    station: 3,
    mass: 161.5,
    area: 0.05,
    fuel: 0,
    lateral: -1.985,
    fixture: false,
  },
  { name: '120c7a', bit: 16, kind: 1, station: 7, mass: 161.5, area: 0.05, fuel: 0, lateral: 2.629, fixture: false },
  { name: '120c7b', bit: 17, kind: 1, station: 7, mass: 161.5, area: 0.05, fuel: 0, lateral: 1.985, fixture: false },
  { name: '9m3a', bit: 12, kind: 0, station: 3, mass: 86, area: 0.05, fuel: 0, lateral: -2.629, fixture: false },
  { name: '9m3b', bit: 13, kind: 0, station: 3, mass: 86, area: 0.05, fuel: 0, lateral: -1.985, fixture: false },
  { name: '9m7a', bit: 16, kind: 0, station: 7, mass: 86, area: 0.05, fuel: 0, lateral: 2.629, fixture: false },
  { name: '9m7b', bit: 17, kind: 0, station: 7, mass: 86, area: 0.05, fuel: 0, lateral: 1.985, fixture: false },
  { name: 'shoulder2b', bit: 5, kind: 3, station: 2, mass: 41, area: 0.01, fuel: 0, lateral: -3.287, fixture: false },
  { name: 'shoulder8b', bit: 9, kind: 3, station: 8, mass: 41, area: 0.01, fuel: 0, lateral: 3.287, fixture: false },
  { name: 'shoulder3b', bit: 13, kind: 3, station: 3, mass: 41, area: 0.01, fuel: 0, lateral: -2.109, fixture: false },
  { name: 'shoulder7b', bit: 17, kind: 3, station: 7, mass: 41, area: 0.01, fuel: 0, lateral: 2.109, fixture: false },
]
// The Fox 3 fit before #234: AMRAAM singles on the wing rails, inboard pylons
// and cheeks with the centreline tank. The stripping, jettison, mask and weight
// tests keep it for a fit that carries a tank and single rounds.
const TANKED = normalize({
  1: { fixture: 'rail', stores: ['9m'] },
  2: { fixture: 'rail', stores: ['120c'] },
  3: { fixture: 'pylon', stores: ['120c'] },
  4: { fixture: 'rail', stores: ['120c'] },
  5: { fixture: 'pylon', stores: ['tank'] },
  6: { fixture: 'rail', stores: ['120c'] },
  7: { fixture: 'pylon', stores: ['120c'] },
  8: { fixture: 'rail', stores: ['120c'] },
  9: { fixture: 'rail', stores: ['9m'] },
})

const BOOK: Catalog = {
  aircraft: 'fa18c',
  stores: FITMENTS,
  points: 24,
  default: ['9m1', '9m9'],
  internal: 4900,
  empty: 10700,
  index: new Map(FITMENTS.map((f, i) => [f.name, i])),
}

describe('normalize', () => {
  it('produces all nine stations from nothing', () => {
    const lo = normalize({})
    expect(Object.keys(lo)).toHaveLength(9)
    expect(lo['1']).toEqual({ fixture: 'rail', stores: [''] }) // tips: integral rail, empty point
    expect(lo['4']).toEqual({ fixture: '', stores: [] }) // cheeks: nothing until a future version
  })
  it('drops unknown fixtures and stores and resizes points', () => {
    const lo = normalize({
      2: { fixture: 'catapult', stores: ['brick'] },
      8: { fixture: 'twin', stores: ['9m', 'brick', '9m'] },
    })
    expect(lo['2']).toEqual({ fixture: '', stores: [] })
    expect(lo['8']).toEqual({ fixture: 'twin', stores: ['9m', ''] })
  })
  it('locks the tips to their rail', () => {
    expect(normalize({ 1: { fixture: '', stores: [] } })['1'].fixture).toBe(
      'rail'
    )
  })
})

describe('presets', () => {
  // what each aircraft's menu offers, and what a preset hangs, counted
  const NAMES = ['gun', 'fox2', 'fox3', 'strike', 'support', 'ships']
  const offered = (kind: string) => NAMES.filter((name) => offers(name, kind))
  const load = (name: string, kind: string) => {
    const count: Record<string, number> = {}
    for (const { fixture, stores } of Object.values(setup(kind).presets[name])) {
      for (const id of [...stores, ...(stores.length ? [] : [fixture])]) if (id) count[id] = (count[id] ?? 0) + 1
    }
    return count
  }
  it('are offered to an aircraft only where they arm it with what they are named for', () => {
    expect(Object.fromEntries(['fa18c', 'a10c', 'f16c52', 'f16c52plus', 'f22', 'f35a', 'f35b', 'f35c', 'rafale', 'typhoon', 'j15t', 'j20', 'j35', 'su57', 'h125', 'sr22', 'sr22t'].map((kind) => [kind, offered(kind).join(' ')]))).toEqual({
      fa18c: 'gun fox2 fox3 strike support',
      a10c: 'gun fox2 strike support', // no radar missiles
      f16c52: 'gun fox2 fox3 strike support',
      f16c52plus: 'gun fox2 fox3 strike support',
      f22: 'gun fox2 fox3',
      f35a: 'gun fox2 fox3',
      f35b: 'gun fox2 fox3',
      f35c: 'gun fox2 fox3',
      rafale: 'gun fox2 fox3 strike',
      typhoon: 'gun fox2 fox3',
      j15t: 'gun fox2 fox3 ships',
      j20: 'fox2 fox3', // no gun
      j35: 'fox2 fox3 ships',
      su57: 'gun fox2 fox3',
      h125: '',
      sr22: '',
      sr22t: '',
    })
  })
  it('hang every store their load is written with, on the stations that take it', () => {
    const falcon = { '120c': 4, tank: 2 }
    expect(load('support', 'fa18c')).toEqual({ '9m': 2, lau61: 4, gbu12: 4, '120c': 2, litening: 1 })
    expect(load('fox2', 'a10c')).toEqual({ '9m': 2, alq184: 1 })
    expect(load('support', 'a10c')).toEqual({ '9m': 2, alq184: 1, lau131: 3, gbu12: 6, litening: 1 })
    expect([load('strike', 'f16c52'), load('support', 'f16c52')]).toEqual([{ ...falcon, mk82: 6 }, { ...falcon, gbu12: 6, sniper: 1 }])
    expect([load('strike', 'f16c52plus'), load('support', 'f16c52plus')]).toEqual([{ ...falcon, mk82: 6, conformal: 1 }, { ...falcon, gbu12: 6, sniper: 1, conformal: 1 }])
    expect(load('strike', 'rafale')).toEqual({ 'mica-infrared': 2, meteor: 2, hammer: 6, tank: 2 })
    expect(load('ships', 'j15t')).toEqual({ yj83k: 4, pl15: 4, pl10: 4 })
    expect(load('ships', 'j35')).toEqual({ yj83k: 4, pl15: 4, pl10: 2 })
  })
  it('need air-to-ground open for every load against the ground or ships, and are known again by what they hang', () => {
    for (const kind of ['fa18c', 'a10c', 'f16c52', 'f16c52plus', 'rafale', 'j15t', 'j35']) {
      const { presets } = setup(kind)
      for (const name of offered(kind)) {
        const surface = ['strike', 'support', 'ships'].includes(name)
        expect([permitted(presets[name], 'open', kind), permitted(presets[name], 'open', kind, false), matches(presets[name], kind)], `${kind} ${name}`).toEqual([true, !surface, name])
      }
    }
  })
  it('load the fuel a jet pulls its most on for a close fight, as its bot does, and full tanks for the rest', () => {
    const shown = (kind: string) => Object.fromEntries(Object.entries(setup(kind).fuel).map(([name, fuel]) => [name, gauged(fuel, kind)]))
    expect(shown('j15t')).toEqual({ gun: 6000, fox2: 5300, fox3: 9500, ships: 9500 })
    expect(shown('j35')).toEqual({ gun: 7200, fox2: 3200, fox3: 7200, ships: 7200 })
    expect(shown('su57')).toEqual({ gun: 8000, fox2: 7800, fox3: 9700 })
    for (const kind of ['a10c', 'f16c52', 'f22', 'j20', 'rafale', 'typhoon']) expect(new Set(Object.values(setup(kind).fuel)), kind).toEqual(new Set([setup(kind).full]))
  })
  it('fox2 is six rounds: the tips and a pair on each outboard station', () => {
    expect(rounds(PRESETS.fox2).map((r) => r.name)).toEqual([
      '9m9',
      '9m1',
      '9m8a',
      '9m2a',
      '9m8b',
      '9m2b',
    ])
  })
  it('fox3 is tip heaters and ten AMRAAMs, the cheeks and four twins, with no tank (#234)', () => {
    expect(PRESETS.fox3['5']).toEqual({ fixture: '', stores: [] }) // the centreline bare: no tank
    for (const station of ['2', '3', '7', '8'])
      expect(PRESETS.fox3[station]).toEqual({ fixture: 'twin', stores: ['120c', '120c'] })
    expect(rounds(PRESETS.fox3).map((r) => r.name)).toEqual(['9m9', '9m1'])
    expect(amraams(PRESETS.fox3)).toEqual([
      '120c4',
      '120c6',
      '120c2a',
      '120c8a',
      '120c2b',
      '120c8b',
      '120c3a',
      '120c7a',
      '120c3b',
      '120c7b',
    ])
  })
  it('gun carries nothing', () => {
    expect(rounds(PRESETS.gun)).toHaveLength(0)
    expect(missiles_loaded(PRESETS.gun)).toBe(false)
  })
  it('matches recognises presets and rejects customs', () => {
    expect(matches(PRESETS.fox3)).toBe('fox3')
    const custom = structuredClone(PRESETS.fox2)
    custom['2'].stores[0] = ''
    expect(matches(custom)).toBe('')
  })
  it('carries the fuel and the dispenser split in the join\'s stores map, each only when chosen', () => {
    const lo = PRESETS.fox3
    expect(request(lo, 10800, 36)).toEqual({ ...lo, fuel: 10800, chaff: 36 })
    expect(request(lo, 10800, 0)).toEqual({ ...lo, fuel: 10800, chaff: 0 }) // all flares is a choice, not an absence
    expect(request(lo)).toEqual({ ...lo })
    expect(request(lo, 10800, null)).toEqual({ ...lo, fuel: 10800 }) // a preset's: the match's own load (#221)
    expect(request(lo, 10800, Number.NaN)).toEqual({ ...lo, fuel: 10800 })
    expect(request(undefined, undefined, 12)).toEqual({ chaff: 12 })
  })
  // A start never armed takes its preset's split as null, the fight's own
  // (#221, #293): JSON drops an undefined key, and the save would keep the
  // number before it. The loadout editor's slider, which writes the split, is
  // run in components/MissionSetup.test.ts.
  it('keeps the dispenser split with each start\u2019s loadout, one never armed saved as the fight\u2019s own', () => {
    const free = { ...DEFAULT_CONFIG, task: 'free' as const, armed: 'free' as const, chaff: 23 }
    const bvr = arm(free, 'bvr')
    expect(JSON.parse(JSON.stringify(bvr))).toHaveProperty('chaff', null)
    const back = arm({ ...bvr, chaff: 40 }, 'free')
    expect(back.chaff).toBe(23)
    expect(arm(back, 'bvr').chaff).toBe(40)
  })
  it('migrate maps the retired boolean', () => {
    expect(matches(migrate(true))).toBe('fox2')
    expect(matches(migrate(false))).toBe('gun')
  })
})

describe('rounds', () => {
  it('follows the SMS priority order: tips alternating, then outboards, twins outer first', () => {
    const lo = normalize({
      1: { fixture: 'rail', stores: ['9m'] },
      2: { fixture: 'twin', stores: ['9m', '9m'] },
      8: { fixture: 'twin', stores: ['9m', '9m'] },
      9: { fixture: 'rail', stores: ['9m'] },
    })
    expect(rounds(lo).map((r) => r.name)).toEqual([
      '9m9',
      '9m1',
      '9m8a',
      '9m2a',
      '9m8b',
      '9m2b',
    ])
  })
  it('handles asymmetry by exhausting the longer side', () => {
    const lo = normalize({
      2: { fixture: 'twin', stores: ['9m', '9m'] },
      9: { fixture: 'rail', stores: ['9m'] },
    })
    expect(rounds(lo).map((r) => r.name)).toEqual(['9m9', '9m2a', '9m2b'])
  })
})

describe('strip', () => {
  it('removes missiles and keeps fixtures and tanks', () => {
    const lo = strip(TANKED)
    expect(missiles_loaded(lo)).toBe(false)
    expect(amraams(lo)).toEqual([])
    expect(lo['5']).toEqual({ fixture: 'pylon', stores: ['tank'] })
    expect(lo['2']).toEqual({ fixture: 'rail', stores: [''] }) // the rail stays, empty and draggy
  })
})

describe('shear', () => {
  it('leaves the stations a wing took bare, a fixed one too, and the rest as they were', () => {
    const lo = shear(PRESETS.fox2, [9, 8])
    expect(lo['8']).toEqual({ fixture: '', stores: [] })
    expect(lo['9'].stores.filter(Boolean)).toEqual([])
    expect(rounds(lo)).toEqual(rounds(PRESETS.fox2).filter(({ station }) => station < 8))
    expect(rounds(PRESETS.fox2).length - rounds(lo).length).toBe(3)
    expect([lo['1'], lo['2']]).toEqual([PRESETS.fox2['1'], PRESETS.fox2['2']])
    expect(shear(lo, [])).toEqual(lo)
  })
})

describe('jettison', () => {
  it('stores drop empties the mounts and keeps the fixture', () => {
    const lo = jettison(TANKED, 5, 'stores')
    expect(lo['5']).toEqual({ fixture: 'pylon', stores: [''] })
    expect(lo['2']).toEqual(TANKED['2']) // untouched stations survive verbatim
  })
  it('rack drop clears the fixture with everything on it, down to the pylon', () => {
    const lo = jettison(TANKED, 2, 'rack')
    expect(lo['2']).toEqual({ fixture: 'pylon', stores: [''] })
    expect(jettison(lo, 2, 'rack')).toEqual(lo) // which stays, however often it is pressed
    expect(jettison(TANKED, 5, 'rack')['5']).toEqual({ fixture: 'pylon', stores: [''] })
    expect(jettison(PRESETS.fox3, 4, 'rack')['4']).toEqual({ fixture: '', stores: [] }) // a cheek has none
  })
  it("finds each aircraft's own tanks, and never the weapons beside them", () => {
    const pylon = (...stores: string[]) => ({ fixture: 'pylon', stores })
    expect(tanked(TANKED)).toEqual([5])
    expect(tanked({ 3: pylon('tank'), 5: pylon('blu111'), 7: pylon('tank') })).toEqual([3, 7])
    expect(tanked({ 3: pylon('mk82'), 4: pylon('tank'), 5: pylon('gbu38'), 7: pylon('mk82'), 8: pylon('tank') }, 'a10c')).toEqual([4, 8])
    expect(tanked({ 9: pylon('tank'), 10: pylon('tank') }, 'f22')).toEqual([9, 10])
    expect(tanked({ 4: pylon('tank'), 5: pylon('belly'), 6: pylon('tank') }, 'f16c52')).toEqual([4, 5, 6]) // its middle one is another size, by another name
    expect(tanked({}, 'sr22')).toEqual([])
  })
  it("an F-16's wing tank takes its pylon with it, its middle one leaves it", () => {
    const pylon = (...stores: string[]) => ({ fixture: 'pylon', stores })
    const lo = normalize({ 4: pylon('tank'), 5: pylon('belly'), 6: pylon('') }, 'f16c52')
    for (const what of ['stores', 'rack'] as const) {
      expect(jettison(lo, 4, what, 'f16c52')['4']).toEqual({ fixture: '', stores: [] })
      expect(jettison(lo, 5, what, 'f16c52')['5']).toEqual(pylon(''))
    }
    expect(jettison(lo, 6, 'stores', 'f16c52')['6']).toEqual(pylon(''))
  })
  it('joins a tank and the pylon that goes with it, on the Typhoon and the F-16 alone, and only while the tank hangs', () => {
    const found: string[] = []
    for (const [kind, { stores }] of Object.entries(DATA.aircraft))
      for (const [at, held] of stores.stations.entries())
        for (const { name: fixture } of held.fixtures)
          for (const store of ['tank', 'tank-small', 'belly']) {
            const station = at + 1, key = String(station), lo = normalize({ [station]: { fixture, stores: [store] } }, kind), names = lo[key] ? joined(station, lo[key], kind) : []
            if (!names.length) continue
            found.push(`${kind} ${names.join(' ')}`)
            for (const what of ['stores', 'rack'] as const) expect(entries(station, jettison(lo, station, what, kind)[key], kind), `${kind} ${station} ${what}`).toEqual([]) // they leave together
          }
    expect(found.sort()).toEqual(['f16c52 pylon4 tank4', 'f16c52 pylon6 tank6', 'f16c52plus pylon4 tank4', 'f16c52plus pylon6 tank6', 'typhoon tank5 pylon5', 'typhoon tank6 pylon6'])
    expect(joined(4, { fixture: 'pylon', stores: [''] }, 'f16c52')).toEqual([])
  })
  it('wingtips never jettison', () => {
    const lo = jettison(PRESETS.fox2, 9, 'rack')
    expect(lo['9']).toEqual(PRESETS.fox2['9'])
  })
  it('out-of-range stations are refused untouched', () => {
    expect(jettison(TANKED, 0, 'rack')).toEqual(TANKED)
    expect(jettison(TANKED, 12, 'stores')).toEqual(TANKED)
  })
  it('carriage limits are NATOPS figure 4-4: tanks only, per station, no g term', () => {
    // Air-to-air missiles, rails and pylons are inside the basic-aircraft
    // envelope (4.1.2, figure 4-3 title block) — an entry for them would shed
    // racks in a failure mode the real jet does not have.
    for (const f of FITMENTS) {
      if (f.fuel > 0) {
        expect(LIMITS[f.name]).toBeDefined()
      } else {
        expect(LIMITS[f.name]).toBeUndefined()
        expect(LIMITS[f.name.replace(/[0-9ab]+$/, '')]).toBeUndefined()
      }
    }
    expect(LIMITS.tank3).toEqual({ knots: 635, mach: 1.6 })
    expect(LIMITS.tank7).toEqual({ knots: 635, mach: 1.6 })
    expect(LIMITS.tank5).toEqual({ mach: 1.8 }) // the centreline has NO KCAS figure — the airframe's own envelope is the airspeed side
    for (const limit of Object.values(LIMITS)) expect('g' in limit).toBe(false) // LBA: no store g limit exists
    expect(RELEASE).toEqual({ knots: 575, mach: 0.95, low: 1.0, high: 2.0 }) // the figure's jettison half
  })
})

describe('mask', () => {
  it('bare tips loadout with rounds aboard is the default mask', () => {
    const tips = normalize({
      1: { fixture: 'rail', stores: ['9m'] },
      9: { fixture: 'rail', stores: ['9m'] },
    })
    expect(mask(tips, 0, BOOK)).toBe(0b11)
  })
  it('clears bits as rounds fire in order', () => {
    const has = (m: number, name: string) =>
      Math.floor(m / 2 ** BOOK.stores[BOOK.index.get(name)!].bit) % 2 === 1
    const full = mask(PRESETS.fox2, 0, BOOK)
    expect(has(full, '9m9')).toBe(true)
    const one = mask(PRESETS.fox2, 1, BOOK) // 9m9 departs first
    expect(has(one, '9m9')).toBe(false)
    expect(has(one, '9m1')).toBe(true)
    const spent = mask(PRESETS.fox2, 6, BOOK)
    for (const name of ['9m1', '9m9', '9m2a', '9m8a', '9m2b', '9m8b'])
      expect(has(spent, name)).toBe(false)
    expect(has(spent, 'twin2')).toBe(true) // empty rails stay, with their drag
    const single = mask(normalize({ 2: { fixture: 'rail', stores: ['9m'] }, 8: { fixture: 'rail', stores: ['9m'] } }), 2, BOOK)
    for (const name of ['9m2a', '9m8a']) expect(has(single, name), name).toBe(false)
    for (const name of ['rail2', 'rail8', 'shoulder2b', 'shoulder8b']) expect(has(single, name), name).toBe(true)
  })
  it('keeps tanks and fixtures regardless of fired count', () => {
    const has = (m: number, name: string) =>
      Math.floor(m / 2 ** BOOK.stores[BOOK.index.get(name)!].bit) % 2 === 1
    const bits = mask(TANKED, 2, BOOK)
    expect(has(bits, 'tank5')).toBe(true)
    expect(has(bits, 'centreline5')).toBe(true)
  })
  it('carries the ten-round fit and sheds fired AMRAAMs in their own order', () => {
    const has = (m: number, name: string) =>
      Math.floor(m / 2 ** BOOK.stores[BOOK.index.get(name)!].bit) % 2 === 1
    const lo = normalize({
      2: { fixture: 'twin', stores: ['120c', '120c'] },
      3: { fixture: 'twin', stores: ['120c', '120c'] },
      4: { fixture: 'rail', stores: ['120c'] },
      6: { fixture: 'rail', stores: ['120c'] },
      7: { fixture: 'twin', stores: ['120c', '120c'] },
      8: { fixture: 'twin', stores: ['120c', '120c'] },
    })
    const full = mask(lo, 0, BOOK)
    for (const name of ['120c4', '120c2a', '120c3b', '120c7b'])
      expect(has(full, name)).toBe(true)
    const two = mask(lo, 0, BOOK, 2) // both cheeks away
    expect(has(two, '120c4')).toBe(false)
    expect(has(two, '120c6')).toBe(false)
    expect(has(two, '120c2a')).toBe(true)
    expect(has(two, 'ejector4')).toBe(true) // the empty ejector stays
    const dry = mask(lo, 0, BOOK, 10)
    for (const name of ['120c4', '120c2a', '120c2b', '120c3a', '120c7b'])
      expect(has(dry, name)).toBe(false)
    expect(has(dry, 'twin2')).toBe(true) // empty twins stay, with their drag
  })
})

describe('fitting', () => {
  const at = (name: string) => BOOK.stores[BOOK.index.get(name)!]
  it('puts each entry\'s store on its point and nothing on the rest', () => {
    const fitted = fitting(PRESETS.fox2, BOOK)
    expect(fitted).toHaveLength(BOOK.points)
    const named = new Set<number>()
    for (let station = 1; station <= 9; station++)
      for (const name of entries(station, PRESETS.fox2[String(station)])) {
        expect(fitted[at(name).bit], name).toBe(at(name).kind)
        named.add(at(name).bit)
      }
    fitted.forEach((kind, point) => { if (!named.has(point)) expect(kind, `point ${point}`).toBe(-1) })
  })
  it('tells a twin from a pylon on the same point', () => {
    const twin = normalize({ 3: { fixture: 'twin', stores: ['120c', '120c'] } })
    const pylon = normalize({ 3: { fixture: 'pylon', stores: ['tank'] } })
    expect(at('twin3').bit).toBe(at('pylon3').bit)
    expect(fitting(twin, BOOK)[at('twin3').bit]).toBe(at('twin3').kind)
    expect(fitting(pylon, BOOK)[at('pylon3').bit]).toBe(at('pylon3').kind)
    expect(fitting(twin, BOOK)[at('120c3a').bit]).toBe(at('120c3a').kind)
    expect(fitting(twin, BOOK)[at('120c3b').bit]).toBe(at('120c3b').kind)
    // the same point, read back through the mask, names what the loadout hangs there
    const bit = 2 ** at('twin3').bit
    expect(masked(bit, twin, BOOK)).toEqual(['twin3'])
    expect(masked(bit, pylon, BOOK)).toEqual(['pylon3'])
  })
})

describe('weight', () => {
  it('sums hardware and tank capacity', () => {
    const w = weight(TANKED, BOOK)
    // 2 tips + wing rails + cheek ejectors + inboard pylons + centreline pylon and tank + 6 AMRAAMs
    expect(w.hardware).toBe(
      86 * 2 + 179 * 2 + 31 * 2 + 136 * 2 + 120 + 158 + 161.5 * 6
    )
    expect(w.fuel).toBe(1010)
  })
  it('the Fox 2 fit is two twins, and a single AIM-9 carries its empty inboard LAU-7', () => {
    // 2 tips + 2 twins + 4 wing AIM-9s
    expect(weight(PRESETS.fox2, BOOK).hardware).toBe(86 * 2 + 290 * 2 + 86 * 4)
    // 2 tips + a rail, its AIM-9 and its empty LAU-7
    expect(weight(normalize({ 1: { fixture: 'rail', stores: ['9m'] }, 2: { fixture: 'rail', stores: ['9m'] }, 9: { fixture: 'rail', stores: ['9m'] } }), BOOK).hardware).toBe(86 * 2 + 179 + 86 + 41)
  })
  it('the Fox 3 fit carries no fuel outside the jet (#234)', () => {
    // 2 tips + 4 twins + 2 cheek ejectors + 10 AMRAAMs
    expect(weight(PRESETS.fox3, BOOK)).toEqual({ hardware: 86 * 2 + 290 * 4 + 31 * 2 + 161.5 * 10, fuel: 0 })
  })
  it('gun weighs nothing', () => {
    expect(weight(PRESETS.gun, BOOK)).toEqual({ hardware: 0, fuel: 0 })
  })
})

describe('asymmetry', () => {
  it('is zero for the symmetric presets', () => {
    expect(asymmetry(PRESETS.gun, BOOK)).toBeCloseTo(0)
    expect(asymmetry(PRESETS.fox2, BOOK)).toBeCloseTo(0)
    expect(asymmetry(PRESETS.fox3, BOOK)).toBeCloseTo(0)
  })
  it('one full tank to port is the NATOPS example — over every landing limit', () => {
    // Tank on 3, bare pylon on 7: the pylons cancel and the moment is the
    // full tank alone, (158 + 1010) kg × 2.265 m = -2646 kg·m ≈ 19,100 ft·lb —
    // legal in flight (26,000), illegal for any carrier landing (17,000).
    const lopsided = normalize({
      3: { fixture: 'pylon', stores: ['tank'] },
      7: { fixture: 'pylon', stores: [] },
    })
    const moment = asymmetry(lopsided, BOOK)
    expect(moment).toBeCloseTo(-(158 + 1010) * 2.265, 5)
    expect(Math.abs(moment) * 7.233).toBeGreaterThan(17000)
    expect(Math.abs(moment) * 7.233).toBeLessThan(26000)
  })
  it('a lone wing heater hangs outboard with its empty rail inboard', () => {
    const lone = normalize({ 2: { fixture: 'rail', stores: ['9m'] } })
    expect(asymmetry(lone, BOOK)).toBeCloseTo(-(179 * 3.455 + 86 * 3.808 + 41 * 3.287), 5)
  })
  it('a lone tip missile stays inside the catapult limit', () => {
    const odd = normalize({ 9: { fixture: 'rail', stores: ['9m'] } })
    expect(Math.abs(asymmetry(odd, BOOK)) * 7.233).toBeLessThan(6000)
  })
})

describe('outcomes', () => {
  it('round-trips every entry on every station', () => {
    for (let station = 1; station <= 9; station++) {
      for (const entry of outcomes(station)) {
        expect(outcome(station, entry.slot)).toBe(entry.id)
      }
    }
  })
  it('every outcome is a legal, normalize-stable slot', () => {
    for (let station = 1; station <= 9; station++) {
      for (const entry of outcomes(station)) {
        const lo = normalize({ [String(station)]: entry.slot })
        expect(lo[String(station)]).toEqual(entry.slot)
      }
    }
  })
  it('offers a Sidewinder on the tips and the outboard stations alone', () => {
    const offered = (station: number) => outcomes(station, true).filter((o) => o.slot.stores.includes('9m') && !o.hidden).map((o) => o.id)
    expect([1, 2, 3, 4, 5, 6, 7, 8, 9].map(offered)).toEqual([['9m'], ['9m', '9m2'], [], [], [], [], [], ['9m', '9m2'], ['9m']])
  })
  it('every normalized slot resolves to some outcome', () => {
    // the setup can only write outcomes, but older configs wrote raw slots —
    // whatever normalize() admits must render as a current value
    const twin = normalize({ 2: { fixture: 'twin', stores: ['9m', ''] } })
    expect(outcome(2, twin['2'])).toBe('twin1')
    expect(outcomes(2).find((o) => o.id === 'twin1')?.hidden).toBe(true)
  })
  it('offers a bomb on the wing pylons where air-to-ground is open, and reads one carried where it is not', () => {
    for (const station of [2, 3, 7, 8]) {
      expect(outcomes(station, true).find((o) => o.id === 'blu111')).toEqual({ id: 'blu111', slot: { fixture: 'pylon', stores: ['blu111'] } })
      expect(outcomes(station).find((o) => o.id === 'blu111')?.hidden).toBe(true)
      expect(outcome(station, { fixture: 'pylon', stores: ['blu111'] })).toBe('blu111')
    }
    for (const station of [1, 4, 6, 9]) expect(outcomes(station, true).some((o) => o.id === 'blu111')).toBe(false)
  })
  // NAVEDTRA 14313 fig 15-20 marks the BRU-32 and the BRU-33 on station 5; nothing guided hangs there.
  it('offers the centreline each plain bomb alone and a pair of BLU-111s, plain or retarded, where air-to-ground is open', () => {
    const bombs = (ground: boolean) => outcomes(5, ground).filter((o) => family(o.id) === 'bombs')
    const ids = ['blu111', 'bru33:blu111+blu111', 'bsu86', 'bru33:bsu86+bsu86', 'blu110', 'blu117']
    expect(bombs(true).filter((o) => !o.hidden).map((o) => o.id).sort()).toEqual([...ids].sort())
    expect(bombs(false).filter((o) => !o.hidden)).toEqual([]) // hidden where air-to-ground is closed
    for (const id of ids) {
      const { slot } = bombs(false).find((o) => o.id === id)!
      expect(normalize({ 5: slot })['5'], id).toEqual(slot) // and still read
      expect(outcome(5, slot)).toBe(id)
    }
    for (const id of ['gbu38', 'gbu12', 'gbu54', 'lau61', 'agm84d', 'agm65e', 'agm88', '9m', '120c'])
      for (const fixture of ['pylon', 'bru33', 'bru55', 'lau117', 'lau118', 'rail']) expect(normalize({ 5: { fixture, stores: [id, id] } })['5'].stores, `${fixture} ${id}`).not.toContain(id)
  })
  it('jettisons the centreline\'s bombs, and its twin rack with them, down to its pylon, which stays', () => {
    const pair = normalize({ 5: { fixture: 'bru33', stores: ['bsu86', 'bsu86'] } }), bare = { fixture: 'pylon', stores: [''] }
    expect(entries(5, pair['5'])).toEqual(['centreline5', 'bru335', 'bsu865c', 'bsu865d'])
    expect(jettison(pair, 5, 'stores')['5']).toEqual({ fixture: 'bru33', stores: ['', ''] })
    expect(jettison(pair, 5, 'rack')['5']).toEqual(bare)
    expect(jettison(normalize({ 5: { fixture: 'pylon', stores: ['blu117'] } }), 5, 'stores')['5']).toEqual(bare)
  })
  it('offers a pair on a BRU-33 after its single, for the stores that rack takes, and a rocket pod on it alone', () => {
    for (const station of [2, 3, 7, 8]) {
      const shown = outcomes(station, true).filter((o) => !o.hidden).map((o) => o.id)
      expect(shown.filter((id) => id.startsWith('bru33')), String(station)).toEqual(['blu111', 'bsu86', 'blu110', 'gbu12'].map((id) => `bru33:${id}+${id}`).concat('bru33:lau61@10', 'bru33:lau61+lau61', 'bru33:lau10@10', 'bru33:lau10+lau10', 'bru33:lau68@10', 'bru33:lau68+lau68').sort((a, b) => shown.indexOf(a) - shown.indexOf(b)))
      expect(shown.indexOf('bru33:blu111+blu111')).toBe(shown.indexOf('blu111') + 1)
      expect(outcomes(station, true).find((o) => o.id === 'bru33:blu111+blu111')?.slot).toEqual({ fixture: 'bru33', stores: ['blu111', 'blu111'] })
      expect(outcomes(station).filter((o) => o.slot.fixture === 'bru33' && !o.hidden)).toEqual([]) // hidden where air-to-ground is closed
      expect(outcomes(station).some((o) => o.id === 'bru33:blu111+blu111')).toBe(true) // and still read
      expect(outcomes(station, true).find((o) => o.id === outcome(station, { fixture: 'bru33', stores: ['blu111', 'gbu12'] }))?.hidden).toBe(true) // a mix is read, not offered
      expect(new Set(shown).size).toBe(shown.length)
    }
    for (const station of [1, 4, 6, 9]) expect(outcomes(station, true).some((o) => o.slot.fixture === 'bru33')).toBe(false)
  })
  it.each([['lau117', 'agm65e'], ['lau118', 'agm88']])('offers the launcher %s with its %s once on each wing station, and reads one where air-to-ground is closed and the launcher empty', (fixture, missile) => {
    const slot = { fixture, stores: [missile] }
    for (const station of [2, 3, 7, 8]) {
      const open = outcomes(station, true)
      expect(open.filter((o) => o.slot.fixture === fixture), String(station)).toEqual([{ id: `${fixture}:${missile}`, slot }, { id: `${fixture}:`, slot: { fixture, stores: [''] }, hidden: true }])
      expect(outcomes(station).find((o) => o.id === `${fixture}:${missile}`)?.hidden).toBe(true)
      expect(outcome(station, slot)).toBe(`${fixture}:${missile}`)
      expect(outcome(station, { fixture, stores: [''] })).toBe(`${fixture}:`)
    }
    for (const station of [1, 4, 5, 6, 9]) expect(outcomes(station, true).some((o) => o.slot.fixture === fixture)).toBe(false)
    expect(family(`${fixture}:${missile}`)).toBe('bombs')
  })
  it('offers the Harpoon once on each wing pylon, on no rack or launcher, and reads one where air-to-ground is closed', () => {
    const slot = { fixture: 'pylon', stores: ['agm84d'] }
    for (const station of [2, 3, 7, 8]) {
      expect(outcomes(station, true).filter((o) => o.slot.stores.includes('agm84d')), String(station)).toEqual([{ id: 'agm84d', slot }])
      expect(outcomes(station).find((o) => o.id === 'agm84d')?.hidden).toBe(true)
      expect(outcome(station, slot)).toBe('agm84d')
    }
    for (const station of [1, 4, 5, 6, 9]) expect(outcomes(station, true).some((o) => o.slot.stores.includes('agm84d'))).toBe(false)
    expect(family('agm84d')).toBe('bombs')
  })
  it('lists the Harpoon, the HARM and then the Maverick last of the air-to-ground stores, after every bomb and pod of rockets', () => {
    for (const station of [2, 3, 7, 8]) {
      const shown = outcomes(station, true).filter((o) => !o.hidden && family(o.id) === 'bombs').map((o) => o.id)
      expect(shown.length, String(station)).toBeGreaterThan(3)
      expect(shown.slice(-3)).toEqual(['agm84d', 'lau118:agm88', 'lau117:agm65e'])
    }
  })
  it('offers a pair of GBU-38s on a BRU-55 after the single, and nothing else on that rack', () => {
    const pair = { fixture: 'bru55', stores: ['gbu38', 'gbu38'] }
    for (const station of [2, 3, 7, 8]) {
      const shown = outcomes(station, true).filter((o) => !o.hidden).map((o) => o.id)
      expect(shown.filter((id) => id.startsWith('bru55')), String(station)).toEqual(['bru55:gbu38+gbu38'])
      expect(shown.indexOf('bru55:gbu38+gbu38')).toBe(shown.indexOf('gbu38') + 1)
      expect(outcomes(station, true).find((o) => o.id === 'bru55:gbu38+gbu38')?.slot).toEqual(pair)
      expect(family('bru55:gbu38+gbu38')).toBe('bombs')
      expect(outcomes(station).filter((o) => o.slot.fixture === 'bru55' && !o.hidden)).toEqual([]) // hidden where air-to-ground is closed
      expect(outcome(station, pair)).toBe('bru55:gbu38+gbu38') // and still read
      expect(outcomes(station, true).find((o) => o.id === outcome(station, { fixture: 'bru55', stores: ['', 'gbu38'] }))?.hidden).toBe(true) // one left aboard is read, not offered
      expect(options(station, 'bru55')).toEqual(['', 'gbu38'])
      expect(options(station, 'bru33')).not.toContain('gbu38')
      expect(entries(station, pair)).toEqual([`pylon${station}`, `bru55${station}`, `gbu38${station}c`, `gbu38${station}d`])
      expect(jettison(normalize({ [station]: pair }), station, 'rack')[station]).toEqual({ fixture: 'pylon', stores: [''] })
    }
    for (const station of [1, 4, 5, 6, 9]) expect(outcomes(station, true).some((o) => o.slot.fixture === 'bru55')).toBe(false)
  })
  it('offers the targeting pod under the left cheek and the centreline where air-to-ground is open, and reads one carried where it is not', () => {
    for (const station of [4, 5]) {
      expect(outcomes(station, true).find((o) => o.id === 'litening')).toEqual({ id: 'litening', slot: { fixture: 'litening', stores: [] } })
      expect(outcomes(station).find((o) => o.id === 'litening')?.hidden).toBe(true)
      expect(outcome(station, { fixture: 'litening', stores: [] })).toBe('litening')
    }
    for (const station of [1, 2, 3, 6, 7, 8, 9]) expect(outcomes(station, true).some((o) => o.id === 'litening'), String(station)).toBe(false)
  })
  it('sorts each choice into its kind, the kinds listed missiles, then bombs, then pods, then fuel tanks', () => {
    expect(['', 'pylon', 'twin0', '9m', '120c2', 'mixed', 'tank', 'blu111', 'litening', 'litening:', 'pylon:'].map(family)).toEqual(['', 'other', 'other', 'missiles', 'missiles', 'missiles', 'tanks', 'bombs', 'pods', 'pods', 'other'])
    expect(FAMILIES).toEqual(['', 'guns', 'missiles', 'bombs', 'pods', 'tanks', 'equipment', 'other'])
  })
  it("offers the H125's sling hook, off until chosen and in a fight of guns alone too", () => {
    expect(outcomes(1, false, 'h125').map((o) => [o.id, family(o.id), !!o.hidden])).toEqual([['', '', false], ['sling:', 'equipment', false]])
    const fitted = { '1': { fixture: 'sling', stores: [] } }
    expect(normalize({}, 'h125')['1'].fixture).toBe('')
    expect(entries(1, fitted['1'], 'h125')).toEqual(['sling1'])
    for (const weapons of ['guns', 'fox2', 'open'] as const) expect(permitted(fitted, weapons, 'h125')).toBe(true)
  })
  it('presets are expressible as outcomes', () => {
    for (const preset of Object.values(PRESETS)) {
      for (let station = 1; station <= 9; station++) {
        expect(
          outcomes(station).some(
            (o) => outcome(station, preset[String(station)]) === o.id
          )
        ).toBe(true)
      }
    }
  })
})

describe('entries', () => {
  it('twin points map outer then inner', () => {
    expect(entries(8, { fixture: 'twin', stores: ['9m', '9m'] })).toEqual([
      'twin8',
      '9m8a',
      '9m8b',
    ])
  })
  it('a bare pylon is hardware only', () => {
    expect(entries(3, { fixture: 'pylon', stores: [''] })).toEqual(['pylon3'])
  })
  it('a single AIM-9 on a wing pylon carries the empty LAU-7 on its inboard shoulder', () => {
    expect(entries(2, { fixture: 'rail', stores: ['9m'] })).toEqual(['rail2', '9m2a', 'shoulder2b'])
    // a single AIM-120 rides the LAU-115's own rail; a twin's rails are in its own entry
    expect(entries(8, { fixture: 'rail', stores: ['120c'] })).toEqual(['rail8', '120c8'])
    expect(entries(8, { fixture: 'twin', stores: ['9m', ''] })).toEqual(['twin8', '9m8a'])
    expect(entries(9, { fixture: 'rail', stores: ['9m'] })).toEqual(['9m9'])
  })
  it("the cheeks' rail is the LAU-116 ejector and the centreline's pylon the SUU-62", () => {
    expect(entries(4, { fixture: 'rail', stores: ['120c'] })).toEqual(['ejector4', '120c4'])
    expect(entries(6, { fixture: 'rail', stores: [''] })).toEqual(['ejector6'])
    expect(entries(5, { fixture: 'pylon', stores: ['tank'] })).toEqual(['centreline5', 'tank5'])
    expect(entries(3, { fixture: 'pylon', stores: ['tank'] })).toEqual(['pylon3', 'tank3'])
  })
  it('names the fixtures as hardware and nothing else', () => {
    for (const name of ['rail2', 'twin8', 'pylon3', 'ejector4', 'centreline5']) expect(hardware(name), name).toBe(true)
    for (const name of ['9m1', '9m2a', '120c4', 'tank5', 'shoulder3b', 'railing2']) expect(hardware(name), name).toBe(false)
  })
  it('places and options describe the strip', () => {
    expect(places(2, 'twin')).toBe(2)
    expect(places(2, '')).toBe(0)
    expect(places(1, 'twin')).toBe(0) // a tip takes none
    expect(options(5, 'pylon')).toEqual(['', 'tank', 'blu111', 'bsu86', 'blu110', 'blu117'])
    expect(options(1, 'rail')).toEqual(['', '9m'])
  })
})

describe('amraam (#27)', () => {
  it('cheeks take only the AIM-120C; wing rails and twin points take either family', () => {
    expect(options(4, 'rail')).toEqual(['', '120c'])
    expect(options(2, 'rail')).toEqual(['', '9m', '120c'])
    expect(options(2, 'twin')).toEqual(['', '9m', '120c'])
    expect(entries(6, { fixture: 'rail', stores: ['120c'] })).toEqual([
      'ejector6',
      '120c6',
    ])
    expect(entries(2, { fixture: 'rail', stores: ['120c'] })).toEqual([
      'rail2',
      '120c2',
    ])
    const lo = normalize({
      4: { fixture: 'rail', stores: ['9m'] },
      2: { fixture: 'twin', stores: ['120c', '120c'] },
    })
    expect(lo['4'].stores).toEqual(['']) // a heater on the cheek is not a thing
    expect(lo['2'].stores).toEqual(['120c', '120c']) // the twin's LAU-127 points carry the pair
    expect(entries(2, lo['2'])).toEqual(['twin2', '120c2a', '120c2b'])
  })
  it('the outboards alone carry heaters under the wing, single or in pairs, and the inboards AMRAAMs', () => {
    for (const station of [2, 8]) {
      expect(options(station, 'rail')).toEqual(['', '9m', '120c'])
      expect(options(station, 'twin')).toEqual(['', '9m', '120c'])
    }
    for (const station of [3, 7]) expect(options(station, 'twin')).toEqual(['', '120c'])
    expect(options(7, 'pylon')).toEqual(['', 'tank', '120c', 'blu111', 'bsu86', 'gbu38', 'gbu12', 'gbu54', 'blu110', 'gbu32', 'gbu16', 'blu117', 'gbu31', 'gbu10', 'agm84d'])
    const lo = normalize({
      2: { fixture: 'twin', stores: ['9m', '120c'] },
      3: { fixture: 'twin', stores: ['9m', '120c'] },
      7: { fixture: 'pylon', stores: ['9m'] },
      5: { fixture: 'pylon', stores: ['9m'] },
    })
    expect(lo['2'].stores).toEqual(['9m', '120c']) // a mixed pair is real carriage, kept
    expect(entries(2, lo['2'])).toEqual(['twin2', '9m2a', '120c2b'])
    expect(entries(3, lo['3'])).toEqual(['twin3', '120c3b']) // the AMRAAM beside it stays
    expect(entries(7, lo['7'])).toEqual(['pylon7'])
    expect(lo['5'].stores).toEqual(['']) // the centreline never carries a missile
    expect(entries(7, { fixture: 'twin', stores: ['120c', '120c'] })).toEqual([
      'twin7',
      '120c7a',
      '120c7b',
    ])
  })
  it('the 9M order is the tips, then the outboard pairs, a round from each side in turn, starboard first', () => {
    const lo = normalize({
      1: { fixture: 'rail', stores: ['9m'] },
      2: { fixture: 'twin', stores: ['9m', '9m'] },
      8: { fixture: 'twin', stores: ['9m', '9m'] },
      9: { fixture: 'rail', stores: ['9m'] },
    })
    expect(rounds(lo).map((r) => r.name)).toEqual([
      '9m9',
      '9m1',
      '9m8a',
      '9m2a',
      '9m8b',
      '9m2b',
    ])
  })
  it('amraams fires cheeks, then outboard rails, then inboard pylons, port first', () => {
    const lo = normalize({
      2: { fixture: 'rail', stores: ['120c'] },
      3: { fixture: 'pylon', stores: ['120c'] },
      4: { fixture: 'rail', stores: ['120c'] },
      6: { fixture: 'rail', stores: ['120c'] },
      7: { fixture: 'pylon', stores: ['120c'] },
      8: { fixture: 'rail', stores: ['120c'] },
    })
    expect(amraams(lo)).toEqual([
      '120c4',
      '120c6',
      '120c2',
      '120c8',
      '120c3',
      '120c7',
    ])
    expect(amraams(PRESETS.fox2)).toEqual([])
  })
  it('ejector points punch, rail points slide: cheeks and inboard singles eject, rails and twins never', () => {
    const lo = normalize({
      2: { fixture: 'rail', stores: ['120c'] },
      3: { fixture: 'pylon', stores: ['120c'] },
      4: { fixture: 'rail', stores: ['120c'] },
      7: { fixture: 'twin', stores: ['120c', '120c'] },
      8: { fixture: 'twin', stores: ['120c', '120c'] },
    })
    expect(eject(lo, '120c4')).toBe(true) // cheek LAU-116
    expect(eject(lo, '120c3')).toBe(true) // inboard LAU-115C single
    expect(eject(lo, '120c2')).toBe(false) // wing rail
    expect(eject(lo, '120c7a')).toBe(false) // inboard twin: LAU-127 points
    expect(eject(lo, '120c8b')).toBe(false)
    expect(eject(lo, '120c5')).toBe(false) // unknown station: no slot, no punch
  })
  it('the ten-round fit fires balanced: cheeks, outer pairs alternating, inner pairs alternating', () => {
    const lo = normalize({
      2: { fixture: 'twin', stores: ['120c', '120c'] },
      3: { fixture: 'twin', stores: ['120c', '120c'] },
      4: { fixture: 'rail', stores: ['120c'] },
      6: { fixture: 'rail', stores: ['120c'] },
      7: { fixture: 'twin', stores: ['120c', '120c'] },
      8: { fixture: 'twin', stores: ['120c', '120c'] },
    })
    expect(amraams(lo)).toEqual([
      '120c4',
      '120c6',
      '120c2a',
      '120c8a',
      '120c2b',
      '120c8b',
      '120c3a',
      '120c7a',
      '120c3b',
      '120c7b',
    ])
    expect(missiles_loaded(lo)).toBe(true)
  })
  it('the setup offers the pair outcomes and represents hand-built partials', () => {
    expect(outcomes(2).find((o) => o.id === '120c2' && !o.hidden)).toBeTruthy()
    expect(outcomes(3).find((o) => o.id === '120c2' && !o.hidden)).toBeTruthy()
    expect(outcomes(8).find((o) => o.id === '9m2' && !o.hidden)).toBeTruthy()
    expect(outcome(2, { fixture: 'twin', stores: ['120c', '120c'] })).toBe(
      '120c2'
    )
    expect(outcome(3, { fixture: 'twin', stores: ['120c', ''] })).toBe('120c1')
    expect(outcome(2, { fixture: 'twin', stores: ['9m', ''] })).toBe('twin1')
    expect(outcome(8, { fixture: 'rail', stores: ['9m'] })).toBe('9m')
    expect(outcome(8, { fixture: 'twin', stores: ['9m', '120c'] })).toBe(
      'mixed'
    )
    expect(outcomes(8).find((o) => o.id === 'mixed')?.hidden).toBe(true)
    expect(outcomes(2).find((o) => o.id === 'mixedb')?.hidden).toBe(true)
  })
  it('the inboard pylons trade fuel for magazine; the centreline never carries a missile', () => {
    expect(options(3, 'pylon')).toEqual(['', 'tank', '120c', 'blu111', 'bsu86', 'gbu38', 'gbu12', 'gbu54', 'blu110', 'gbu32', 'gbu16', 'blu117', 'gbu31', 'gbu10', 'agm84d'])
    for (const missile of ['9m', '120c', 'agm84d']) expect(options(5, 'pylon'), missile).not.toContain(missile)
    expect(entries(7, { fixture: 'pylon', stores: ['120c'] })).toEqual([
      'pylon7',
      '120c7',
    ])
    const lo = normalize({ 5: { fixture: 'pylon', stores: ['120c'] } })
    expect(lo['5'].stores).toEqual([''])
  })
  it('arms the fight and falls to the guns-only clamp like any missile', () => {
    const lo = normalize({ 4: { fixture: 'rail', stores: ['120c'] } })
    expect(missiles_loaded(lo)).toBe(true)
    const clamped = strip(lo)
    expect(missiles_loaded(clamped)).toBe(false)
    expect(clamped['4'].fixture).toBe('rail') // the empty ejector stays, like an empty rail
  })
  it('stays out of the 9M firing order and mask entries carry it', () => {
    const lo = normalize({
      1: { fixture: 'rail', stores: ['9m'] },
      4: { fixture: 'rail', stores: ['120c'] },
    })
    expect(rounds(lo).map((r) => r.name)).toEqual(['9m1'])
    expect(entries(4, lo['4'])).toContain('120c4')
  })
})

// The match's weapons class is the ONLY thing multiplayer narrows: the station
// options a player may choose from are the same ones single player offers
// (verified 2026-09-15 against the server's stores_fixtures/stores_option —
// the client never offers a combination the server rejects). What a guns-only
// or Fox 2 match then takes away has to be the same subtraction the server
// makes at Join, or the editor promises rounds the spawn will not carry.
describe('the match weapons class', () => {
  it('leaves an open match untouched', () => {
    expect(granted(PRESETS.fox3, 'open', false)).toEqual(PRESETS.fox3)
  })

  it('takes every missile in a guns match, and no more', () => {
    const lo = granted(TANKED, 'guns', false)
    expect(missiles_loaded(lo)).toBe(false)
    expect(amraams(lo)).toEqual([])
    expect(lo['5']).toEqual({ fixture: 'pylon', stores: ['tank'] }) // the tank is not a weapon
    expect(lo['2'].fixture).toBe(TANKED['2'].fixture) // the fixture survives: an empty rail still weighs and drags
  })

  it('hangs the pod a jet’s gun comes in where the match is of guns alone', () => {
    const bare = normalize({}, 'f35c')
    expect(bare['6']).toEqual({ fixture: '', stores: [] })
    expect(granted(bare, 'guns', false, 'f35c')['6']).toEqual({ fixture: 'gpu8', stores: [] })
    expect(granted(bare, 'fox2', false, 'f35c')['6'].fixture).toBe('')
    expect(granted(normalize({}, 'f35a'), 'guns', false, 'f35a')['6'].fixture).toBe('') // its gun is its own
    expect(outcomes(6, false, 'f35c').map((o) => [o.id, family(o.id), podded(o.id)])).toEqual([['', '', undefined], ['gpu8:', 'guns', 'GPU-8/A · 25mm']])
    expect(podded('constructor:')).toBeUndefined()
  })

  it('takes the radar missiles in a Fox 2 match and leaves the heaters', () => {
    const lo = granted(TANKED, 'fox2', false)
    expect(amraams(lo)).toEqual([])
    expect(missiles_loaded(lo)).toBe(true) // a Fox 2 match is still a missile fight
    expect(rounds(lo).length).toBe(rounds(TANKED).length) // every AIM-9 kept
  })

  // The defect this replaced: the client clamped on the `missiles` boolean,
  // which is true for BOTH fox2 and open, so a Fox 2 match flew AMRAAMs the
  // server had already stripped at Join.
  it('distinguishes Fox 2 from open, which one boolean cannot', () => {
    const armed = normalize({ 4: { fixture: 'rail', stores: ['120c'] } })
    expect(amraams(granted(armed, 'open', false)).length).toBe(1)
    expect(amraams(granted(armed, 'fox2', false)).length).toBe(0)
  })

  it('keeps an unknown class permissive rather than disarming the jet', () => {
    expect(granted(PRESETS.fox3, '', false)).toEqual(PRESETS.fox3)
  })

  it('never writes back the persisted choice', () => {
    const before = structuredClone(PRESETS.fox3)
    granted(PRESETS.fox3, 'guns', false)
    expect(PRESETS.fox3).toEqual(before)
  })
})

// The air-to-ground stores (#20): the BLU-111 on a wing pylon's BRU-32, and
// the clamp that keeps them, and the outboard pylons that carry nothing else,
// off a jet whose mission is not open to them. Mirrors the server's
// stores_option, stores_air and grant (world/games/air/stores.go).
const STRIKE = normalize({
  1: { fixture: 'rail', stores: ['9m'] },
  2: { fixture: 'pylon', stores: ['blu111'] },
  3: { fixture: 'pylon', stores: ['blu111'] },
  5: { fixture: 'pylon', stores: ['tank'] },
  7: { fixture: 'pylon', stores: ['blu111'] },
  8: { fixture: 'pylon', stores: ['blu111'] },
  9: { fixture: 'rail', stores: ['9m'] },
})
describe('air-to-ground stores', () => {
  it('hangs a bomb singly on the pylons of stations 2, 3, 5, 7 and 8, and nowhere else', () => {
    for (const station of [2, 3, 5, 7, 8]) expect(options(station, 'pylon')).toContain('blu111')
    for (const station of [2, 3, 7, 8]) for (const fixture of ['rail', 'twin']) expect(options(station, fixture)).not.toContain('blu111')
    expect(options(4, 'rail')).not.toContain('blu111')
    expect(options(1, 'rail')).not.toContain('blu111')
  })

  it('gives the outboard pylon nothing but air-to-ground stores', () => {
    expect(options(2, 'pylon')).toEqual(['', 'blu111', 'bsu86', 'gbu38', 'gbu12', 'gbu54', 'blu110', 'gbu32', 'gbu16', 'blu117', 'gbu31', 'gbu10', 'agm84d'])
    expect(options(8, 'pylon')).toEqual(['', 'blu111', 'bsu86', 'gbu38', 'gbu12', 'gbu54', 'blu110', 'gbu32', 'gbu16', 'blu117', 'gbu31', 'gbu10', 'agm84d'])
    expect(options(3, 'pylon')).toEqual(['', 'tank', '120c', 'blu111', 'bsu86', 'gbu38', 'gbu12', 'gbu54', 'blu110', 'gbu32', 'gbu16', 'blu117', 'gbu31', 'gbu10', 'agm84d'])
  })

  it('keeps a bomb through normalize, and drops what an outboard pylon cannot carry', () => {
    expect(STRIKE['2']).toEqual({ fixture: 'pylon', stores: ['blu111'] })
    expect(normalize({ 2: { fixture: 'pylon', stores: ['tank'] } })['2']).toEqual({ fixture: 'pylon', stores: [''] })
    expect(normalize({ 5: { fixture: 'pylon', stores: ['gbu38'] } })['5']).toEqual({ fixture: 'pylon', stores: [''] })
  })

  it('names each bomb on its station\'s point, its pylon the hardware', () => {
    expect(entries(2, STRIKE['2'])).toEqual(['pylon2', 'blu1112'])
    expect(entries(7, STRIKE['7'])).toEqual(['pylon7', 'blu1117'])
    expect(hardware('pylon2')).toBe(true)
    expect(hardware('blu1112')).toBe(false)
  })

  it('takes the bombs, and the outboard pylons with them, where air-to-ground is not open', () => {
    const lo = air(STRIKE)
    expect(lo['2']).toEqual({ fixture: '', stores: [] })
    expect(lo['8']).toEqual({ fixture: '', stores: [] })
    expect(lo['3']).toEqual({ fixture: 'pylon', stores: [''] })
    expect(lo['5']).toEqual({ fixture: 'pylon', stores: ['tank'] })
    expect(lo['1']).toEqual({ fixture: 'rail', stores: ['9m'] })
    expect(granted(STRIKE, 'open', false)).toEqual(lo)
  })

  it('keeps them where it is, whatever the weapons class takes of the missiles', () => {
    expect(granted(STRIKE, 'open', true)).toEqual(STRIKE)
    const guns = granted(STRIKE, 'guns', true)
    expect(guns['2'].stores).toEqual(['blu111'])
    expect(guns['1'].stores).toEqual(['']) // the class still takes the missiles
  })

  it('takes a twin rack off its station where air-to-ground is shut, empty or not', () => {
    for (const [fixture, id] of [['bru33', 'blu111'], ['bru55', 'gbu38']]) for (const stores of [[id, id], ['', '']]) {
      const lo = normalize({ 2: { fixture, stores } })
      expect(granted(lo, 'open', true)['2']).toEqual({ fixture, stores })
      expect(granted(lo, 'open', false)['2'], fixture).toEqual({ fixture: '', stores: [] })
    }
  })

  it('calls a HARM by its own name on each jet, and every other store by its one', () => {
    expect([mnemonic('agm88'), mnemonic('agm88', 'f16c52'), mnemonic('agm65e'), mnemonic('agm84d'), mnemonic('blu111', 'f16c52')]).toEqual(['HARM', 'AG88', 'MAV', 'HPD', ORDNANCE.blu111.mnemonic])
  })

  it('has the F/A-18C only carry its HARM, its Maverick and its Harpoon, and the F-16 let its HARM go', () => {
    expect([captive('agm88'), captive('agm65e'), captive('agm84d'), captive('blu111'), captive('gbu38'), captive('9m'), captive('nothing')]).toEqual([true, true, true, false, false, false, false])
    expect([captive('agm88', 'f16c52'), captive('agm88', 'a10c')]).toEqual([false, false]) // the A-10C has no station for one
    expect(captive('agm65d', 'a10c')).toBe(true) // on a launcher that lets go, but no jet launches one yet
  })

  it.each([['lau117', 'agm65e', 'e'], ['lau118', 'agm88', 'f']])('jettisons what the launcher %s holds, or the two together, down to the pylon', (fixture, missile, point) => {
    const lo = normalize({ 2: { fixture, stores: [missile] } })
    expect(jettison(lo, 2, 'stores')['2']).toEqual({ fixture, stores: [''] })
    expect(jettison(lo, 2, 'rack')['2']).toEqual({ fixture: 'pylon', stores: [''] })
    expect(entries(2, lo['2'])).toEqual(['pylon2', `${fixture}2`, `${missile}2${point}`])
    expect(hardware(`${fixture}2`)).toBe(true)
    expect(granted(lo, 'open', false)['2']).toEqual({ fixture: '', stores: [] })
  })

  it('jettisons a Harpoon alone, down to the pylon it hung on', () => {
    const lo = normalize({ 2: { fixture: 'pylon', stores: ['agm84d'] } })
    expect(entries(2, lo['2'])).toEqual(['pylon2', 'agm84d2'])
    expect(hardware('agm84d2')).toBe(false)
    expect(jettison(lo, 2, 'stores')['2']).toEqual({ fixture: 'pylon', stores: [''] })
    expect(granted(lo, 'open', false)['2']?.stores).not.toContain('agm84d')
  })

  it('jettisons a pair off its BRU-33, or the rack with its pair, down to the pylon', () => {
    const pairs = normalize({ 2: { fixture: 'bru33', stores: ['blu111', 'blu111'] } })
    expect(jettison(pairs, 2, 'stores')['2']).toEqual({ fixture: 'bru33', stores: ['', ''] })
    expect(jettison(pairs, 2, 'rack')['2']).toEqual({ fixture: 'pylon', stores: [''] })
    expect(entries(2, pairs['2'])).toEqual(['pylon2', 'bru332', 'blu1112c', 'blu1112d'])
    expect(hardware('bru332')).toBe(true)
  })
  it('carries one targeting pod, at the station just chosen, or the first that asks', () => {
    const pod = { fixture: 'litening', stores: [] }
    const cheek = normalize({ 4: pod }), empty = { fixture: '', stores: [] }
    expect(cheek['4']).toEqual(pod)
    expect(put(cheek, 5, pod)).toMatchObject({ 4: empty, 5: pod })
    expect(put(put(cheek, 5, pod), 4, pod)).toMatchObject({ 4: pod, 5: empty })
    expect(normalize({ 4: pod, 5: pod })).toMatchObject({ 4: pod, 5: empty })
    const pair = { fixture: 'bru33', stores: ['blu111', 'blu111'] }
    expect(put(normalize({ 2: pair }), 8, pair)).toMatchObject({ 2: pair, 8: pair }) // no other fixture is carried once
    expect(normalize({ 6: pod })['6']).toEqual(empty)
  })
  it('names the targeting pod and what holds it as hardware, and leaves both behind the air-to-ground gate', () => {
    const at = (station: number) => normalize({ [station]: { fixture: 'litening', stores: [] } })
    expect(entries(5, at(5)['5'])).toEqual(['centreline5', 'litening5'])
    expect(entries(4, at(4)['4'])).toEqual(['litening-pylon4', 'litening4'])
    expect(['litening5', 'litening-pylon4', 'litening4'].map((name) => hardware(name))).toEqual([true, true, true])
    expect(granted(at(4), 'open', true)['4'].fixture).toBe('litening')
    for (const station of [4, 5]) expect(granted(at(station), 'open', false)[String(station)].fixture, String(station)).not.toBe('litening')
  })
  it('keeps the targeting pod through a stores jettison, and throws it off the centreline with the rack', () => {
    const pod = normalize({ 5: { fixture: 'litening', stores: [] } })
    expect(jettison(pod, 5, 'stores')['5']).toEqual({ fixture: 'litening', stores: [] })
    expect(jettison(pod, 5, 'rack')['5']).toEqual({ fixture: 'pylon', stores: [''] })
  })
  it('empties the one place an entry names, and nothing for a name not there', () => {
    const pairs = normalize({ 2: { fixture: 'bru33', stores: ['blu111', 'blu111'] }, 3: { fixture: 'pylon', stores: ['blu111'] } })
    expect(emptied(pairs, 2, 'blu1112c')['2']).toEqual({ fixture: 'bru33', stores: ['', 'blu111'] })
    expect(emptied(pairs, 2, 'blu1112d')['2']).toEqual({ fixture: 'bru33', stores: ['blu111', ''] })
    expect(emptied(pairs, 3, 'blu1113')['3']).toEqual({ fixture: 'pylon', stores: [''] })
    for (const [station, name] of [[2, 'blu1112'], [2, 'bru332'], [3, 'blu1112c'], [7, 'blu1117'], [12, 'blu1112c']] as const) expect(emptied(pairs, station, name), name).toEqual(pairs)
    expect(pairs['2'].stores).toEqual(['blu111', 'blu111']) // a copy, the loadout given left as it was
  })
  it('keeps a jammed rack jammed, its stores on it, until it leaves with them', () => {
    const load = normalize({ 2: { fixture: 'bru33', stores: ['blu111', 'lau61'] }, 8: { fixture: 'bru33', stores: ['blu111', 'blu111'] } }), stuck = jammed(load, [2])
    expect(stuck['2']).toEqual({ fixture: 'bru33', stores: ['blu111', 'lau61'], jammed: true })
    expect([load['2'].jammed, stuck['8'].jammed]).toEqual([undefined, undefined]) // a copy, and that rack alone
    expect(jammed(stuck, [2])).toBe(stuck) // told again, nothing changes
    expect(jammed(load, [Number.NaN, 40])).toBe(load) // no station of this jet
    expect(normalize(stuck)).toEqual(stuck)
    expect(emptied(stuck, 8, 'blu1118c')['2'].jammed).toBe(true)
    expect(jettison(stuck, 2, 'stores')).toEqual(stuck)
    expect(jettison(stuck, 2, 'rack')['2']).toEqual({ fixture: 'pylon', stores: [''] })
    expect(jettison(stuck, 8, 'stores')['8'].stores).toEqual(['', ''])
  })
  it("tells the station of each rack the core's mask names, and none of a rack that has gone", () => {
    const load = normalize({ 2: { fixture: 'bru33', stores: ['blu111', 'blu111'] }, 8: { fixture: 'bru33', stores: ['blu111', ''] } })
    const rows = ['bru332', 'bru338', 'blu1112c', 'blu1112d', 'blu1118c'].map((name, bit) => ({ ...BOOK.stores[0], name, bit, fixture: bit < 2 }))
    const book = resolve({ stores: rows, points: rows.length, default: [], internal: 4900, empty: 10700 })
    expect(seized(2 ** 1, load, book)).toEqual([8])
    expect(seized(2 ** 0 + 2 ** 1, load, book)).toEqual([2, 8])
    expect(seized(0, load, book)).toEqual([])
    expect(seized(2 ** 0, jettison(load, 2, 'rack'), book)).toEqual([])
  })
  it('gives every aircraft its missiles in order, and one with none of a kind none', () => {
    for (const kind of Object.keys(DATA.aircraft)) {
      expect(Array.isArray(amraams(standard(kind), kind)), kind).toBe(true)
      expect(() => order(standard(kind), kind), kind).not.toThrow()
    }
    expect(amraams(standard('a10c'), 'a10c')).toEqual([])
  })
  it('lets a dispenser go one at a time, keeping it on the jet and counting what is left', () => {
    const load = normalize({ 3: { fixture: 'pylon', stores: ['suu25'] }, 4: { fixture: 'pylon', stores: ['mk82'] } }, 'a10c'), name = carried(3, load['3'], 'a10c')[0].name
    expect(load['3']).toEqual({ fixture: 'pylon', stores: ['suu25'] }) // a full one says nothing of it
    expect(left(load['3'], 0)).toBe(8)
    expect(stocked(3, load['3'], 'a10c')).toEqual(Array(8).fill({ name, store: 'suu25' }))
    let next = load
    for (let gone = 1; gone <= 8; gone++) {
      next = taken(next, 3, name, 'a10c')
      expect(next['3']).toEqual({ fixture: 'pylon', stores: ['suu25'], spent: [gone] })
      expect(stocked(3, next['3'], 'a10c')).toHaveLength(8 - gone)
    }
    expect(taken(next, 3, name, 'a10c')).toEqual(next) // empty, it lets nothing go and stays
    expect(carried(3, next['3'], 'a10c')).toEqual([{ name, store: 'suu25' }])
    expect(load['3'].spent).toBeUndefined() // a copy
    expect(taken(next, 4, 'mk824', 'a10c')).toEqual(emptied(next, 4, 'mk824', 'a10c')) // a bomb goes whole
    expect(taken(next, 4, 'mk824', 'a10c')['3'].spent).toEqual([8])
    expect(jettison(next, 3, 'stores', 'a10c')['3']).toEqual({ fixture: 'pylon', stores: [''] }) // and another hung there is full
  })
  it('takes only a count a dispenser could have let go', () => {
    const slot = (stores: string[], spent: unknown) => normalize({ 3: { fixture: 'pylon', stores, spent } }, 'a10c')['3'].spent
    expect(slot(['suu25'], [3])).toEqual([3])
    expect(slot(['suu25'], [99])).toEqual([8])
    for (const spent of [[0], [-2], [1.5], ['x'], [null], 3, null, {}]) expect(slot(['suu25'], spent), JSON.stringify(spent)).toBeUndefined()
    expect(slot(['mk82'], [3])).toBeUndefined()
  })
  it('fires a rack of two rocket pods side by side, the outboard first, and counts each pod by itself', () => {
    expect(['lau61', 'lau10', 'lau68', 'lau131', 'lau131-apkws', 'hydra70', 'suu25', 'blu111', 'nothing'].map(rockets)).toEqual([19, 4, 7, 7, 7, 0, 0, 0, 0])
    expect(['lau61', 'lau10', 'lau68', 'lau131', 'lau131-apkws', 'hydra70', 'suu25', 'blu111', 'nothing'].map(reach)).toEqual([6000, 8000, 6000, 6000, 6000, 0, 0, 0, 0])
    const load = normalize({ 2: { fixture: 'bru33', stores: ['lau61', 'lau61'] }, 3: { fixture: 'pylon', stores: ['blu111'] } }), slot = load['2']
    const names = (at: typeof slot) => stocked(2, at).map((held) => held.name)
    expect(names(slot).slice(0, 4)).toEqual(['lau612c', 'lau612d', 'lau612c', 'lau612d'])
    expect([names(slot).length, new Set(stocked(2, slot).map((held) => held.store))]).toEqual([38, new Set(['lau61'])])
    const one = taken(load, 2, 'lau612c'), uneven = taken(taken(one, 2, 'lau612c'), 2, 'lau612c')
    expect(names(one['2']).slice(0, 3)).toEqual(['lau612d', 'lau612c', 'lau612d']) // the fuller pod next
    expect(names(uneven['2']).slice(0, 4)).toEqual(['lau612d', 'lau612d', 'lau612d', 'lau612c'])
    expect(uneven['2']).toEqual({ fixture: 'bru33', stores: ['lau61', 'lau61'], spent: [3, 0] })
    expect([place_of(2, slot, 'lau612c'), place_of(2, slot, 'lau612d'), place_of(2, slot, 'blu1112c'), place_of(3, load['3'], 'blu1113')]).toEqual([0, 1, -1, 0])
  })
  it('tells the core what each pod has let go by the point it hangs on, as the fitting does', () => {
    const book = { aircraft: 'fa18c', points: 4, stores: [{ name: 'lau612c', bit: 1 }, { name: 'lau612d', bit: 3 }], index: new Map([['lau612c', 0], ['lau612d', 1]]) } as unknown as Parameters<typeof spent>[1]
    const load = normalize({ 2: { fixture: 'bru33', stores: ['lau61', 'lau61'], spent: [3, 1] } })
    expect(spent(load, book)).toEqual([0, 3, 0, 1])
    expect(spent(normalize({ 2: { fixture: 'bru33', stores: ['lau61', 'lau61'] } }), book)).toEqual([0, 0, 0, 0])
    expect(spent(normalize({ 2: { fixture: 'bru33', stores: ['lau61', 'lau61'], spent: [0, 4] } }), book)).toEqual([0, 0, 0, 4])
  })
  it('jettisons a bomb as a store, and never its pylon', () => {
    expect(jettison(STRIKE, 2, 'stores')['2']).toEqual({ fixture: 'pylon', stores: [''] })
    expect(jettison(STRIKE, 8, 'rack')['8']).toEqual({ fixture: 'pylon', stores: [''] })
  })

  it('names the BLU-111 82LD on the stores page and BLU-111 · 500lb in the setup, a low-drag bomb with no retarding tail and 89 kg of explosive, 0.273 m across', () => {
    expect(ORDNANCE.blu111).toEqual({ mnemonic: '82LD', retard: false, charge: 89, diameter: 0.273, name: 'BLU-111', pounds: 500 })
  })

  it('names the GBU-38 J-82 on the stores page and GBU-38 · 500lb GPS in the setup, the BLU-111 guided by GPS', () => {
    expect(ORDNANCE.gbu38).toEqual({ ...ORDNANCE.blu111, mnemonic: 'J-82', name: 'GBU-38', guidance: 'gps' })
  })

  it('names the GBU-12 82LG on the stores page and GBU-12 · 500lb laser in the setup, the BLU-111 guided by laser', () => {
    expect(ORDNANCE.gbu12).toEqual({ ...ORDNANCE.blu111, mnemonic: '82LG', name: 'GBU-12', guidance: 'laser' })
  })

  it('names the GBU-54 J82L on the stores page and GBU-54 · 500lb laser and GPS in the setup, the BLU-111 guided by both', () => {
    expect(ORDNANCE.gbu54).toEqual({ ...ORDNANCE.blu111, mnemonic: 'J82L', name: 'GBU-54', guidance: 'dual' })
  })

  it('names the GBU-16 83LG and the GBU-10 84LG, the BLU-110 and BLU-117 guided by laser', () => {
    expect(ORDNANCE.gbu16).toEqual({ ...ORDNANCE.blu110, mnemonic: '83LG', name: 'GBU-16', guidance: 'laser' })
    expect(ORDNANCE.gbu10).toEqual({ ...ORDNANCE.blu117, mnemonic: '84LG', name: 'GBU-10', guidance: 'laser' })
  })

  it('names the GBU-32 J-83 and the GBU-31 J-84, the BLU-110 and BLU-117 guided by GPS', () => {
    expect(ORDNANCE.gbu32).toEqual({ ...ORDNANCE.blu110, mnemonic: 'J-83', name: 'GBU-32', guidance: 'gps' })
    expect(ORDNANCE.gbu31).toEqual({ ...ORDNANCE.blu117, mnemonic: 'J-84', name: 'GBU-31', guidance: 'gps' })
  })
  // The braces close on the bomb the flight model flies: one size for it in
  // the game (world/games/air/aircraft/fa18c/fa18c.go, its Radius).
  it('gives the BLU-111 the flight catalogue diameter', () => {
    const source = readFileSync(fileURLToPath(new URL('../../../../../world/games/air/aircraft/fa18c/fa18c.go', import.meta.url)), 'utf8')
    const radius = Number(/\{Name: "blu111",.*?Radius: ([0-9.]+)/.exec(source)?.[1])
    expect(ORDNANCE.blu111.diameter).toBeCloseTo(2 * radius, 2)
  })
})

describe('heaters', () => {
  it('leaves fixtures, tanks and AIM-9s and removes only the AIM-120', () => {
    const lo = heaters(
      normalize({
        1: { fixture: 'rail', stores: ['9m'] },
        4: { fixture: 'rail', stores: ['120c'] },
        5: { fixture: 'pylon', stores: ['tank'] },
        8: { fixture: 'twin', stores: ['9m', '120c'] },
      })
    )
    expect(lo['1'].stores).toEqual(['9m'])
    expect(lo['4']).toEqual({ fixture: 'rail', stores: [''] })
    expect(lo['5'].stores).toEqual(['tank'])
    expect(lo['8'].stores).toEqual(['9m', ''])
  })
})

// The clamp only matters if the engine and the join actually route through it.
// These read the source because neither the engine module nor a WebTransport
// dial can be instantiated here, and a clamp nothing calls is worse than none.
describe('the flown loadout is wired to the class', () => {
  const engine = readFileSync(
    fileURLToPath(new URL('./engine.ts', import.meta.url)),
    'utf8'
  )
  const net = readFileSync(
    fileURLToPath(new URL('./net.ts', import.meta.url)),
    'utf8'
  )

  it('clamps the flown loadout through granted(), not a local rule', () => {
    expect(engine).toContain('stores_granted(stores_normalize(requested||cfg.stores,kind), weapons_class(), ground_rule, kind)')
    expect(engine).not.toContain('missiles_rule')
  })

  // Single player's class is its joust's engagement, both jets held to it
  // (#358): a developer's &stores fit alone is flown whole, and free flight.
  it("holds the player's loadout to the match's rule or the joust's engagement", () => {
    const held = (match: boolean, config: object, fitted = false) =>
      new Function('weapons_of', 'MULTIPLAYER', 'cfg', 'fitted', 'weapons_rule', `${/\nfunction weapons_class\(\)\{[^\n]*/.exec(engine)![0]}\nreturn weapons_class();`)(weapons_of, match, config, fitted, 'rule')
    expect(['guns', 'merge', 'bvr'].map((duel) => held(false, { task: 'joust', duel }))).toEqual(['guns', 'fox2', 'open'])
    expect(held(false, { task: 'free', duel: 'guns' })).toBe('open')
    expect(held(false, { task: 'joust', duel: 'merge' }, true)).toBe('open')
    expect(held(true, { task: 'joust', duel: 'merge' })).toBe('rule')
    expect(engine).toMatch(/fitted=!!pick; if\(pick\)\{ cfg\.stores=pick;/) // afresh each mission
  })

  it('permits an editor the loadouts a fight of its weapons flies whole (#358)', () => {
    const flown = (lo: Loadout, kind?: string) => ['guns', 'fox2', 'open'].filter((weapons) => permitted(lo, weapons, kind))
    expect([flown(PRESETS.gun), flown(PRESETS.fox2), flown(PRESETS.fox3)]).toEqual([['guns', 'fox2', 'open'], ['fox2', 'open'], ['open']])
    expect(flown(TANKED)).toEqual(['open'])
    expect([flown(PRESETS.strike), permitted(PRESETS.strike, 'open', undefined, false), permitted(PRESETS.fox3, 'open', undefined, false)]).toEqual([['fox2', 'open'], false, true]) // bombs only where air-to-ground is open
    for (const kind of ['f22', 'su57', 'j15t', 'f35a', 'rafale'])
      expect(['guns', 'fox2', 'open'].map((weapons) => flown(bots(weapons, kind), kind)[0]), kind).toEqual(['guns', 'fox2', 'open']) // each engagement's own fit is allowed in it, and in none below it
  })

  // A match's server grants every spawn from the join's request, so the
  // engine flies that request, a developer's &stores fit included, and not
  // the menu's loadout, which a developer's fit or a change made in the
  // match's own menu leaves behind (#599).
  it("flies a match's join request, and single player's own loadout", () => {
    const line = /\nconst requested=[^\n]*/.exec(engine)![0]
    const fly = (join: object | null, stores: object) =>
      new Function(
        'join',
        'stores_normalize',
        'stores_granted',
        `const own_aircraft=()=>'fa18c', MULTIPLAYER=!!join, cfg={ stores:${JSON.stringify(stores)} }, weapons_class=()=>'open', ground_rule=true;
         ${line}
         ${/\nfunction loadout\(\)\{[^\n]*/.exec(engine)![0]}
         return loadout();`
      )(join, normalize, granted)
    develop(true)
    const strike = developer('?stores=strike')!
    expect(fly({ stores: strike }, PRESETS.fox2)).toEqual(strike)
    expect(fly({ stores: {} }, PRESETS.fox2)).toEqual(PRESETS.fox2) // nothing asked: the menu's, as the join sent it
    expect(fly(null, strike)).toEqual(strike)
    expect(engine).toMatch(/\{ const pick=MULTIPLAYER\?null:stores_developer\(undefined,own_aircraft\(\)\);/) // the engine's own hook is single player's alone
  })

  it('opens the flown loadout to air-to-ground in a developer\'s single player or a match whose welcome opens it (#20)', () => {
    expect(engine).toMatch(/\nlet ground_rule=STRIKE;/)
    expect(engine).toMatch(/\t\tground_rule=rules\.ground===true;[^\n]*\n\t\tassign_loadout\(ownship, loadout\(\)\);/)
  })

  it('hangs four BLU-111s on the wing pylons for a developer\'s &stores=strike, every one legal', () => {
    develop(true)
    const strike = developer('?stores=strike')!
    expect(strike).toEqual(PRESETS.strike)
    for (const station of ['2', '3', '7', '8']) expect(strike[station]).toEqual({ fixture: 'pylon', stores: ['blu111'] })
    expect(strike['1'].stores).toEqual(['9m'])
  })

  it('hangs the JDAMs on the wing pylons for a developer\'s &stores=guided, GBU-38s outboard and GBU-32s inboard', () => {
    develop(true)
    const guided = developer('?stores=guided')!
    expect(['2', '3', '7', '8'].map((station) => guided[station])).toEqual(['gbu38', 'gbu32', 'gbu32', 'gbu38'].map((store) => ({ fixture: 'pylon', stores: [store] })))
  })

  it("names a developer's fit only with Development features on, a preset or one of the fits, and nothing else", () => {
    expect(developer('?stores=strike')).toBeNull()
    expect(developer('?developer=1&stores=strike')).toBeNull()
    develop(true)
    expect(developer('?stores=fox3')).toEqual(PRESETS.fox3)
    expect(developer('?stores=right')!['7'].stores).toEqual(['tank'])
    expect(stocked(8, developer('?stores=rockets')!['8'])).toHaveLength(38)
    for (const station of ['2', '3', '7', '8']) expect(developer('?stores=smart')![station]).toEqual({ fixture: 'bru55', stores: ['gbu38', 'gbu38'] })
    for (const [fit, station] of [['cheek', '4'], ['centreline', '5']]) expect(developer(`?stores=${fit}`)![station].fixture, fit).toBe('litening')
    expect(developer('?stores=constructor')).toBeNull()
    expect(developer('')).toBeNull()
  })

  it('reads the class from the welcome, with the old boolean as a fallback', () => {
    expect(engine).toMatch(/weapons_rule=\(rules\.weapons==="guns"/)
    expect(engine).toMatch(/rules\.missiles===true\?"open":"guns"/)
  })

  it('sends the fuel request and the dispenser split inside the stores map', () => {
    expect(net).toContain('stores: request(join.stores, join.fuel, join.chaff)')
  })
})

// A round whose motor catches fire on the rail goes first in its jet's launch
// order, so the trigger fires it off; the server and the battle core keep the
// same order (world/games/air/stores.go firing).
describe('launch order', () => {
  const has = (m: number, name: string) =>
    Math.floor(m / 2 ** BOOK.stores[BOOK.index.get(name)!].bit) % 2 === 1

  it('promotes a round to the head of those still carried', () => {
    const list = ['9m9', '9m1', '9m8a', '9m2a']
    expect(promote(list, 0, '9m2a')).toEqual(['9m2a', '9m9', '9m1', '9m8a'])
    expect(promote(list, 1, '9m8a')).toEqual(['9m9', '9m8a', '9m1', '9m2a'])
    expect(promote(list, 2, '9m9')).toBe(list) // already fired
    expect(promote(list, 0, '120c4')).toBe(list) // never carried
    expect(list).toEqual(['9m9', '9m1', '9m8a', '9m2a'])
  })

  it('clears the attach mask in the launch order', () => {
    const lo = normalize({
      1: { fixture: 'rail', stores: ['9m'] },
      2: { fixture: 'rail', stores: ['9m'] },
      8: { fixture: 'rail', stores: ['9m'] },
      9: { fixture: 'rail', stores: ['9m'] },
    })
    const jumped = {
      heaters: promote(order(lo).heaters, 0, '9m2a'),
      amraams: [],
    }
    const one = mask(lo, 1, BOOK, 0, jumped)
    expect(has(one, '9m2a')).toBe(false)
    expect(has(one, '9m9')).toBe(true)
    expect(has(mask(lo, 1, BOOK), '9m9')).toBe(false) // no order given: the SMS order
  })

  it('fires the burning round next and forgets its fire once it has gone', () => {
    const st: Rails = { loadout: PRESETS.fox2 }
    const heaters = sequence(st).heaters
    st.msl = heaters.length - 1 // one away
    const name = heaters[heaters.length - 1]
    const before = revised()
    ignite(st, name)
    expect(revised()).toBeGreaterThan(before)
    const now = sequence(st).heaters
    expect(now[0]).toBe(heaters[0]) // the round already fired keeps its place
    expect(now[departed(now, st.msl)]).toBe(name)
    expect(burning(st)).toEqual([name])
    st.msl -= 1 // the trigger: it leaves
    expect(burning(st)).toEqual([])
    expect(st.cooking?.size).toBe(0)
    ignite(st, heaters[0]) // a round already away cannot catch fire
    expect(sequence(st).heaters).toEqual(now)
  })

  it('keeps a burning rocket pod alight while the jet carries it, and moves no missile for it', () => {
    const st: Rails = { loadout: normalize({ 1: { fixture: 'rail', stores: ['9m'] }, 2: { fixture: 'bru33', stores: ['lau61', 'lau61'] }, 9: { fixture: 'rail', stores: ['9m'] } }) }
    const before = sequence(st), alight = carried(2, st.loadout!['2'])[1].name
    adopt(st, [alight])
    expect(burning(st)).toEqual([alight])
    expect(sequence(st)).toBe(before)
    st.loadout = jettison(st.loadout!, 2, 'rack')
    expect(burning(st)).toEqual([])
  })

  it('promotes a burning AMRAAM in its own magazine', () => {
    const st: Rails = { loadout: PRESETS.fox3 }
    const amraams = sequence(st).amraams
    const last = amraams[amraams.length - 1]
    ignite(st, last)
    expect(sequence(st).amraams[0]).toBe(last)
    expect(sequence(st).heaters).toEqual(order(PRESETS.fox3).heaters)
  })

  it('adopts the battle core mask, promoting only what newly caught fire', () => {
    const st: Rails = { loadout: PRESETS.fox2 }
    const heaters = sequence(st).heaters
    const a = heaters[2]
    const b = heaters[4]
    const bit = (name: string) => BOOK.stores[BOOK.index.get(name)!].bit
    const bits = 2 ** bit(a) + 2 ** bit(b)
    expect(masked(bits, PRESETS.fox2, BOOK).sort()).toEqual([a, b].sort())
    expect(masked(0, PRESETS.fox2, BOOK)).toEqual([])
    adopt(st, [a])
    adopt(st, [b, a]) // the core lists by catalog bit, not by when each caught fire
    expect(sequence(st).heaters.slice(0, 2)).toEqual([b, a])
    const settled = revised()
    adopt(st, [b, a]) // every frame reports the same fires: nothing moves
    expect(revised()).toBe(settled)
    expect(sequence(st).heaters.slice(0, 2)).toEqual([b, a])
    adopt(st, [b]) // a went out: its place is kept, the fire is not
    expect(burning(st)).toEqual([b])
    rearm(st)
    expect(sequence(st).heaters).toEqual(heaters)
    expect(burning(st)).toEqual([])
  })

  it('keeps the order through a jettison, and restarts it on a new grant', () => {
    const lo = normalize({
      1: { fixture: 'rail', stores: ['9m'] },
      2: { fixture: 'rail', stores: ['9m'] },
      8: { fixture: 'rail', stores: ['9m'] },
      9: { fixture: 'rail', stores: ['9m'] },
    })
    const st: Rails = { loadout: lo, msl: 4 }
    ignite(st, '9m2a')
    const before = sequence(st)
    const fires = st.cooking
    st.loadout = jettison(lo, 8, 'stores')
    retain(st, before, fires)
    expect(sequence(st).heaters).toEqual(['9m2a', '9m9', '9m1'])
    expect(st.cooking?.has('9m2a')).toBe(true)
    expect(kept(before, PRESETS.fox3)).toEqual(order(PRESETS.fox3))
  })
})

// The missiles as the counters, the recording and the weapon view write them.
describe('the names of the missiles', () => {
  const open = setup('rafale').presets.fox3
  it('are each by the entry it left from', () => {
    expect(missile(open, 'radar', 'meteor5', 'rafale')).toEqual({ name: 'Meteor', label: 'METEOR' })
    expect(missile(open, 'radar', 'mica-radar12', 'rafale').name).toBe('MICA RF')
    expect(missile(open, 'heater', 'mica-infrared14', 'rafale').name).toBe('MICA IR')
    expect(missile(PRESETS.fox3, 'radar', '120c4')).toEqual({ name: 'AIM-120C', label: '120C' })
    expect([missile(setup('j15t').presets.fox3, 'heater', undefined, 'j15t').name, missile(setup('j15t').presets.fox3, 'radar', undefined, 'j15t').name]).toEqual(['PL-10', 'PL-15'])
    expect(['PL-10', 'PL-15'].map(guidance)).toEqual(['heater', 'radar'])
    expect(['f22', 'f35a', 'f35b', 'f35c'].map((kind) => missile(setup(kind).presets.fox2, 'heater', undefined, kind).name)).toEqual(Array(4).fill('AIM-9X'))
    expect(guidance('AIM-9X')).toBe('heater')
  })
  it('are the first of the class carried where the entry is not known, and the F/A-18C\'s where none is', () => {
    expect(missile(open, 'radar', undefined, 'rafale').name).toBe('Meteor')
    expect(missile({}, 'radar', undefined, 'rafale').name).toBe('AIM-120C')
    expect(missile({}, 'heater').name).toBe('AIM-9M')
  })
  it('give the class back from a recording, an old one\'s too', () => {
    expect(['AIM-120C', 'Meteor', 'MICA RF'].map(guidance)).toEqual(['radar', 'radar', 'radar'])
    expect(['AIM-9M', 'MICA IR'].map(guidance)).toEqual(['heater', 'heater'])
    expect(['GBU-12', '', undefined].map(guidance)).toEqual([undefined, undefined, undefined])
  })
  // A missile without a name of its own is written as the F/A-18C's, and a replay
  // then flies that: the ships' missiles hang on no jet, so nothing else asks for
  // theirs. The AGM-88 and the Kh-58 fly and are recorded as bombs.
  it("names every missile the game flies, the ships' own too, and gives each back", () => {
    for (const [id, record] of Object.entries(RECORDS)) {
      if (id === 'agm88' || id === 'kh58') continue
      const { name } = written(id)
      expect(identity(name), id).toBe(id)
      expect(guidance(name), id).toBe(record.radar ? 'radar' : 'heater')
    }
    expect(written('rim162')).toEqual({ name: 'RIM-162', label: 'ESSM' })
    expect(written('rim116')).toEqual({ name: 'RIM-116', label: 'RAM' })
  })
  it('count each kind aboard, and tell which leaves next', () => {
    const list = order(open, 'rafale').amraams
    const told = (left: number) => magazine(open, 'radar', list, left, 'rafale').map((row) => [row.label, row.count, row.next])
    expect(told(4)).toEqual([['METEOR', 2, true], ['MICA RF', 2, false]])
    expect(told(2)).toEqual([['METEOR', 0, false], ['MICA RF', 2, true]])
    expect(told(0)).toEqual([['METEOR', 0, false], ['MICA RF', 0, true]]) // the last gone still named
    expect(magazine(open, 'radar', list, 0, 'rafale')).toBe(magazine(open, 'radar', list, 0, 'rafale')) // remembered
  })
  it('take the jet\'s own count for one kind alone, or none', () => {
    const list = order(PRESETS.fox2).heaters
    expect(magazine(PRESETS.fox2, 'heater', list, 3)).toEqual([{ name: 'AIM-9M', label: '9M', count: 3, next: true }])
    expect(magazine({}, 'radar', [], 2)).toEqual([{ name: 'AIM-120C', label: '120C', count: 2, next: true }])
    expect(magazine({}, 'heater', [])).toEqual([{ name: 'AIM-9M', label: '9M', count: 0, next: true }])
    expect(magazine({}, 'heater', [], 0, 'j15t')).toEqual([{ name: 'PL-10', label: 'PL-10', count: 0, next: true }]) // by the aircraft's own missile
    for (const kind of ['f35a', 'f35b', 'f35c']) expect(magazine({}, 'heater', [], 0, kind)).toEqual([{ name: 'AIM-9X', label: '9X', count: 0, next: true }]) // its standard loadout has none: the one its pylons take
  })
})

// The Rafale's strike stores, with the jet's own stations.
describe('the strike stores of a Rafale', () => {
  const shown = (station: number, ground: boolean) => outcomes(station, ground, 'rafale').filter((o) => !o.hidden).map((o) => o.id)
  it('are offered where the match grants them alone, three bombs at a time', () => {
    expect(shown(3, true)).toEqual(['', 'rail:', 'rail:mica-infrared', 'rail:mica-radar', 'at730:hammer+hammer+hammer'])
    expect(shown(3, false)).toEqual(['', 'rail:', 'rail:mica-infrared', 'rail:mica-radar'])
    expect([shown(4, true), shown(4, false)]).toEqual([['', 'pylon:', 'pylon:tank', 'pylon:scalp'], ['', 'pylon:', 'pylon:tank']])
  })
  it('leave the pylon when the rack is thrown off, and nothing where air-to-ground is not granted', () => {
    const lo = normalize({ 3: { fixture: 'at730', stores: ['hammer', 'hammer', 'hammer'] } }, 'rafale')
    expect(entries(3, lo['3'], 'rafale')).toEqual(['pylon-small3', 'at7303', 'hammer3a', 'hammer3b', 'hammer3c'])
    expect(jettison(lo, 3, 'rack', 'rafale')['3']).toEqual({ fixture: 'pylon', stores: [] })
    expect(granted(lo, 'open', false, 'rafale')['3']).toEqual({ fixture: '', stores: [] })
  })
})
