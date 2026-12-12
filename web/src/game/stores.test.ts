// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import {
  FUEL,
  LIMITS,
  RELEASE,
  PRESETS,
  amraams,
  chosen,
  asymmetry,
  eject,
  entries,
  granted,
  heaters,
  jettison,
  mask,
  matches,
  migrate,
  missiles_loaded,
  normalize,
  options,
  outcome,
  outcomes,
  points,
  request,
  rounds,
  strip,
  weight,
  order,
  promote,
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
  type Rails,
} from './stores'

// A catalog mirroring the core's fa18c table (order matters: tips first).
const FITMENTS: Fitment[] = [
  { name: 'tip1', station: 1, mass: 86, area: 0.05, fuel: 0, lateral: -5.94 },
  { name: 'tip9', station: 9, mass: 86, area: 0.05, fuel: 0, lateral: 5.94 },
  { name: 'rail2', station: 2, mass: 179, area: 0.04, fuel: 0, lateral: -3.35 },
  { name: 'twin2', station: 2, mass: 290, area: 0.06, fuel: 0, lateral: -3.35 },
  { name: '9m2', station: 2, mass: 86, area: 0.05, fuel: 0, lateral: -3.5 },
  { name: '9m2a', station: 2, mass: 86, area: 0.05, fuel: 0, lateral: -3.5 },
  { name: '9m2b', station: 2, mass: 86, area: 0.05, fuel: 0, lateral: -3.2 },
  { name: 'rail8', station: 8, mass: 179, area: 0.04, fuel: 0, lateral: 3.35 },
  { name: 'twin8', station: 8, mass: 290, area: 0.06, fuel: 0, lateral: 3.35 },
  { name: '9m8', station: 8, mass: 86, area: 0.05, fuel: 0, lateral: 3.5 },
  { name: '9m8a', station: 8, mass: 86, area: 0.05, fuel: 0, lateral: 3.5 },
  { name: '9m8b', station: 8, mass: 86, area: 0.05, fuel: 0, lateral: 3.2 },
  {
    name: 'pylon3',
    station: 3,
    mass: 136,
    area: 0.03,
    fuel: 0,
    lateral: -2.24,
  },
  {
    name: 'tank3',
    station: 3,
    mass: 158,
    area: 0.07,
    fuel: 1010,
    lateral: -2.24,
  },
  { name: 'pylon7', station: 7, mass: 136, area: 0.03, fuel: 0, lateral: 2.24 },
  {
    name: 'tank7',
    station: 7,
    mass: 158,
    area: 0.07,
    fuel: 1010,
    lateral: 2.24,
  },
  { name: 'pylon5', station: 5, mass: 120, area: 0.03, fuel: 0, lateral: 0 },
  { name: 'tank5', station: 5, mass: 158, area: 0.07, fuel: 1010, lateral: 0 },
  { name: 'rail4', station: 4, mass: 31, area: 0.01, fuel: 0, lateral: -0.55 },
  { name: '120c4', station: 4, mass: 156, area: 0.04, fuel: 0, lateral: -0.55 },
  { name: 'rail6', station: 6, mass: 31, area: 0.01, fuel: 0, lateral: 0.55 },
  { name: '120c6', station: 6, mass: 156, area: 0.04, fuel: 0, lateral: 0.55 },
  { name: '120c2', station: 2, mass: 156, area: 0.05, fuel: 0, lateral: -3.35 },
  { name: '120c8', station: 8, mass: 156, area: 0.05, fuel: 0, lateral: 3.35 },
  { name: '120c3', station: 3, mass: 156, area: 0.05, fuel: 0, lateral: -2.24 },
  { name: '120c7', station: 7, mass: 156, area: 0.05, fuel: 0, lateral: 2.24 },
  { name: 'twin3', station: 3, mass: 290, area: 0.06, fuel: 0, lateral: -2.24 },
  { name: 'twin7', station: 7, mass: 290, area: 0.06, fuel: 0, lateral: 2.24 },
  { name: '120c2a', station: 2, mass: 156, area: 0.05, fuel: 0, lateral: -3.5 },
  { name: '120c2b', station: 2, mass: 156, area: 0.05, fuel: 0, lateral: -3.2 },
  { name: '120c8a', station: 8, mass: 156, area: 0.05, fuel: 0, lateral: 3.5 },
  { name: '120c8b', station: 8, mass: 156, area: 0.05, fuel: 0, lateral: 3.2 },
  {
    name: '120c3a',
    station: 3,
    mass: 156,
    area: 0.05,
    fuel: 0,
    lateral: -2.39,
  },
  {
    name: '120c3b',
    station: 3,
    mass: 156,
    area: 0.05,
    fuel: 0,
    lateral: -2.09,
  },
  { name: '120c7a', station: 7, mass: 156, area: 0.05, fuel: 0, lateral: 2.39 },
  { name: '120c7b', station: 7, mass: 156, area: 0.05, fuel: 0, lateral: 2.09 },
  { name: '9m3', station: 3, mass: 86, area: 0.05, fuel: 0, lateral: -2.39 },
  { name: '9m3a', station: 3, mass: 86, area: 0.05, fuel: 0, lateral: -2.39 },
  { name: '9m3b', station: 3, mass: 86, area: 0.05, fuel: 0, lateral: -2.09 },
  { name: '9m7', station: 7, mass: 86, area: 0.05, fuel: 0, lateral: 2.39 },
  { name: '9m7a', station: 7, mass: 86, area: 0.05, fuel: 0, lateral: 2.39 },
  { name: '9m7b', station: 7, mass: 86, area: 0.05, fuel: 0, lateral: 2.09 },
  { name: 'shoulder2', station: 2, mass: 41, area: 0.01, fuel: 0, lateral: -3.2 },
  { name: 'shoulder8', station: 8, mass: 41, area: 0.01, fuel: 0, lateral: 3.2 },
  { name: 'shoulder3', station: 3, mass: 41, area: 0.01, fuel: 0, lateral: -2.09 },
  { name: 'shoulder7', station: 7, mass: 41, area: 0.01, fuel: 0, lateral: 2.09 },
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
  stores: FITMENTS,
  default: 0b11,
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
  it('fox2 is six rounds: tips plus four wing singles', () => {
    expect(rounds(PRESETS.fox2).map((r) => r.name)).toEqual([
      'tip9',
      'tip1',
      '9m8',
      '9m2',
      '9m7',
      '9m3',
    ])
  })
  it('fox3 is tip heaters and ten AMRAAMs, the cheeks and four twins, with no tank (#234)', () => {
    expect(PRESETS.fox3['5']).toEqual({ fixture: '', stores: [] }) // the centreline bare: no tank
    for (const station of ['2', '3', '7', '8'])
      expect(PRESETS.fox3[station]).toEqual({ fixture: 'twin', stores: ['120c', '120c'] })
    expect(rounds(PRESETS.fox3).map((r) => r.name)).toEqual(['tip9', 'tip1'])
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
  it('chosen needs the preset fuel, and the split left to the fight, as well as the fit (#221)', () => {
    for (const [name, fuel] of Object.entries(FUEL)) {
      expect(chosen(PRESETS[name], fuel)).toBe(name)
      expect(chosen(PRESETS[name], fuel, null)).toBe(name) // as a preset stores it, a key the save keeps
      expect(chosen(PRESETS[name], fuel - 500)).toBe('')
      expect(chosen(PRESETS[name], fuel, 36)).toBe('') // the slider moved: a split of the pilot's own
      expect(chosen(PRESETS[name], fuel, 0)).toBe('')
    }
    const custom = structuredClone(PRESETS.fox2)
    custom['2'].stores[0] = ''
    expect(chosen(custom, FUEL.fox2)).toBe('')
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
  it('wires the dispenser split from the dialog to the join and each start\u2019s kept loadout', () => {
    const read = (path: string) => readFileSync(fileURLToPath(new URL(path, import.meta.url)), 'utf8')
    const setup = read('../components/MissionSetup.tsx'), lobby = read('../components/Multiplayer.tsx'), parts = read('../components/menu-parts.tsx')
    expect(setup.match(/chaff=\{config\.chaff\}/g)).toHaveLength(2) // the one armament editor (Armed, for every start) and the lobby
    expect(setup).toMatch(/onChaff=\{\(chaff\) => onChange\(\{ \.\.\.config, chaff \}\)\}/)
    // A start never armed takes its preset's split as null, the fight's own (#221, #293): JSON drops an undefined key, and the save would keep the number before it.
    expect(read('../lib/config.ts')).toMatch(/\?\? \{ stores: PRESETS\[FRESH\[start\]\], fuel: FUEL\[FRESH\[start\]\], chaff: null \}/)
    // The slider shows what the jet loads in this fight (#221): his own split
    // where chaff is carried, the fight's where he set none, and none,
    // unmovable, where nothing radar-guided flies.
    expect(setup).toMatch(/<SplitRow\s+left=\{<Trans>Chaff<\/Trans>\}\s+right=\{<Trans>Flares<\/Trans>\}\s+value=\{countermeasures\.split\(chaff \?\? undefined, fight\)\.chaff\}\s+total=\{countermeasures\.CARTRIDGES\}\s+tight\s+disabled=\{fight\.chaff\.count === 0\}/)
    expect(setup).toMatch(/fight=\{solo\(config\)\}/)
    expect(setup).toMatch(/loadout=\{\(fight\) => \(\s*<Armed[^]*?fight=\{rival\(fight\)\}/) // the match the dialog opens on
    expect(setup).toMatch(/fight\.mode === 'joust' && rules\.start === 'bvr'/) // a start counts in a joust alone, as the server's
    expect(lobby).toMatch(/parameters: target\?\.parameters,\s*mode: target\?\.mode,/)
    expect(lobby).toMatch(/parameters: \{ weapons, \.\.\.\(mode === 'joust' \? \{ start \} : \{\}\) \},\s*mode,/)
    expect(lobby).toMatch(/const request = \{ \.\.\.params, stores, fuel, chaff \}/)
    // The thumb divides the whole: the track left of it is the left load, so the
    // slider's value is that load and the right one is the remainder.
    expect(parts).toMatch(/value=\{\[value\]\}\s+min=\{0\}\s+max=\{total\}/)
    expect(parts).toMatch(/\{count\(value\)\}[\s\S]*\{count\(total - value\)\}/)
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
      'tip9',
      'tip1',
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
    expect(rounds(lo).map((r) => r.name)).toEqual(['tip9', '9m2a', '9m2b'])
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

describe('jettison', () => {
  it('stores drop empties the mounts and keeps the fixture', () => {
    const lo = jettison(TANKED, 5, 'stores')
    expect(lo['5']).toEqual({ fixture: 'pylon', stores: [''] })
    expect(lo['2']).toEqual(TANKED['2']) // untouched stations survive verbatim
  })
  it('rack drop clears the fixture with everything on it', () => {
    const lo = jettison(TANKED, 2, 'rack')
    expect(lo['2']).toEqual({ fixture: '', stores: [] })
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
    // f64 division, not int32 bitwise — the inboard heater bits sit past 31
    const has = (m: number, name: string) =>
      Math.floor(m / 2 ** BOOK.index.get(name)!) % 2 === 1
    const full = mask(PRESETS.fox2, 0, BOOK)
    expect(has(full, 'tip9')).toBe(true)
    const one = mask(PRESETS.fox2, 1, BOOK) // tip9 departs first
    expect(has(one, 'tip9')).toBe(false)
    expect(has(one, 'tip1')).toBe(true)
    const spent = mask(PRESETS.fox2, 6, BOOK)
    for (const name of ['tip1', 'tip9', '9m2', '9m8', '9m3', '9m7'])
      expect(has(spent, name)).toBe(false)
    expect(has(spent, 'rail2')).toBe(true) // empty rails stay, with their drag
    expect(has(spent, 'pylon3')).toBe(true)
    for (const name of ['shoulder2', 'shoulder3', 'shoulder7', 'shoulder8'])
      expect(has(spent, name)).toBe(true)
  })
  it('keeps tanks and fixtures regardless of fired count', () => {
    const has = (m: number, name: string) =>
      Math.floor(m / 2 ** BOOK.index.get(name)!) % 2 === 1
    const bits = mask(TANKED, 2, BOOK)
    expect(has(bits, 'tank5')).toBe(true)
    expect(has(bits, 'pylon5')).toBe(true)
  })
  it('carries the ten-round fit past bit 31 and sheds fired AMRAAMs in their own order', () => {
    // f64 division, not int32 bitwise — the pair entries sit on bits 32..35
    const has = (m: number, name: string) =>
      Math.floor(m / 2 ** BOOK.index.get(name)!) % 2 === 1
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
    expect(full).toBeGreaterThan(2 ** 32) // the catalog outgrew uint32 — the chain is 64-bit/f64 throughout
    const two = mask(lo, 0, BOOK, 2) // both cheeks away
    expect(has(two, '120c4')).toBe(false)
    expect(has(two, '120c6')).toBe(false)
    expect(has(two, '120c2a')).toBe(true)
    expect(has(two, 'rail4')).toBe(true) // the empty ejector stays
    const dry = mask(lo, 0, BOOK, 10)
    for (const name of ['120c4', '120c2a', '120c2b', '120c3a', '120c7b'])
      expect(has(dry, name)).toBe(false)
    expect(has(dry, 'twin2')).toBe(true) // empty twins stay, with their drag
  })
})

describe('weight', () => {
  it('sums hardware and tank capacity', () => {
    const w = weight(TANKED, BOOK)
    // 2 tips + wing rails + cheek ejectors + inboard pylons + centreline pylon and tank + 6 AMRAAMs
    expect(w.hardware).toBe(
      86 * 2 + 179 * 2 + 31 * 2 + 136 * 2 + 120 + 158 + 156 * 6
    )
    expect(w.fuel).toBe(1010)
  })
  it('the Fox 2 singles carry their empty inboard LAU-7s', () => {
    // 2 tips + outboard rails + inboard pylons + 4 wing AIM-9s + 4 empty LAU-7s
    expect(weight(PRESETS.fox2, BOOK).hardware).toBe(
      86 * 2 + 179 * 2 + 136 * 2 + 86 * 4 + 41 * 4
    )
  })
  it('the Fox 3 fit carries no fuel outside the jet (#234)', () => {
    // 2 tips + 4 twins + 2 cheek ejectors + 10 AMRAAMs
    expect(weight(PRESETS.fox3, BOOK)).toEqual({ hardware: 86 * 2 + 290 * 4 + 31 * 2 + 156 * 10, fuel: 0 })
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
    // full tank alone, (158 + 1010) kg × 2.24 m = -2616 kg·m ≈ 18,900 ft·lb —
    // legal in flight (26,000), illegal for any carrier landing (17,000).
    const lopsided = normalize({
      3: { fixture: 'pylon', stores: ['tank'] },
      7: { fixture: 'pylon', stores: [] },
    })
    const moment = asymmetry(lopsided, BOOK)
    expect(moment).toBeCloseTo(-(158 + 1010) * 2.24, 5)
    expect(Math.abs(moment) * 7.233).toBeGreaterThan(17000)
    expect(Math.abs(moment) * 7.233).toBeLessThan(26000)
  })
  it('a lone wing heater hangs outboard with its empty rail inboard', () => {
    const lone = normalize({ 2: { fixture: 'rail', stores: ['9m'] } })
    expect(asymmetry(lone, BOOK)).toBeCloseTo(-(179 * 3.35 + 86 * 3.5 + 41 * 3.2), 5)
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
  it('every normalized slot resolves to some outcome', () => {
    // the setup can only write outcomes, but older configs wrote raw slots —
    // whatever normalize() admits must render as a current value
    const twin = normalize({ 2: { fixture: 'twin', stores: ['9m', ''] } })
    expect(outcome(2, twin['2'])).toBe('twin1')
    expect(outcomes(2).find((o) => o.id === 'twin1')?.hidden).toBe(true)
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
    expect(entries(2, { fixture: 'rail', stores: ['9m'] })).toEqual(['rail2', '9m2', 'shoulder2'])
    expect(entries(3, { fixture: 'pylon', stores: ['9m'] })).toEqual(['pylon3', '9m3', 'shoulder3'])
    // a single AIM-120 rides the LAU-115's own rail; a twin's rails are in its own entry
    expect(entries(8, { fixture: 'rail', stores: ['120c'] })).toEqual(['rail8', '120c8'])
    expect(entries(7, { fixture: 'twin', stores: ['9m', ''] })).toEqual(['twin7', '9m7a'])
    expect(entries(9, { fixture: 'rail', stores: ['9m'] })).toEqual(['tip9'])
  })
  it('points and options describe the strip', () => {
    expect(points('twin')).toBe(2)
    expect(points('')).toBe(0)
    expect(options(5, 'pylon')).toEqual(['', 'tank'])
    expect(options(1, 'rail')).toEqual(['', '9m'])
  })
})

describe('amraam (#27)', () => {
  it('cheeks take only the AIM-120C; wing rails and twin points take either family', () => {
    expect(options(4, 'rail')).toEqual(['', '120c'])
    expect(options(2, 'rail')).toEqual(['', '9m', '120c'])
    expect(options(2, 'twin')).toEqual(['', '9m', '120c'])
    expect(entries(6, { fixture: 'rail', stores: ['120c'] })).toEqual([
      'rail6',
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
  it('the inboards carry heaters too: singles on the LAU-115C, pairs on its twin rails', () => {
    expect(options(3, 'twin')).toEqual(['', '9m', '120c'])
    expect(options(7, 'pylon')).toEqual(['', 'tank', '9m', '120c'])
    const lo = normalize({
      3: { fixture: 'twin', stores: ['9m', '120c'] },
      7: { fixture: 'pylon', stores: ['9m'] },
      5: { fixture: 'pylon', stores: ['9m'] },
    })
    expect(lo['3'].stores).toEqual(['9m', '120c']) // a mixed pair is real carriage, kept
    expect(entries(3, lo['3'])).toEqual(['twin3', '9m3a', '120c3b'])
    expect(entries(7, lo['7'])).toEqual(['pylon7', '9m7', 'shoulder7'])
    expect(lo['5'].stores).toEqual(['']) // the centreline never carries a missile
    expect(entries(7, { fixture: 'twin', stores: ['120c', '120c'] })).toEqual([
      'twin7',
      '120c7a',
      '120c7b',
    ])
  })
  it('the 9M order steps inboard after the outboard ring, starboard seeding', () => {
    const lo = normalize({
      1: { fixture: 'rail', stores: ['9m'] },
      2: { fixture: 'twin', stores: ['9m', '9m'] },
      3: { fixture: 'twin', stores: ['9m', '9m'] },
      7: { fixture: 'pylon', stores: ['9m'] },
      8: { fixture: 'twin', stores: ['9m', '9m'] },
      9: { fixture: 'rail', stores: ['9m'] },
    })
    expect(rounds(lo).map((r) => r.name)).toEqual([
      'tip9',
      'tip1',
      '9m8a',
      '9m2a',
      '9m8b',
      '9m2b',
      '9m7',
      '9m3a',
      '9m3b',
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
    expect(outcomes(3).find((o) => o.id === '9m' && !o.hidden)).toBeTruthy()
    expect(outcomes(7).find((o) => o.id === '9m2' && !o.hidden)).toBeTruthy()
    expect(outcome(2, { fixture: 'twin', stores: ['120c', '120c'] })).toBe(
      '120c2'
    )
    expect(outcome(3, { fixture: 'twin', stores: ['120c', ''] })).toBe('120c1')
    expect(outcome(3, { fixture: 'twin', stores: ['9m', ''] })).toBe('twin1')
    expect(outcome(7, { fixture: 'pylon', stores: ['9m'] })).toBe('9m')
    expect(outcome(8, { fixture: 'twin', stores: ['9m', '120c'] })).toBe(
      'mixed'
    )
    expect(outcomes(8).find((o) => o.id === 'mixed')?.hidden).toBe(true)
    expect(outcomes(3).find((o) => o.id === 'mixedb')?.hidden).toBe(true)
  })
  it('the inboard pylons trade fuel for magazine; the centreline never carries one', () => {
    expect(options(3, 'pylon')).toEqual(['', 'tank', '9m', '120c'])
    expect(options(5, 'pylon')).toEqual(['', 'tank'])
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
    expect(rounds(lo).map((r) => r.name)).toEqual(['tip1'])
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
    expect(granted(PRESETS.fox3, 'open')).toEqual(PRESETS.fox3)
  })

  it('takes every missile in a guns match, and no more', () => {
    const lo = granted(TANKED, 'guns')
    expect(missiles_loaded(lo)).toBe(false)
    expect(amraams(lo)).toEqual([])
    expect(lo['5']).toEqual({ fixture: 'pylon', stores: ['tank'] }) // the tank is not a weapon
    expect(lo['2'].fixture).toBe(TANKED['2'].fixture) // the fixture survives: an empty rail still weighs and drags
  })

  it('takes the radar missiles in a Fox 2 match and leaves the heaters', () => {
    const lo = granted(TANKED, 'fox2')
    expect(amraams(lo)).toEqual([])
    expect(missiles_loaded(lo)).toBe(true) // a Fox 2 match is still a missile fight
    expect(rounds(lo).length).toBe(rounds(TANKED).length) // every AIM-9 kept
  })

  // The defect this replaced: the client clamped on the `missiles` boolean,
  // which is true for BOTH fox2 and open, so a Fox 2 match flew AMRAAMs the
  // server had already stripped at Join.
  it('distinguishes Fox 2 from open, which one boolean cannot', () => {
    const armed = normalize({ 4: { fixture: 'rail', stores: ['120c'] } })
    expect(amraams(granted(armed, 'open')).length).toBe(1)
    expect(amraams(granted(armed, 'fox2')).length).toBe(0)
  })

  it('keeps an unknown class permissive rather than disarming the jet', () => {
    expect(granted(PRESETS.fox3, '')).toEqual(PRESETS.fox3)
  })

  it('never writes back the persisted choice', () => {
    const before = structuredClone(PRESETS.fox3)
    granted(PRESETS.fox3, 'guns')
    expect(PRESETS.fox3).toEqual(before)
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
    expect(engine).toMatch(/stores_granted\(demonstrating\(\)\?[^:]+:cfg\.stores, weapons_rule\)/)
    expect(engine).not.toContain('missiles_rule')
  })

  it('reads the class from the welcome, with the old boolean as a fallback', () => {
    expect(engine).toMatch(/weapons_rule=\(rules\.weapons==="guns"/)
    expect(engine).toMatch(/rules\.missiles===true\?"open":"guns"/)
  })

  it('sends the fuel request and the dispenser split inside the stores map', () => {
    expect(net).toContain('stores: request(join.stores, join.fuel, join.chaff)')
  })
})

// The demonstration's pilot is tuned on one fit, so the demonstration flies it
// whatever the player has set: lifted from the engine and run against stand-ins.
describe('the demonstration flies its own fit', () => {
  const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const lift = (name: string) => {
    const start = engine.indexOf(`function ${name}(`)
    expect(start, name).toBeGreaterThan(0)
    const rest = engine.slice(start)
    return rest.slice(0, /\n(?=\S)/.exec(rest.slice(1))!.index + 1)
  }
  const fit = /const DEMONSTRATION=\{[^\n]*/.exec(engine)![0]
  const fuel = /const FUEL=\(\)=>[^\n]*/.exec(engine)![0]
  type Config = { demonstration?: boolean; start?: string; stores?: unknown; fuel?: number }
  const flown = (cfg: Config, multiplayer = false) =>
    new Function(
      'cfg',
      'MULTIPLAYER',
      'stores_granted',
      'stores_normalize',
      'stores_presets',
      'weapons_rule',
      'THREE',
      `${fit}\n${lift('demonstrating')}\n${lift('loadout')}\n${fuel}\nreturn { stores: loadout(), fuel: FUEL() };`
    )(
      cfg,
      multiplayer,
      (stores: unknown) => stores,
      (stores: unknown) => stores,
      PRESETS,
      'open',
      { MathUtils: { clamp: (v: number, low: number, high: number) => Math.min(high, Math.max(low, v)) } }
    ) as { stores: unknown; fuel: number }
  const clean = { 1: { fixture: 'rail', stores: [''] }, 9: { fixture: 'rail', stores: [''] } }

  it('flies Fox 2 with 4,500 lb in a Case I demonstration, whatever the player has set', () => {
    const d = flown({ demonstration: true, start: 'case1', stores: clean, fuel: 10800 })
    expect(d.stores).toEqual(PRESETS.fox2)
    expect(d.fuel).toBeCloseTo(4500 / 2.2046, 6)
  })

  it("flies the player's own fit and fuel everywhere else", () => {
    for (const [cfg, multiplayer] of [
      [{ demonstration: false, start: 'case1', stores: clean, fuel: 10800 }, false],
      [{ demonstration: true, start: 'air', stores: clean, fuel: 10800 }, false],
      [{ demonstration: true, start: 'case1', stores: clean, fuel: 10800 }, true],
    ] as [Config, boolean][]) {
      const d = flown(cfg, multiplayer)
      expect(d.stores).toEqual(clean)
      expect(d.fuel).toBeCloseTo(10800 / 2.2046, 6)
    }
  })
})

// A round whose motor catches fire on the rail goes first in its jet's launch
// order, so the trigger fires it off; the server and the battle core keep the
// same order (world/games/air/stores.go firing).
describe('launch order', () => {
  const has = (m: number, name: string) =>
    Math.floor(m / 2 ** BOOK.index.get(name)!) % 2 === 1

  it('promotes a round to the head of those still carried', () => {
    const list = ['tip9', 'tip1', '9m8', '9m2']
    expect(promote(list, 0, '9m2')).toEqual(['9m2', 'tip9', 'tip1', '9m8'])
    expect(promote(list, 1, '9m8')).toEqual(['tip9', '9m8', 'tip1', '9m2'])
    expect(promote(list, 2, 'tip9')).toBe(list) // already fired
    expect(promote(list, 0, '120c4')).toBe(list) // never carried
    expect(list).toEqual(['tip9', 'tip1', '9m8', '9m2'])
  })

  it('clears the attach mask in the launch order', () => {
    const lo = normalize({
      1: { fixture: 'rail', stores: ['9m'] },
      2: { fixture: 'rail', stores: ['9m'] },
      8: { fixture: 'rail', stores: ['9m'] },
      9: { fixture: 'rail', stores: ['9m'] },
    })
    const jumped = {
      heaters: promote(order(lo).heaters, 0, '9m2'),
      amraams: [],
    }
    const one = mask(lo, 1, BOOK, 0, jumped)
    expect(has(one, '9m2')).toBe(false)
    expect(has(one, 'tip9')).toBe(true)
    expect(has(mask(lo, 1, BOOK), 'tip9')).toBe(false) // no order given: the SMS order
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
    const bits = 2 ** BOOK.index.get(a)! + 2 ** BOOK.index.get(b)!
    expect(masked(bits, BOOK.index).sort()).toEqual([a, b].sort())
    expect(masked(0, BOOK.index)).toEqual([])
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
    ignite(st, '9m2')
    const before = sequence(st)
    const fires = st.cooking
    st.loadout = jettison(lo, 8, 'stores')
    retain(st, before, fires)
    expect(sequence(st).heaters).toEqual(['9m2', 'tip9', 'tip1'])
    expect(st.cooking?.has('9m2')).toBe(true)
    expect(kept(before, PRESETS.fox3)).toEqual(order(PRESETS.fox3))
  })
})
