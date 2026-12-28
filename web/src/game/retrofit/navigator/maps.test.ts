// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, test } from 'vitest'
import type { Database, Waypoint } from '../../garmin/database'
import { geodesic } from '../../earth'
import type { World } from '../suite'
import { power, push, touch } from './index'
import { bench, type Bench, country, FIXES, from, HOME, planned, RECORDS } from './samples'
import { top } from './state'

const STILL = { grounded: true, speed: 0, true: 0, airspeed: 0, place: HOME, height: 0 }
const slide = (t: Bench, x: number, y: number, to: number) => {
  touch(t.u, t.s, t.w, t.k, x, y, 'down', 0)
  for (let i = 1; i <= 8; i++) touch(t.u, t.s, t.w, t.k, x + ((to - x) * i) / 8, y, 'move', 0)
  touch(t.u, t.s, t.w, t.k, to, y, 'up', 0)
}
const press = (t: Bench, x: number, y: number) => { touch(t.u, t.s, t.w, t.k, x, y, 'down', 0); touch(t.u, t.s, t.w, t.k, x, y, 'up', 0) }

describe('the map', () => {
  test('goes in and out by its keys and the inner knob', async () => {
    const t = bench(await country()), was = t.u.chart.range
    t.open('map')
    t.tap('In')
    expect(t.u.chart.range).toBeLessThan(was)
    t.tap('Out')
    t.tap('Out')
    expect(t.u.chart.range).toBeGreaterThan(was)
  })
  test('is moved by a finger, and put back by Back', async () => {
    const t = bench(await country())
    t.open('map')
    t.draw()
    slide(t, 500, 200, 580)
    expect(t.u.chart.middle).not.toBeNull()
    t.tap('Back')
    expect(t.u.chart.middle).toBeNull()
    expect(top(t.u).name).toBe('map')
    t.tap('Back')
    expect(top(t.u).name).toBe('home')
  })
  test('tells what lies under a finger, and makes a waypoint of it', async () => {
    const t = bench(await country())
    t.open('map')
    t.draw()
    press(t, 400, 240)
    expect(t.see()).toContain('BRG:')
    t.tap('Create Waypoint')
    t.tap('Create')
    expect(t.u.own).toHaveLength(1)
    expect(geodesic(t.u.own[0].place, t.s.flight.place).distance).toBeGreaterThan(5000)
  })
  test('shows the track up or the north, as set', async () => {
    const t = bench(await country())
    t.open('mapping', {}, 'Map')
    t.tap('Orientation')
    t.tap('choice North Up')
    expect(t.u.chart.up).toBe('north')
    t.open('map')
    expect(t.draw().words).toContain('NORTH UP')
  })
  test('has the plan pulled about by hand', async () => {
    const t = planned(bench(await country()))
    t.open('map')
    t.draw()
    t.tap('Menu')
    t.tap('Back')
    expect(top(t.u).name).toBe('map')
    t.draw()
    press(t, 400, 240)
    t.tap('Graphically Edit FPL')
    expect(t.see()).toContain('Done')
    t.tap('Cancel')
    expect(t.s.navigator.legs).toHaveLength(4)
  })
})

describe('waypoints', () => {
  test('an airport with its runways, frequencies and procedures', async () => {
    const t = bench(await country())
    t.open('waypoint', { kind: 'airport' })
    t.tap('spot LFBB') // the nearest to begin with
    t.type('LFAA')
    t.tap('Enter')
    expect(t.see()).toContain('Alphaville')
    t.tap('Runways')
    expect(t.draw().words).toEqual(expect.arrayContaining(['09 / 27', '8202FT x 148FT', 'Asphalt', 'Lighted']))
    t.tap('Frequencies')
    t.tap('station LFAA TOWER 118100000')
    t.tap('COM Standby')
    expect(t.s.radio.tuned.com1.standby).toBe(118100000)
    t.tap('Procedures')
    expect(t.see()).toContain('RNAV 27 GPS LPV')
    for (const tab of ['Preview', 'WX Data', 'NOTAMs', 'NRST VRPs', 'Info']) { t.tap(tab); expect(t.draw().depth).toBe(0) }
  })
  test('one is made, edited and deleted, and a temporary one goes with the power', async () => {
    const t = bench(await country())
    t.open('create', {})
    t.tap('User Identifier')
    t.type('CAMP')
    t.tap('Enter')
    t.tap('Create')
    expect(t.u.own.map((o) => [o.name, o.temporary])).toEqual([['CAMP', false]])
    expect(geodesic(t.u.own[0].place, t.s.flight.place).distance).toBeLessThan(1)
    t.tap('Delete')
    t.tap('OK')
    expect(t.u.own).toEqual([])
    t.open('create', {})
    t.tap('Temporary')
    t.tap('Create')
    expect(t.u.own).toHaveLength(1)
    power(t.u, t.s, false)
    power(t.u, t.s, true)
    expect(t.u.own).toEqual([])
  })
  test('the nearest of each kind, nearest first', async () => {
    const t = bench(await country()), order = (): string[] => [...t.see().matchAll(/spot (\w+)/g)].map((m) => m[1])
    t.open('near', { kind: 'airport' })
    expect(order()).toEqual(['LFBB', 'LFHH', 'LFAA'])
    t.open('near', { kind: 'fix' })
    expect(order().slice(0, 3)).toEqual(['CORAL', 'AWAYS', 'INTER'])
    t.open('near', { kind: 'vor' })
    expect(order()).toEqual(['ABC', 'ABX'])
    t.open('near', { kind: 'ndb' })
    expect(order()).toEqual(['LYO'])
    t.open('near', { kind: 'airspace' })
    t.tap('space LF-R44')
    expect(t.see()).toContain('9000FT')
  })
  test('found by name and by town', async () => {
    const t = bench(await country())
    t.open('search', {}, 'Search City')
    t.tap('Search City Name')
    t.type('BRAVO')
    t.tap('Enter')
    expect(t.see()).toContain('spot LFBB')
    t.open('search', {}, 'Search Name')
    t.tap('Search Facility Name')
    t.type('HOSP')
    t.tap('Enter')
    expect(t.see()).toContain('spot LFHH')
  })
})

describe('terrain and traffic', () => {
  test('alerting is inhibited, the protection reduced and heights called or not', async () => {
    const t = bench(await country())
    t.open('terrain')
    t.tap('Menu')
    t.tap('HTerrain Inhibit')
    expect(t.s.terrain.inhibited).toBe(true)
    expect(t.draw().words).toContain('TER INHB')
    t.tap('HTerrain Inhibit')
    t.tap('RP Mode')
    expect([t.s.terrain.inhibited, t.s.terrain.reduced]).toEqual([false, true])
    t.tap('ALT Callouts')
    t.tap('500 ft')
    expect(t.s.terrain.calls).not.toContain(500)
  })
  test('the test is for the ground, and runs once', async () => {
    const t = bench(await country())
    t.open('terrain')
    t.tap('Menu')
    expect(() => t.tap('Test HTerrain')).toThrow()
    const still = bench(t.w, STILL)
    still.open('terrain')
    still.tap('Menu')
    still.tap('Test HTerrain')
    expect(still.s.terrain.tested).toBe(still.s.time)
  })
  test('the receiver is put to rest and set to work', async () => {
    const t = bench(await country())
    t.open('traffic')
    t.tap('Menu')
    t.tap('On Scene')
    expect([t.s.scene, t.s.receiving]).toEqual([true, true])
    t.tap('ADS-B Status')
    expect(t.s.receiving).toBe(false)
  })
  test('an alert is muted: nothing of it is said any more, and the next one is', async () => {
    const t = bench(await country()), near = (identifier: string, way: number) => ({ identifier, place: { ...from(t.s.flight.place, way, 0.5), altitude: t.s.flight.place.altitude }, altitude: true, track: null, speed: 0, climb: 0 }), said = () => t.s.sounds.flatMap((x) => ('say' in x ? [x.say] : []))
    t.s.sounds = []
    t.f = { others: [near('ONE', 270)] }
    t.step(5)
    expect(said().filter((x) => x.startsWith('Traffic, '))).toHaveLength(1)
    t.s.sounds.push({ say: 'Five hundred' })
    t.tap('Mute Alert')
    expect(said()).toEqual(['Five hundred'])
    expect(t.s.sounds).toContainEqual({ hush: 'Traffic' })
    expect(t.u.silenced).toBe('ONE')
    t.f = { others: [near('ONE', 270), near('TWO', 255)] }
    t.step(5)
    expect(said().filter((x) => x.startsWith('Traffic, '))).toHaveLength(1)
  })
})

describe('planning', () => {
  test('a trip, the fuel for it, the air about and the satellites there', async () => {
    const t = bench(await country())
    t.open('trip')
    t.tap('To')
    t.type('NOVEL')
    t.tap('Enter')
    t.tap('Compute Data')
    const distance = geodesic(t.s.flight.place, FIXES.north.place).distance / 1852
    expect(t.see()).toContain(`${Math.round(distance * 10) / 10}NM`)
    t.open('fuel')
    t.tap('To')
    t.type('NOVEL')
    t.tap('Enter')
    t.tap('Compute Data')
    expect(t.see()).toContain('Fuel at NOVEL')
    t.open('air')
    t.tap('Compute Data')
    expect(t.see()).toContain('Density ALT')
    t.open('raim')
    t.tap('Waypoint Identifier')
    t.type('LFAA')
    t.tap('Enter')
    t.tap('Compute RAIM')
    t.step(30)
    expect(t.see()).toContain('RAIM Available')
  })
  test('the way down to an altitude', async () => {
    const t = planned(bench(await country()))
    t.open('descent')
    expect(t.see()).toContain('Time to TOD')
  })
  test('a checklist is done when all of it is', async () => {
    const t = bench(await country())
    t.open('checklist')
    expect(t.see()).toContain('Checklist is not complete')
    t.tap('item Seat belts')
    t.tap('item Fuel lever')
    expect(t.see()).toContain('Checklist is complete')
  })
})

describe('as the pilot has it', () => {
  test('every measure is shown as it is set', async () => {
    const t = bench(await country())
    t.open('units')
    for (const [name, one] of [['Altitude / Vertical Speed', 'Meters (m/mps)'], ['Distance / Speed', 'Kilometers (km/kph)']]) { t.tap(name); t.tap(`choice ${one}`) }
    t.open('squawk')
    expect(t.see()).toContain('1067M')
    t.open('near', { kind: 'airport' })
    expect(t.see()).toMatch(/spot LFBB \| 296° \| 24\.\dKM/)
    t.open('units')
    for (const [name, one, set] of [['Fuel', 'Pounds (lb)', 'pounds'], ['Pressure', 'Inches in Mercury (in)', 'inches'], ['Temperature', 'Fahrenheit (°F)', 'fahrenheit'], ['NAV Angle', 'True (°T)', 'true']]) { t.tap(name); t.tap(`choice ${one}`); expect(Object.values(t.u.settings.units)).toContain(set) }
  })
  test('the field beside the page shows what is chosen for it', async () => {
    const t = bench(await country())
    t.open('fields')
    t.tap('User Field 1')
    t.tap('Active Waypoint')
    expect(t.see()).not.toContain('ETE to Dest')
    t.tap('Restore Defaults')
    expect(t.see()).toContain('ETE to Dest')
  })
})

// a source of many airports, to see that nothing is cut off a list
test('a long list is scrolled to its end', async () => {
  const w = await country(), many: Waypoint[] = Array.from({ length: 60 }, (_, i) => ({ ...RECORDS.fixes[0], identifier: `F${String(i).padStart(4, '0')}`, place: from(HOME, i * 6, 5 + i / 4) }))
  const world: World = { ...w, database: Object.assign(Object.create(w.database!) as Database, { within: (place: typeof HOME, reach: number, kinds: readonly string[] = ['fix']) => (kinds.includes('fix') ? many : []).map((record) => ({ record, ...geodesic(place, record.place) })).filter((o) => o.distance < reach).sort((a, b) => a.distance - b.distance) }) }
  const t = bench(world)
  t.open('near', { kind: 'fix' })
  const last = [...t.see().matchAll(/spot (F\d+)/g)].map((m) => m[1]).pop()
  t.tap(`spot ${last}`)
  expect(top(t.u).name).toBe('waypoint')
  push(t.u, t.s, t.w, 'home', true)
  push(t.u, t.s, t.w, 'home', false)
  expect(top(t.u).name).toBe('home')
})
