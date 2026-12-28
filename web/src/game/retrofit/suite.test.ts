// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, test } from 'vitest'
import type { Other } from '../garmin/traffic'
import { arrive, depart, fresh } from '../garmin/plan'
import type { Airport } from '../garmin/database'
import type { Flight } from './flight'
import { D, FOOT, INCH, KNOT, MILE } from './paint'
import { awareness, begin, dial, enter, heading, IDENT, identify, identifying, lookup, magnetic, messages, needle, press, read, step, type Suite, swap, tell, TEST, tune, unread, type World } from './suite'
import { flight, place, profile, world } from './testing'
import { destination } from '../earth'

const said = (s: Suite): string[] => s.sounds.splice(0).map((x) => ('say' in x ? x.say : 'ring' in x ? `(${x.ring})` : `no ${x.hush}`))
const run = (s: Suite, w: World, seconds: number, how: (t: number) => Partial<Flight> = () => ({})): void => { for (let t = 0; t < seconds; t += 0.25) step(s, { ...s.flight, ...how(t) }, w, 0.25) }

describe('what the units share', () => {
  test('the altimeter reads by its setting', async () => {
    const w = await world(), s = begin(profile, flight({ setting: 101325 }), 'M-OCHI', w)
    step(s, s.flight, w, 0.02)
    expect(s.altitude / FOOT).toBeCloseTo(1000, -1)
    press(s, 1, 'hectopascals')
    step(s, s.flight, w, 0.02)
    expect(s.baro.pressure).toBe(101400)
    expect(s.altitude / FOOT).toBeGreaterThan(1015)
    s.baro.standard = true
    press(s, -1, 'inches') // off standard, from 29.92
    expect(s.baro.pressure / INCH).toBeCloseTo(29.91, 3)
    expect(s.baro.standard).toBe(false)
  })
  test('a radio is dialled, typed and swapped, and knows whose frequency it has', async () => {
    const w = await world(), s = begin(profile, flight(), 'M-OCHI', w), field = w.database!.within(s.flight.place, 60 * MILE, ['airport'])[0].record as Airport
    dial(s, 'com1', 'large', 1)
    dial(s, 'com1', 'small', 1)
    expect(s.radio.tuned.com1.standby).toBe(122525000)
    expect([enter(s, 'com1', 'standby', '999'), enter(s, 'com1', 'standby', '2185')]).toEqual([false, true])
    swap(s, 'com1')
    expect(s.radio.tuned.com1).toEqual({ active: 121850000, standby: 122800000 })
    expect(s.radio.recent[0].frequency).toBe(121850000)
    const known = field.frequencies.find((x) => x.value >= 118 && x.value < 137)!
    expect(lookup(s, w, 'com', Math.round(known.value * 1e6))?.name).toBe(field.identifier)
    expect(lookup(s, w, 'com', 136975000)).toBeNull()
  })
  test('IDENT goes on for its time, and not in standby', async () => {
    const w = await world(), s = begin(profile, flight(), 'M-OCHI', w)
    expect(s.transponder.flight).toBe('MOCHI')
    identify(s)
    run(s, w, IDENT - 1)
    expect(identifying(s)).toBe(true)
    run(s, w, 2)
    expect(identifying(s)).toBe(false)
    s.transponder.mode = 'standby'
    identify(s)
    expect(identifying(s)).toBe(false)
  })
  test('the needle follows the plan, and a beacon by its own course', async () => {
    const w = await world(), field = w.database!.within(flight().place, 60 * MILE, ['airport'])[0].record as Airport
    const start = destination(field.place, 90 * D, 10 * MILE), s = begin(profile, flight({ place: { ...start, altitude: 300 }, track: 270 * D, heading: 270 * D }), 'M-OCHI', w, arrive(depart(fresh(), null), field))
    expect(needle(s).across).toBeNull()
    const { direct } = await import('../garmin/guidance')
    direct(s.navigator, 1, { place: start, track: 270 * D, speed: 50, climb: 0, remote: false })
    run(s, w, 1)
    const n = needle(s)
    expect(n.name).toBe(field.identifier)
    expect(Math.abs(n.across!)).toBeLessThan(0.05)
    expect(n.distance! / MILE).toBeCloseTo(10, 0)
    expect(n.course / D).toBeCloseTo(magnetic(s, 270 * D) / D, 0)
    s.source = 'nav1'
    tune(s, 'nav1', 'active', 117950000)
    run(s, w, 1)
    expect(needle(s).across).toBeNull()
  })
  test('a message stands while its cause does and is new until read', async () => {
    const w = await world(), s = begin(profile, flight(), 'M-OCHI', w)
    tell(s, 'navigator', 'gps', true, 'GPS NAVIGATION LOST', 'Insufficient satellites.')
    tell(s, 'display', 'clock', true, 'CLOCK')
    expect([messages(s, 'navigator').length, unread(s, 'navigator')]).toEqual([1, true])
    read(s, 'navigator')
    tell(s, 'navigator', 'gps', true, 'GPS NAVIGATION LOST', 'Insufficient satellites.')
    expect([unread(s, 'navigator'), unread(s, 'display')]).toEqual([false, true])
    tell(s, 'navigator', 'gps', false, '')
    expect(messages(s, 'navigator')).toEqual([])
  })
  test('a bug turns by whole degrees and comes round', async () => {
    const w = await world(), s = begin(profile, flight({ heading: 9 * D }), 'M-OCHI', w)
    heading(s, -1)
    expect(s.bugs.heading / D).toBeCloseTo(359, 6)
  })
})

describe('what they warn of', () => {
  const hill = (feet: number) => (p: { longitude: number }) => (p.longitude < -177.5 * D ? feet * FOOT : 5)
  test('ground ahead brings a caution and then a warning, said once and then every few seconds', async () => {
    const w = await world(hill(1500)), s = begin(profile, flight({ place: place(28.1, -177.42, 1000), track: 270 * D, heading: 270 * D, speed: 100 * KNOT }), 'M-OCHI', w)
    let at = s.flight.place
    const heard: [number, string][] = []
    for (let t = 0; t < 200 && at.longitude > -177.495 * D; t += 0.25) {
      at = { ...destination(at, 270 * D, 100 * KNOT * 0.25), altitude: 1000 * FOOT }
      step(s, { ...s.flight, place: at }, w, 0.25)
      for (const x of said(s)) heard.push([((at.longitude / D + 177.5) * D * 6371000 * Math.cos(28.1 * D)) / (100 * KNOT), x])
    }
    expect(heard[0][1]).toBe('Caution, terrain, terrain')
    expect(heard[0][0]).toBeGreaterThan(24)
    expect(heard[0][0]).toBeLessThan(38)
    const warned = heard.find((x) => x[1] === 'Warning, terrain, terrain')!
    expect(warned[0]).toBeGreaterThan(11)
    expect(warned[0]).toBeLessThan(21)
    expect(heard.filter((x) => x[1].startsWith('Caution')).length).toBe(1)
    expect(s.danger?.level).toBe('warning')
  })
  test('it is quiet when inhibited, slow or on the ground, and says why', async () => {
    const w = await world(hill(1500)), near = { place: place(28.1, -177.495, 1000), track: 270 * D, heading: 270 * D }, s = begin(profile, flight({ ...near, speed: 100 * KNOT }), 'M-OCHI', w)
    s.terrain.inhibited = true
    run(s, w, 2)
    expect([said(s), awareness(s, w)]).toEqual([[], 'TER INHB'])
    s.terrain.inhibited = false
    run(s, w, 2, () => ({ speed: 20 * KNOT }))
    expect([said(s), awareness(s, w)]).toEqual([[], 'TER INHB'])
    run(s, w, 2, () => ({ speed: 100 * KNOT }))
    expect(said(s)[0]).toBe('Warning, terrain, terrain')
    s.terrain.tested = s.time
    expect(awareness(s, w)).toBe('TER TEST')
    run(s, w, TEST + 1, () => ({ grounded: true }))
    expect(s.alerts).toEqual([])
    expect(awareness(s, { ...w, relief: null })).toBe('TER N/A')
  })
  test('traffic closing is called with its clock and height, and not on the ground', async () => {
    const w = await world(), own = flight(), ahead = destination(own.place, own.track, 1.7 * MILE)
    const other: Other = { ...({} as Other), identifier: 'X1', place: { ...ahead, altitude: own.place.altitude }, altitude: true, track: own.track + Math.PI, speed: 100 * KNOT, climb: 0 }
    const s = begin(profile, { ...own, others: [other] }, 'M-OCHI', w)
    run(s, w, 1)
    expect(said(s)).toEqual(["Traffic, twelve o'clock, same altitude, two miles"])
    const still = begin(profile, { ...own, grounded: true, others: [other] }, 'M-OCHI', w)
    run(still, w, 1)
    expect([said(still), still.contacts[0].level]).toEqual([[], 'near'])
  })
  test('heights are called on the way down, once each', async () => {
    const w = await world(), s = begin(profile, flight({ height: 560 * FOOT, speed: 20 * KNOT }), 'M-OCHI', w)
    run(s, w, 100, (t) => ({ height: Math.max(4, 560 - t * 6) * FOOT }))
    expect(said(s)).toEqual(['Five hundred', 'Four hundred', 'Three hundred', 'Two hundred', 'One hundred', 'Fifty', 'Forty', 'Thirty', 'Twenty', 'Ten'])
    s.terrain.calls = [50]
    run(s, w, 5, () => ({ height: 6 * FOOT }))
    expect(said(s)).toEqual([])
    run(s, w, 5, () => ({ height: 60 * FOOT }))
    run(s, w, 5, () => ({ height: 38 * FOOT }))
    run(s, w, 5, () => ({ height: 25 * FOOT }))
    expect(said(s)).toEqual(['Fifty'])
  })
  test('the altitude chosen rings a thousand feet before and as it is met, and the minimum is called once', async () => {
    const w = await world(), s = begin(profile, flight({ setting: 101325 }), 'M-OCHI', w)
    s.bugs.altitude = 2500 * FOOT
    s.minimum = { kind: 'altitude', altitude: 800 * FOOT, stage: 'waiting' }
    run(s, w, 60, (t) => ({ pressure: (1000 + t * 25) * FOOT }))
    expect(said(s)).toEqual(['(altitude)', '(altitude)'])
    run(s, w, 80, (t) => ({ pressure: (2475 - t * 25) * FOOT }))
    expect(said(s).filter((x) => x === 'Minimums, minimums').length).toBe(1)
  })
})
