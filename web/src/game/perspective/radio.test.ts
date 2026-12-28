// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { destination, type Place } from '../earth'
import { type Airport, type Beacon, Database, memory } from '../garmin/database'
import { D, FOOT, MILE } from './paint'
import { deviation, distress, fresh, horizon, identify, identifying, IDENT, legal, listen, marker, pair, put, receive, speak, spoken, squawk, swap, turn, typed } from './radio'

const at = (latitude: number, longitude: number, feet = 0): Place => ({ latitude: latitude * D, longitude: longitude * D, altitude: feet * FOOT })
const HOME = at(28.2, -177.38)
const from = (place: Place, bearing: number, miles: number, feet: number): Place => ({ ...destination(place, bearing * D, miles * MILE), altitude: feet * FOOT })
const vor: Beacon = { kind: 'vor', identifier: 'ABC', region: 'P', name: 'ALPHA', place: HOME, frequency: 113.4, variation: 0.17, ranging: true }
const far = destination(HOME, 60 * D, 2400)
const airport: Airport = {
  kind: 'airport', identifier: 'PAAA', region: 'P', name: '', city: '', place: HOME, variation: 0, private: false, pads: [], procedures: [],
  runways: [{ length: 2400, width: 45, surface: 'ASPH', lit: true, ends: [{ name: '06', place: HOME, bearing: 60 * D, displaced: 0, crossing: 50 * FOOT, slope: 3 * D }, { name: '24', place: { ...far, altitude: 0 }, bearing: 240 * D, displaced: 0, crossing: null, slope: null }] }],
  frequencies: [{ use: 'ILS', value: 109.9, name: '06' }],
}
const loaded = async () => {
  const d = new Database(memory({ beacons: [vor, { ...vor, identifier: 'FAR', place: from(HOME, 90, 80, 0) }], airports: [airport] }))
  await d.load(HOME)
  return d
}

describe('the knobs', () => {
  it('take the megahertz round, and the channels round within one', () => {
    const r = fresh()
    r.tuned.com1.standby = 136975000
    turn(r, 'com1', 'large', 1)
    expect(r.tuned.com1.standby).toBe(118975000)
    turn(r, 'com1', 'small', 1)
    expect(r.tuned.com1.standby).toBe(118000000)
    turn(r, 'com1', 'small', -1)
    expect(r.tuned.com1.standby).toBe(118975000)
    turn(r, 'com1', 'large', -1)
    expect(r.tuned.com1.standby).toBe(136975000)
  })
  it('step over the names a finer spacing leaves out', () => {
    const r = fresh()
    r.spacing = 8330
    r.tuned.com1.standby = 118015000
    const seen = [1, 1, 1].map(() => { turn(r, 'com1', 'small', 1); return r.tuned.com1.standby })
    expect(seen).toEqual([118025000, 118030000, 118035000])
    r.spacing = 25000
    turn(r, 'com1', 'small', 1)
    expect(r.tuned.com1.standby).toBe(118050000)
    r.tuned.com1.standby = 118035000
    turn(r, 'com1', 'small', -1)
    expect(r.tuned.com1.standby).toBe(118025000)
  })
})

describe('a frequency', () => {
  it('is read from the figures typed, the leading one and the last places filled in', () => {
    expect(typed('com', '2185', 25000)).toBe(121850000)
    expect(typed('com', '12185', 25000)).toBe(121850000)
    expect(typed('com', '1800', 25000)).toBe(118000000)
    expect(typed('com', '11832', 25000)).toBe(118325000)
    expect(typed('com', '118325', 8330)).toBe(118325000)
    expect(typed('com', '118320', 8330)).toBe(null)
    expect(typed('com', '13700', 25000)).toBe(null)
    expect(typed('nav', '1134', 25000)).toBe(113400000)
    expect(typed('nav', '0990', 25000)).toBe(109900000)
    expect(typed('nav', '11343', 25000)).toBe(null)
    expect(typed('com', '', 25000)).toBe(null)
    expect(legal('com', 121500000, 25000)).toBe(true)
    expect(legal('com', 121505000, 25000)).toBe(false)
  })
  it('is shown to two places, or three with the finer spacing', () => {
    expect(spoken(118325000, 25000)).toBe('118.32')
    expect(spoken(118325000, 8330)).toBe('118.325')
    expect(spoken(113400000, 8330, 'nav')).toBe('113.40')
  })
  it('changes places with the one waiting, and is remembered', () => {
    const r = fresh()
    put(r, 'com1', 'standby', 126200000, 'MIDWAY RADIO')
    swap(r, 'com1')
    expect(r.tuned.com1).toEqual({ active: 126200000, standby: 122800000 })
    expect(r.recent[0].frequency).toBe(126200000)
    put(r, 'nav1', 'active', 113400000)
    expect(r.paired).toBe(113400000)
    pair(r, 'hold')
    put(r, 'nav1', 'active', 109900000)
    expect(r.paired).toBe(113400000)
    pair(r, 'nav1')
    expect(r.paired).toBe(109900000)
  })
})

describe('what is heard and said', () => {
  it('follows the microphone, and leaves a radio that was only spoken on', () => {
    const r = fresh()
    speak(r, 'com2')
    expect([r.talk, r.heard.com1, r.heard.com2]).toEqual(['com2', false, true])
    listen(r, 'com2') // the one spoken on is always heard
    expect(r.heard.com2).toBe(true)
    listen(r, 'com1')
    speak(r, 'com1')
    expect([r.talk, r.heard.com1, r.heard.com2]).toEqual(['com1', true, true])
  })
  it('takes only a transponder code of four figures to 7', () => {
    const r = fresh()
    expect(squawk(r, '4371')).toBe(true)
    expect(squawk(r, '4381')).toBe(false)
    expect(squawk(r, '437')).toBe(false)
    expect(r.code).toBe('4371')
    identify(r, 100)
    expect([identifying(r, 101), identifying(r, 101 + IDENT)]).toEqual([true, false])
    r.mode = 'standby'
    r.identified = -Infinity
    identify(r, 200)
    expect(identifying(r, 201)).toBe(false)
  })
  it('calls for help on both radios for Safe Return', () => {
    const r = fresh()
    distress(r, 126200000)
    expect([r.code, r.tuned.com1.active, r.tuned.com2.active, r.talk]).toEqual(['7700', 121500000, 126200000, 'com1'])
  })
})

describe('a navigation radio', () => {
  it('hears a VOR as far as the horizon, and not from overhead', async () => {
    const d = await loaded()
    const near = receive(113400000, d, from(HOME, 135, 20, 5000))!
    expect(near.identifier).toBe('ABC')
    expect(near.radial / D).toBeCloseTo(135, 3)
    expect(horizon(10000 * FOOT) / MILE).toBeCloseTo(123, 6)
    expect(receive(113400000, d, from(HOME, 315, 60, 1500))).toBe(null)
    expect(receive(113400000, d, from(HOME, 315, 60, 5000))?.identifier).toBe('ABC')
    expect(receive(113400000, d, from(HOME, 135, 0.3, 9000))?.identifier).not.toBe('ABC')
    expect(receive(113450000, d, from(HOME, 135, 20, 5000))).toBe(null)
    expect(receive(113400000, d, from(HOME, 90, 70, 9000))?.identifier).toBe('FAR')
  })
  it('shows how far off the course chosen it is, and which side of the station', async () => {
    const d = await loaded()
    const south = receive(113400000, d, from(HOME, 175, 20, 5000))! // the course north to the station lies to its left
    expect(deviation(south, 0).from).toBe(false)
    expect(deviation(south, 0).across).toBeCloseTo(0.5, 2)
    const north = receive(113400000, d, from(HOME, 5, 20, 5000))!
    expect(deviation(north, 0).from).toBe(true)
    expect(deviation(north, 0).across).toBeCloseTo(0.5, 2)
    expect(deviation(receive(113400000, d, from(HOME, 120, 20, 5000))!, 0).across).toBe(1.25)
  })
  it('hears a runway’s localiser and glideslope ahead of it, and nothing behind', async () => {
    const d = await loaded()
    const feet = (6 * MILE * Math.tan(3 * D)) / FOOT + 50
    const h = receive(109900000, d, from(HOME, 240, 6, feet))!
    expect([h.kind, h.identifier]).toEqual(['LOC', 'PAAA 06'])
    expect(deviation(h, 0).across).toBeCloseTo(0, 2)
    expect(h.slope!.deviation).toBeCloseTo(0, 2)
    const right = receive(109900000, d, from(HOME, 238, 6, feet + 150))! // south of the line, flying north-east: to its right
    expect(deviation(right, 0).across).toBeGreaterThan(0.5)
    expect(right.slope!.deviation).toBeGreaterThan(0.2)
    expect(receive(109900000, d, from(HOME, 60, 6, 2000))).toBe(null)
    expect(receive(109900000, d, from(HOME, 240, 19, 5000))).toBe(null)
    expect(marker(h, airport, from(HOME, 240, 4, 1300), false)).toBe('O')
    expect(marker(h, airport, from(HOME, 240, 3, 1000), false)).toBe(null)
    expect(marker(h, airport, from(HOME, 240, 3500 * FOOT / MILE, 230), false)).toBe('M')
  })
})
