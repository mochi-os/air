// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { DEGREE, destination, geodesic, type Place } from '../earth'
import type { Airport, Airway, Fix } from './database'
import midway from './midway.json'
import { amend, arrive, depart, DESTINATION, find, follow, fresh, gather, hold, insert, invert, load, offset, ORIGIN, point, remove, route, scatter, search, unload, type Plan } from './plan'
import { read } from './records'

const D = DEGREE, MILE = 1852
const spot = (latitude: number, longitude: number): Place => ({ latitude: latitude * D, longitude: longitude * D, altitude: 0 })
const fix = (identifier: string, latitude: number, longitude: number): Fix => ({ kind: 'fix', identifier, region: 'PM', name: '', place: spot(latitude, longitude) })
const source = read(midway)
const field = async () => (await source.square('28,-178'))!.airports[0]
const names = (plan: Plan) => route(plan).map((l) => l.name).join(' ')
const other = { ...fix('OTHR', 20, -160), kind: 'airport', city: '', variation: 0, private: false, runways: [], pads: [], frequencies: [], procedures: [] } as Airport
const many = (...list: Fix[]) => list.reduce((plan, f) => insert(plan, f), fresh())
const A = fix('AAAAA', 25, -170), B = fix('BBBBB', 26, -172), C = fix('CCCCC', 27, -174)

describe('a flight plan', () => {
  it('runs from its origin through its waypoints to its destination, whatever order they were entered in', async () => {
    const midway = await field()
    let plan = arrive(insert(depart(fresh(), other), B), midway)
    plan = insert(plan, A, plan.enroute[0].key)
    plan = insert(plan, C)
    expect(names(plan)).toBe('OTHR AAAAA BBBBB CCCCC PMDY')
    expect(new Set(route(plan).map((l) => l.key)).size).toBe(5)
    expect(names(remove(plan, route(plan)[2].key))).toBe('OTHR AAAAA CCCCC PMDY')
    expect(names(remove(plan, ORIGIN))).toBe('AAAAA BBBBB CCCCC PMDY')
    expect(names(remove(plan, DESTINATION))).toBe('OTHR AAAAA BBBBB CCCCC')
  })

  it('leaves the plan it was made from as it was', () => {
    const plan = many(A, B), before = JSON.stringify(plan)
    insert(plan, C); remove(plan, plan.enroute[0].key); invert(plan); amend(plan, plan.enroute[0].key, { overfly: true }); hold(plan, plan.enroute[0].key, { course: 1, turn: 'left' })
    expect(JSON.stringify(plan)).toBe(before)
  })

  it('puts an approach in place of the destination, by its transition, each fix once', async () => {
    const midway = await field(), [six, twenty] = midway.procedures
    let plan = arrive(insert(depart(fresh(), other), A), midway)
    plan = load(plan, midway, six, six.transitions.find((t) => t.name === 'ADLEC'))
    expect(names(plan)).toBe('OTHR AAAAA ADLEC OWODY EKUZY RW06 ESOVY ESOVY')
    expect(find(plan, route(plan)[4].key)!.role).toBe('final')
    expect(route(plan).map((l) => l.segment)).toEqual(['enroute', 'enroute', 'approach', 'approach', 'approach', 'approach', 'missed', 'missed'])
    expect(route(plan).find((l) => l.name === 'RW06')!.kind).toBe('runway')
    // its hold in place of a procedure turn stays between the two
    const reversed = load(plan, midway, six, six.transitions.find((t) => t.name === 'OWODY'))
    expect(route(reversed).map((l) => l.path).join(' ')).toBe('TF TF IF HF TF TF DF HM')
    // another approach takes its place, and unloading it brings the airport back
    expect(names(load(plan, midway, twenty))).toBe('OTHR AAAAA ESOVY AVIKY RW24 OWODY OWODY')
    expect(names(unload(plan, 'approach'))).toBe('OTHR AAAAA PMDY')
    // and so does going somewhere else
    expect(names(arrive(plan, other))).toBe('OTHR AAAAA OTHR')
  })

  it('takes a published altitude to fly to, but never a missed approach one or one to stay under', async () => {
    const midway = await field(), six = midway.procedures[0]
    const legs = route(load(fresh(), midway, six, six.transitions[1]))
    expect(legs.filter((l) => l.chosen).map((l) => l.name)).toEqual(['OWODY', 'EKUZY'])
    expect(legs.find((l) => l.name === 'EKUZY')!.chosen!.altitude).toBeCloseTo(1700 * 0.3048, 1)
  })

  it('follows an airway either way from a fix it holds to its exit', () => {
    const airway: Airway = { name: 'V1', fixes: [A, B, C].map((f) => ({ identifier: f.identifier, region: f.region, place: f.place, floor: null })) }
    const plan = many(A, fix('ZZZZZ', 10, 10))
    expect(names(follow(plan, plan.enroute[0].key, airway, 'CCCCC')!)).toBe('AAAAA BBBBB CCCCC ZZZZZ')
    const back = many(C)
    expect(names(follow(back, back.enroute[0].key, airway, 'AAAAA')!)).toBe('CCCCC BBBBB AAAAA')
    expect(follow(plan, plan.enroute[1].key, airway, 'CCCCC')).toBeNull()
    expect(follow(plan, plan.enroute[0].key, airway, 'AAAAA')).toBeNull()
  })

  it('turns round with its airways, and gives up what only one direction has', async () => {
    const midway = await field()
    const airway: Airway = { name: 'V1', fixes: [A, B, C].map((f) => ({ identifier: f.identifier, region: f.region, place: f.place, floor: null })) }
    let plan = arrive(depart(many(A), other), midway)
    plan = follow(plan, plan.enroute[0].key, airway, 'CCCCC')!
    plan = load(plan, midway, midway.procedures[0])
    const back = invert(plan)
    expect(names(back)).toBe('PMDY CCCCC BBBBB AAAAA OTHR')
    expect(back.enroute.map((l) => l.airway)).toEqual(['', 'V1', 'V1'])
    expect(names(invert(back))).toBe('OTHR AAAAA BBBBB CCCCC PMDY')
  })

  it('holds at a fix after it, once, wherever the fix is', async () => {
    const midway = await field()
    const plan = load(many(A, B), midway, midway.procedures[0])
    const held = hold(plan, plan.enroute[0].key, { course: 1, turn: 'left', time: 60 })!
    expect(route(held).map((l) => l.path).join(' ')).toMatch(/^TF HM TF IF/)
    const again = hold(held, held.enroute[0].key, { course: 2, turn: 'right', distance: 5 * MILE })!
    expect(route(again)).toHaveLength(route(held).length)
    expect(route(again)[1]).toMatchObject({ path: 'HM', course: 2, turn: 'right', distance: 5 * MILE, time: undefined })
    const final = route(plan).find((l) => l.name === 'EKUZY')!
    expect(route(hold(plan, final.key, { course: 1, turn: 'left' })!).map((l) => l.name).join(' ')).toContain('EKUZY EKUZY RW06')
    expect(hold(plan, 999, { course: 1, turn: 'left' })).toBeNull()
  })

  it('sets a waypoint a distance along the plan before a fix or past it, and nowhere off it', () => {
    const plan = many(A, B, C), key = plan.enroute[1].key
    const before = offset(plan, key, -10 * MILE, 'BBBBB-10')!, after = offset(plan, key, 10 * MILE, 'BBBBB+10')!
    expect(names(before)).toBe('AAAAA BBBBB-10 BBBBB CCCCC')
    expect(names(after)).toBe('AAAAA BBBBB BBBBB+10 CCCCC')
    const mark = before.enroute[1].place!
    expect(geodesic(mark, B.place).distance).toBeCloseTo(10 * MILE, 1)
    expect(geodesic(A.place, mark).distance + 10 * MILE).toBeCloseTo(geodesic(A.place, B.place).distance, 1)
    expect(offset(plan, key, -500 * MILE, 'X')).toBeNull()
    expect(offset(plan, plan.enroute[0].key, -MILE, 'X')).toBeNull()
  })

  it('takes a place with no name in the database', () => expect(names(point(many(A), 'USR001', spot(1, 2)))).toBe('AAAAA USR001'))
})

describe('search patterns', () => {
  const start = spot(28, -177), shape = { start, track: 40 * D, turn: 'right' as const, length: 8000, spacing: 1000 }
  const sides = (p: Parameters<typeof search>[0]) => {
    const parts = search(p)
    return parts.slice(1).map((q, i) => geodesic(parts[i].place!, q.place!))
  }
  const round = (list: { bearing: number }[]) => list.map((g) => Math.round(g.bearing / D) % 360)

  it('sweeps parallel tracks to and fro, and climbs a ladder of rungs across its track', () => {
    const parallel = sides({ ...shape, kind: 'parallel', count: 3 })
    expect(round(parallel)).toEqual([40, 130, 220, 130, 40])
    expect(parallel.map((g) => Math.round(g.distance))).toEqual([8000, 1000, 8000, 1000, 8000])
    const ladder = sides({ ...shape, kind: 'ladder', count: 3, turn: 'left' })
    expect(round(ladder)).toEqual([310, 40, 130, 40, 310])
  })
  it('widens a square by a spacing every second leg', () => {
    const square = sides({ ...shape, kind: 'square', count: 6 })
    expect(square.map((g) => Math.round(g.distance / 1000))).toEqual([1, 1, 2, 2, 3, 3])
    expect(round(square)).toEqual([40, 130, 220, 310, 40, 130])
  })
  it('crosses the middle of a sector three times, always turning 120 degrees the same way', () => {
    const parts = search({ ...shape, kind: 'sector', count: 1 }), sector = sides({ ...shape, kind: 'sector', count: 1 })
    expect(sector.map((g) => Math.round(g.distance / 100))).toEqual(Array(9).fill(80))
    expect(round(sector)).toEqual([40, 160, 280, 280, 40, 160, 160, 280, 40])
    expect([3, 6, 9].every((k) => geodesic(parts[k].place!, start).distance < 0.01)).toBe(true)
  })
  it('circles a point at its distance, entered on the track given', () => {
    const [enter, orbit] = search({ ...shape, kind: 'orbit', count: 1 })
    expect(geodesic(start, enter.place!).distance).toBeCloseTo(8000, 2)
    expect(orbit).toMatchObject({ path: 'RF', radius: 8000, turn: 'right' })
    expect((geodesic(enter.place!, start).bearing / D + 360) % 360).toBeCloseTo(130, 0) // flying 040 round a point to the right
    expect(destination(start, 0, 0).latitude).toBeCloseTo(start.latitude, 12)
  })
  it('goes into a plan as one group and comes out as one', () => {
    const plan = many(A, B), added = scatter(plan, { ...shape, kind: 'square', count: 4 }, 'SAR', plan.enroute[1].key)
    expect(names(added)).toBe('AAAAA SAR1 SAR2 SAR3 SAR4 SAR5 BBBBB')
    expect(names(gather(added, 'SAR'))).toBe('AAAAA BBBBB')
  })
})
