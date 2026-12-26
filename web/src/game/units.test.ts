// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import { CATALOGUE } from './aircraft'
import { airframe, STANDARD } from './airframes'
import { setup } from './stores'
import { step } from './globe'
import { gauged, MASS, METRES, pounds, tank, WRITTEN } from './units'

describe("an aircraft's own units", () => {
  it('are ones the client can show, for every aircraft a player may fly', () => {
    for (const { kind } of CATALOGUE) {
      const { fuel, weight, distance } = airframe(kind).units
      expect([MASS[fuel], MASS[weight], METRES[distance]].every((n) => n > 0), kind).toBe(true)
    }
    const units = (kind: string) => Object.values(airframe(kind).units)
    expect(units(STANDARD)).toEqual(['lb', 'lb', 'nm'])
    expect(units('j15t')).toEqual(['kg', 'kg', 'km'])
    expect(units('rafale')).toEqual(['kg', 'kg', 'nm']) // its heights in feet, its fuel in kilograms
    expect(units('sr22')).toEqual(['gal', 'lb', 'nm'])
  })

  it('set the fuel from the least a flight starts on to a full tank', () => {
    expect(tank(STANDARD)).toEqual({ unit: 'lb', step: 100, least: 1500, most: 10800 })
    expect(tank('j15t')).toEqual({ unit: 'kg', step: 50, least: 700, most: 9500 })
    expect(tank('sr22')).toEqual({ unit: 'gal', step: 1, least: 12, most: 92 })
  })

  it('show the fuel kept in pounds, and give back the pounds of what is set', () => {
    expect([gauged(6500), pounds(6500)]).toEqual([6500, 6500])
    expect([gauged(20944, 'j15t'), pounds(9500, 'j15t')]).toEqual([9500, 20944])
    expect([gauged(552, 'sr22'), pounds(92, 'sr22')]).toEqual([92, 552])
    for (const { kind } of CATALOGUE) for (let fuel = tank(kind).least; fuel <= tank(kind).most; fuel += tank(kind).step) expect(gauged(pounds(fuel, kind), kind), kind).toBe(fuel)
  })

  it('start a flight on a full tank, and a recovery on two fifths of one', () => {
    expect([setup('j15t').full, setup('j15t').recovery].map((fuel) => gauged(fuel, 'j15t'))).toEqual([9500, 3800])
    expect([setup('f22').full, setup('f22').recovery]).toEqual([18000, 7200])
  })
})

// The map's rings (engine.ts draw_map), its lines run by themselves: engine.ts cannot be
// imported (WebGL at module scope).
describe("the map's rings", () => {
  const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const lines = /\n\tconst me=engine\(ownship\.pos\)[\s\S]*?(?=\n\t\/\/ islands)/.exec(source)?.[0] ?? 'throw new Error("the rings are not in engine.ts")'
  // rings is each ring's distance, m, and what is written on it
  const rings = (kind: string, range: number) =>
    new Function('airframe', 'METRES', 'WRITTEN', 'globe_step', 'own_aircraft', 'map_range', `
      const drawn=[], W=1000, H=1000, s=460/map_range, own={}, engine=()=>({ x:0, y:0 }), ownship={ pos:{} }, at=()=>({ x:0, y:0, seen:true }), earth_centred=p=>p;
      const globe_ring=(centre,distance)=>{ drawn.push([Math.round(distance)]); return [{}]; }, mctx={ beginPath(){}, moveTo(){}, lineTo(){}, stroke(){}, fillText(words){ drawn[drawn.length-1].push(words); } };
      ${lines}
      return drawn;`)(airframe, METRES, WRITTEN, step, () => kind, range) as [number, string][]

  it('stand a round number apart in the unit the pilot reads a distance in, and say which', () => {
    expect(rings('j15t', 40000).slice(0, 3)).toEqual([[10000, '10km'], [20000, '20km'], [30000, '30km']])
    expect(rings(STANDARD, 40000).slice(0, 3)).toEqual([[18520, '10NM'], [37040, '20NM'], [55560, '30NM']])
    expect(rings('rafale', 40000)[0]).toEqual([18520, '10NM'])
  })
})
