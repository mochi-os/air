// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { SR22 } from '../cirrus'
import { destination, type Place } from '../earth'
import { type Airport, Database } from '../garmin/database'
import midway from '../garmin/midway.json'
import * as plans from '../garmin/plan'
import { read } from '../garmin/records'
import { D, FOOT, INCH, KNOT, MILE } from './paint'
import { type Approach, inside, unsettled } from './stable'
import { flight } from './testing'
import { begin, direct, edit, face, final, step, type World } from './unit'

const good: Approach = { instrument: true, before: 1.5 * MILE, aside: 0, length: 2377, width: 45.7, height: 480 * FOOT, altimeter: 480 * FOOT, satellite: 480 * FOOT, path: 0, glide: { kind: 'GP', deviation: 0 }, flap: 1 }
const loud = { all: false, flaps: false, glide: false, wind: false }
const call = (o: Partial<Approach>, q = {}) => unsettled({ ...good, ...o }, { ...loud, ...q })?.words ?? null

describe('an approach', () => {
  it('that is settled is left alone', () => expect(call({})).toBeNull())
  it('is watched over the runway and in a wedge five and a half miles out before it', () => {
    const at = (before: number, aside: number) => inside({ ...good, before, aside })
    expect(at(5.4 * MILE, 0)).toBe(true)
    expect(at(5.6 * MILE, 0)).toBe(false)
    expect(at(5 * MILE, 22 + 5 * MILE * Math.tan(2.9 * D))).toBe(true)
    expect(at(5 * MILE, 24 + 5 * MILE * Math.tan(3.1 * D))).toBe(false)
    expect(at(-2300, 20)).toBe(true)
    expect(at(-2300, 30)).toBe(false)
    expect(at(-2400, 0)).toBe(false)
  })
  it('is called on between its heights, a visual one only below 600 ft', () => {
    for (const [height, instrument, wanted] of [[950, true, null], [850, true, 'FLAPS'], [210, true, 'FLAPS'], [190, true, null], [650, false, null], [550, false, 'FLAPS']] as const)
      expect(call({ height: height * FOOT, instrument, flap: 0.5 })).toBe(wanted)
  })
  it('has its gravest fault called, and that alone', () => {
    const faults: Partial<Approach> = { altimeter: 640 * FOOT, glide: { kind: 'GP', deviation: -0.8 }, path: 0.8, flap: 0 }
    expect(call(faults)).toBe('BARO')
    expect(call({ ...faults, altimeter: 600 * FOOT })).toBe('GLIDEPATH')
    expect(call({ ...faults, altimeter: 600 * FOOT, glide: { kind: 'GS', deviation: 0.8 } })).toBe('GLIDESLOPE')
    expect(call({ ...faults, altimeter: 600 * FOOT, glide: { kind: 'GP', deviation: 0.7 } })).toBe('COURSE')
    expect(call({ flap: 0, path: 0.7 })).toBe('FLAPS')
    expect(call({ ...faults, instrument: false })).toBe('FLAPS')
  })
  it('has the calls held off that the pilot has silenced', () => {
    expect(call({ flap: 0 }, { flaps: true })).toBeNull()
    expect(call({ glide: { kind: 'GP', deviation: 1 }, path: 1 }, { glide: true })).toBe('COURSE')
    expect(call({ flap: 0, path: 1 }, { all: true })).toBeNull()
  })
})

describe('the unit', () => {
  it('calls once for the flaps on the way down to Midway, shows it, and stops when they are down', async () => {
    const database = new Database(read(midway)), field: Place = { latitude: 28.2014839 * D, longitude: -177.3813089 * D, altitude: 0 }
    await database.load(field)
    const w: World = { database, relief: null, variation: () => 10 * D }
    const airport = database.within(field, MILE, ['airport'])[0].record as Airport, way = airport.procedures.find((p) => p.name === 'RNAV (GPS) RWY 6')!
    const u = begin(SR22, flight({ place: { ...field, altitude: 1000 * FOOT }, setting: 101325 }), 'M-OCHI', w)
    edit(u, plans.load(plans.fresh(), airport, way))
    const end = final(u)!, out = 1.6 * MILE, height = end.crossing + out * Math.tan(end.slope)
    const place = { ...destination(end.place, end.bearing + Math.PI, out), altitude: end.elevation + height }
    const level = flight({ place, pressure: place.altitude, setting: 101325, height, heading: end.bearing, track: end.bearing, airspeed: 80 * KNOT, speed: 0, outside: 14 })
    u.flight = level
    const leg = u.navigator.legs.find((l) => l.role === 'missed')!
    direct(u, { identifier: leg.name, place: leg.place! }, { key: leg.key })
    const pass = (o: Partial<typeof level>, seconds: number) => { for (let t = 0; t < seconds; t += 0.1) step(u, { ...level, ...o }, w, 0.1) }
    const said = () => u.sounds.flatMap((s) => ('say' in s ? [s.say] : [])).filter((s) => ['Baro', 'Glidepath', 'Course', 'Flaps'].includes(s))
    pass({}, 5)
    expect(said()).toEqual(['Flaps'])
    expect(face(u, w).unsettled?.words).toBe('FLAPS')
    pass({ flap: 1 }, 3)
    expect(u.unsettled).toBeNull()
    expect(said()).toEqual(['Flaps'])
    // set wrong by a fifth of an inch, the altimeter reads two hundred feet out: that is called, and not the glidepath it upsets as well
    u.baro.pressure = 101325 + 0.2 * INCH
    pass({ flap: 1 }, 3)
    expect(said()).toEqual(['Flaps', 'Baro'])
  })
})
