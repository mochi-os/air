// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { destination, type Place } from '../earth'
import { type Airport, Database } from '../garmin/database'
import midway from '../garmin/midway.json'
import { read } from '../garmin/records'
import { D, FOOT, KNOT, MILE } from './paint'
import { type Asked, type Move, nowhere, reach, spoken, step, type Surface, type Way, ways } from './surface'

const FIELD = { latitude: 28.2014839 * D, longitude: -177.3813089 * D, altitude: 0 }, database = new Database(read(midway))
await database.load(FIELD)
const field = database.within(FIELD, MILE, ['airport'])[0].record as Airport
const [six] = field.runways[0].ends, LONG = field.runways[0].length // 06, 2,377 m
// along is a place so far up runway 06 from its end, and so far right of its middle.
const along = (m: number, right = 0): Place => destination(destination(six.place, six.bearing, m), six.bearing + Math.PI / 2, right)
const move = (o: Partial<Move> = {}): Move => ({ place: along(100), heading: six.bearing, track: six.bearing, roll: 0, speed: 0, climb: 0, height: 0, grounded: true, power: 0.2, ...o })
const asked = (o: Partial<Asked> = {}): Asked => ({ takeoff: null, landing: null, destination: null, roll: () => 330, stop: () => 780, ...o })
const run = (m: Move, a = asked(), was = nowhere()): Surface => step(was, m, ways([field], m.place), a)

describe('the runways round the aircraft', () => {
  it('are told each way along, by how far the aircraft is along and beside them', () => {
    const [w, back] = ways([field], along(400, 12))
    expect([w.name, w.other, back.name]).toEqual(['06', '24', '24'])
    expect(w.before).toBeCloseTo(-400, 0)
    expect(w.aside).toBeCloseTo(12, 0)
    expect(back.before).toBeCloseTo(400 - LONG, -1)
    expect(back.aside).toBeCloseTo(-12, 0)
  })
  it('are met only by one taxiing toward them', () => {
    const beside: Way = ways([field], along(900, 150))[0]
    expect(reach(beside, beside.bearing - 90 * D)).toBeCloseTo(150 - beside.width / 2, 0)
    expect(reach(beside, beside.bearing + 90 * D)).toBeNull()
    expect(reach(beside, beside.bearing)).toBeNull()
  })
})

describe('the box beside the rose', () => {
  it('tells the runway stood on and what is left of it, to the hundred feet', () => {
    expect(run(move({ place: along(900) })).box).toEqual(['ON', 'RWY 06', `${Math.round((LONG - 900) / FOOT / 100) * 100}FT RMNG`])
    expect(run(move({ place: along(900), heading: six.bearing + Math.PI })).box.slice(0, 2)).toEqual(['ON', 'RWY 24'])
    expect(run(move({ place: along(900), heading: six.bearing + 90 * D })).box).toEqual(['CROSSING', 'RWY 06/24'])
  })
  it('tells one being taxied to, and nothing away from them', () => {
    expect(run(move({ place: along(900, 150), heading: six.bearing - 90 * D })).box.slice(0, 2)).toEqual(['APPROACHING', 'RWY 06/24'])
    expect(run(move({ place: along(900, 150), heading: six.bearing + 90 * D })).box).toEqual([])
  })
  it('tells the runway an approach comes to, how far off, and in cruise where the flight goes', () => {
    const final = { grounded: false, speed: 40, climb: -2, height: 100, place: along(-MILE) }
    expect(run(move(final)).box).toEqual(['PMDY', 'APPROACHING', 'RWY 06', '1.0NM'])
    expect(run(move({ ...final, place: along(500), height: 5 })).box[3]).toBe(`RMNG ${Math.round((LONG - 500) / FOOT / 100) * 100}FT`)
    expect(run(move({ ...final, climb: 5, height: 900, place: along(9000) }), asked({ destination: 'PMDY' })).box).toEqual(['AIRBORNE TO', 'PMDY'])
    expect(run(move({ ...final, climb: 5, height: 900, place: along(9000) }))).toMatchObject({ box: [], call: null, phase: 'air' })
  })
})

describe('a take-off', () => {
  const go = { power: 1, speed: 5 }
  it('on the runway entered, long enough, calls nothing', () => {
    expect(run(move(go), asked({ takeoff: { airport: 'PMDY', runway: '06' } }))).toMatchObject({ phase: 'takeoff', call: null })
  })
  it('off any runway, or across one, is called a taxiway', () => {
    for (const m of [move({ ...go, place: along(900, 150) }), move({ ...go, heading: six.bearing + 40 * D })]) expect(run(m).call).toMatchObject({ words: 'TWY TAKEOFF', level: 'warning' })
  })
  it('on another runway than was entered asks for it to be checked', () => {
    expect(run(move(go), asked({ takeoff: { airport: 'PMDY', runway: '24' } })).call).toMatchObject({ words: 'CHECK RUNWAY', level: 'caution' })
    expect(run(move(go), asked({ takeoff: { airport: 'PHNL', runway: '24' } })).call).toBeNull() // another field's
  })
  it('with too little runway left is called too short from its start, and judged there alone', () => {
    const late = move({ ...go, place: along(LONG - 200) })
    const s = run(late)
    expect(s.call).toMatchObject({ words: 'RWY TOO SHORT', level: 'warning' })
    expect(run({ ...late, place: along(LONG - 100), speed: 25 }, asked(), s).call).toMatchObject({ words: 'RWY TOO SHORT' })
    // begun with room enough, it is still well when the end comes near
    expect(run({ ...late, speed: 30 }, asked(), run(move(go))).call).toBeNull()
    // power put on again after a touch goes round, whatever is left
    expect(run({ ...late, speed: 30 }).call).toBeNull()
  })
  it('is one only once the power is up and it rolls', () => {
    for (const m of [move({ place: along(900, 150), power: 0.4, speed: 5 }), move({ place: along(900, 150), power: 1, speed: 0 })]) expect(run(m)).toMatchObject({ phase: 'ground', call: null })
  })
})

describe('a landing', () => {
  const final = { grounded: false, speed: 80 * KNOT, climb: -2, height: 400 * FOOT, place: along(-1.2 * MILE) }
  it('on a runway long enough calls nothing', () => {
    expect(run(move(final))).toMatchObject({ phase: 'final', call: null })
  })
  it('on one shorter than the flight manual asks is called', () => {
    expect(run(move(final), asked({ stop: () => LONG + 1 })).call).toMatchObject({ words: 'RWY TOO SHORT' })
    expect(run(move(final), asked({ stop: () => LONG - 1 })).call).toBeNull()
  })
  it('on the other end of the runway asked for is called, and a warning stands before it', () => {
    const other = { landing: { airport: 'PMDY', runway: '24' } }
    expect(run(move(final), asked(other)).call).toMatchObject({ words: 'CHECK RUNWAY' })
    expect(run(move(final), asked({ ...other, stop: () => LONG + 1 })).call).toMatchObject({ words: 'RWY TOO SHORT' })
  })
  it('beside every runway is called a taxiway low down, and not in a climb, a turn, or under the parachute', () => {
    const beside = { ...final, place: along(900, 200), height: 150 * FOOT }
    expect(run(move(beside)).call).toMatchObject({ words: 'TWY LANDING', level: 'warning' })
    for (const o of [{ climb: 3 }, { roll: 25 * D }, { speed: 4 }, { height: 900 * FOOT }, { place: along(900, 2.5 * MILE) }]) expect(run(move({ ...beside, ...o })).call, JSON.stringify(o)).toBeNull()
  })
  it('is no landing passing over the field in level flight or high up', () => {
    expect(run(move({ ...final, climb: 0, height: 3000 * FOOT })).call).toBeNull()
    expect(run(move({ ...final, climb: 0, height: 3000 * FOOT })).phase).toBe('air')
  })
})

describe('what is said', () => {
  it('is each call once in a phase, and again in the next', () => {
    const wrong = asked({ takeoff: { airport: 'PMDY', runway: '24' } }), m = move({ power: 1, speed: 5 })
    let s = run(m, wrong)
    expect(spoken(s)).toBe('Check runway')
    s = run(m, wrong, s)
    expect(spoken(s)).toBeNull()
    s = run(move(), wrong, s) // the power back off
    s = run(m, wrong, s)
    expect(spoken(s)).toBe('Check runway')
  })
})
