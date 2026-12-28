// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { DEGREE, geodesic, type Place } from '../earth'
import { Database, KINDS, apart, covered, inside, key, memory, squares, type Airport, type Entry, type Fix, type Source } from './database'
import midway from './midway.json'
import { read } from './records'

const D = DEGREE, MILE = 1852
const spot = (latitude: number, longitude: number, altitude = 0): Place => ({ latitude: latitude * D, longitude: longitude * D, altitude })
const fix = (identifier: string, latitude: number, longitude: number, region = 'K'): Fix => ({ kind: 'fix', identifier, region, name: '', place: spot(latitude, longitude) })

describe('the navigation database', () => {
  it('reads Midway with its runway, beacon and four approaches', async () => {
    const source = read(midway), database = new Database(source)
    expect(source.effective).toBe('2026-11-26')
    expect(source.expires).toBe('2026-12-24')
    await database.load(spot(28.2, -177.38))
    const field = database.nearest(spot(28.2, -177.38), ['airport'])[0].record as Airport
    expect(field.identifier).toBe('PMDY')
    expect(field.runways[0].ends.map((e) => e.name)).toEqual(['06', '24'])
    expect(geodesic(field.runways[0].ends[0].place, field.runways[0].ends[1].place).distance).toBeCloseTo(field.runways[0].length, -1)
    expect(field.runways[0].ends[0].bearing / D).toBeCloseTo(68.62, 1)
    expect(field.procedures.map((p) => p.name)).toEqual(['RNAV (GPS) RWY 6', 'RNAV (GPS) RWY 24', 'NDB RWY 6', 'NDB RWY 24'])
    expect(field.procedures.every((p) => !p.vertical)).toBe(true)
    expect(field.frequencies.map((f) => f.value)).toEqual([122.9, 118.325, 126.2])
    expect(database.nearest(spot(28.2, -177.38), ['ndb'])[0].record.identifier).toBe('MDY')
  })

  it('names squares by their south-west corner, the poles and the 180th meridian included', () => {
    expect(key(28.2 * D, -177.38 * D)).toBe('28,-178')
    expect(key(-0.1 * D, 179.9 * D)).toBe('-1,179')
    expect(key(0, Math.PI)).toBe('0,-180')
    expect(key(0, -Math.PI)).toBe('0,-180')
    expect(key(Math.PI / 2, 0)).toBe('89,0')
  })

  it('counts every square a circle reaches: a point on its edge always lies in one', () => {
    for (const centre of [spot(28, -177.4), spot(28, 179.99), spot(89.2, 40), spot(-88, -170), spot(60, 0), spot(0, 180)])
      for (const radius of [100, 50000, 370400]) {
        const all = new Set(squares(centre, radius))
        expect(all.size).toBe(squares(centre, radius).length)
        for (let k = 0; k < 72; k++)
          for (const share of [0.5, 0.999]) {
            const angle = (radius * share) / 6371008.8, bearing = (k * 5 * D)
            const latitude = Math.asin(Math.sin(centre.latitude) * Math.cos(angle) + Math.cos(centre.latitude) * Math.sin(angle) * Math.cos(bearing))
            const longitude = centre.longitude + Math.atan2(Math.sin(bearing) * Math.sin(angle) * Math.cos(centre.latitude), Math.cos(angle) - Math.sin(centre.latitude) * Math.sin(latitude))
            expect(all.has(key(latitude, longitude))).toBe(true)
          }
      }
  })

  it('finds what is near across the 180th meridian and round the pole, by the ellipsoid, the nearest first', async () => {
    const database = new Database(memory({ fixes: [fix('AAAAA', 28, 179.8), fix('BBBBB', 28, -179.9), fix('CCCCC', 30, 180), fix('POLAR', 89.9, 10), fix('OTHER', 89.9, -170)] }))
    const here = spot(28, 180)
    await database.load(here)
    expect(database.within(here, 60 * MILE).map((f) => f.record.identifier)).toEqual(['BBBBB', 'AAAAA'])
    expect(database.within(here, 60 * MILE)[1].bearing / D).toBeCloseTo(270, 0)
    await database.load(spot(89.9, 10), 50 * MILE)
    expect(database.within(spot(89.9, 10), 50 * MILE)).toHaveLength(2)
  })

  it('searches by what is typed: the whole word first, then the nearest, none before any letter', () => {
    const database = new Database(memory({ fixes: [fix('MDY', 10, 10), fix('MDYAA', 28, -177), fix('MDYBB', 20, -150), fix('MDY', 28, -177.3, 'P'), fix('ZZZZZ', 0, 0)] }))
    const names = (entries: Entry[]) => entries.map((e) => e.identifier + e.region)
    expect(names(database.search('mdy', spot(28, -177.4)))).toEqual(['MDYP', 'MDYK', 'MDYAAK', 'MDYBBK'])
    expect(database.search('')).toEqual([])
    expect(database.search('MDY', null, ['airport'])).toEqual([])
    expect(names(database.named('mdy', spot(10, 10)))).toEqual(['MDYK', 'MDYP'])
  })

  it('asks for a square once however often it is needed, again after a failure, and drops those left behind', async () => {
    const asked: string[] = []
    let fail = true
    const source: Source = { ...memory({}), square: (k) => { asked.push(k); return fail && k === '28,-178' ? Promise.reject(new Error('lost')) : Promise.resolve(null) } }
    const database = new Database(source), here = spot(28.2, -177.4)
    await Promise.all([database.load(here, 1000), database.load(here, 1000)])
    expect(asked).toEqual(['28,-178'])
    expect(database.ready(here, 1000)).toBe(false)
    fail = false
    await database.load(here, 1000)
    expect(asked).toHaveLength(2)
    expect(database.ready(here, 1000)).toBe(true)
    database.drop(spot(0, 0))
    expect(database.ready(here, 1000)).toBe(false)
  })

  it('gives a record for the entry chosen, telling two of one name apart', async () => {
    const database = new Database(memory({ fixes: [fix('ABCDE', 10, 10), fix('ABCDE', 28, -177.3)] }))
    const chosen = database.search('ABCDE', spot(28, -177))[0]
    expect((await database.record(chosen))!.place.latitude / D).toBeCloseTo(28, 6)
  })

  it('holds an airspace or a power line once, whichever square asks, along the whole of its length', async () => {
    const ring = [spot(28.5, 179.5), spot(28.5, -179.5), spot(30.5, -179.5), spot(30.5, 179.5)]
    const line = { identifier: 'line', places: [spot(10, 10), spot(13.5, 12.2)] }
    const database = new Database(memory({ airspaces: [{ identifier: 'ring', name: 'RING', class: 'D', floor: 0, ceiling: 1000, grounded: false, ring }], lines: [line] }))
    await database.load(spot(29, 180), 100 * MILE)
    expect(database.airspaces(spot(29, 180), 100 * MILE)).toHaveLength(1)
    await database.load(spot(11.75, 11.1), 10 * MILE)
    expect(database.lines(spot(11.75, 11.1), 10 * MILE)).toHaveLength(1)
    expect(covered([spot(0.5, 179.5), spot(0.5, -179.5)])).toEqual(new Set(['0,179', '0,-180']))
  })

  it('tells inside from outside a ring, one across the 180th meridian and one round the pole included', () => {
    const square = [spot(28, 179), spot(28, -179), spot(30, -179), spot(30, 179)]
    expect(inside(spot(29, 180), square)).toBe(true)
    expect(inside(spot(29, 178.9), square)).toBe(false)
    expect(inside(spot(31, 180), square)).toBe(false)
    expect(inside(spot(29, 0), square)).toBe(false)
    const cap = Array.from({ length: 24 }, (_, k) => spot(80, k * 15))
    expect(inside(spot(90, 0), cap)).toBe(true)
    expect(inside(spot(85, 77), cap)).toBe(true)
    expect(inside(spot(75, 77), cap)).toBe(false)
    const notch = [spot(0, 0), spot(0, 3), spot(3, 3), spot(3, 2), spot(1, 2), spot(1, 1), spot(3, 1), spot(3, 0)]
    expect(inside(spot(2, 1.5), notch)).toBe(false)
    expect(inside(spot(2, 0.5), notch)).toBe(true)
  })

  it('sifts by a sphere within half a per cent of the ellipsoid', () => {
    for (const [a, b] of [[spot(28, -177), spot(29, 178)], [spot(0, 0), spot(0, 3)], [spot(60, 10), spot(63, 10)], [spot(89, 0), spot(89, 180)]]) expect(Math.abs(apart(a, b) / geodesic(a, b).distance - 1)).toBeLessThan(0.0056)
    expect(KINDS).toHaveLength(6)
  })
})
