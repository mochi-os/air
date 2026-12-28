// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { SR22 } from '../cirrus'
import { destination, geodesic, type Place } from '../earth'
import { type Airport, Database } from '../garmin/database'
import midway from '../garmin/midway.json'
import { signed } from '../garmin/path'
import { read } from '../garmin/records'
import { Relief } from '../garmin/terrain'
import { Craft } from './craft'
import { D, FOOT, KNOT, MILE } from './paint'
import { choose, start, told } from './rescue'
import { begin, press, step, type Unit, type World } from './unit'
import { cut } from '../garmin/voice'

const source = read(midway)
const FIELD: Place = { latitude: 28.2014839 * D, longitude: -177.3813089 * D, altitude: 0 }
const world = async (): Promise<World> => {
  const database = new Database(source)
  await database.load(FIELD)
  return { database, relief: new Relief(() => ({ height: 0, water: true })), variation: () => 10 * D }
}
const from = (bearing: number, miles: number, feet: number): Place => ({ ...destination(FIELD, bearing * D, miles * MILE), altitude: feet * FOOT })
function run(u: Unit, c: Craft, w: World, seconds: number, until: () => boolean, watch?: () => void): void {
  const dt = 0.05
  for (let t = 0; t < seconds && !until(); t += dt) {
    step(u, c.flight, w, dt)
    c.fly(u.servo.hands, dt)
    watch?.()
  }
}
const said = (u: Unit) => u.sounds.flatMap((s) => ('say' in s ? [s.say] : []))
const rung = (u: Unit) => u.sounds.flatMap((s) => ('ring' in s ? [s.ring] : []))

describe('choosing an airport', () => {
  it('takes the runway into the wind, and none too short, too soft or without an approach', async () => {
    const w = await world(), c = new Craft(from(180, 40, 5000), 0, 140)
    c.more = { wind: { from: 70 * D, speed: 15 * KNOT } }
    const u = begin(SR22, c.flight, 'M-OCHI', w)
    expect(choose(u, w)?.end.name).toBe('06')
    u.flight = { ...u.flight, wind: { from: 250 * D, speed: 15 * KNOT } }
    expect(choose(u, w)?.end.name).toBe('24')
    const airport = w.database!.within(FIELD, MILE, ['airport'])[0].record as Airport, runway = airport.runways[0], whole = { ...runway }
    for (const change of [{ length: 1000 }, { width: 20 }, { surface: 'TURF' }]) {
      Object.assign(runway, change)
      expect(choose(u, w)).toBeNull()
      Object.assign(runway, whole)
    }
    u.flight = { ...u.flight, supplies: { ...u.flight.supplies, fuel: [2, 2] } }
    expect(choose(u, w)).toBeNull()
  })
})

describe('Safe Return', () => {
  for (const [name, bearing, miles, feet, heading] of [['from the south', 180, 25, 6000, 0], ['from low in the north-east, flying away', 40, 12, 900, 40], ['from over the field', 0, 0.5, 9000, 200]] as const)
    it(`lands and stops on the runway ${name}`, async () => {
      const w = await world(), c = new Craft(from(bearing, miles, feet), heading * D, 140, 3 * 0.3048 * 3)
      const u = begin(SR22, c.flight, 'M-OCHI', w)
      start(u, 'switch')
      const seen = new Set<string>(), rolling = new Set<string>()
      run(u, c, w, 60, () => u.rescue?.phase === 'flying')
      const before = rung(u).length
      run(u, c, w, 4500, () => u.rescue?.phase === 'stopped', () => { const t = told(u); if (t) seen.add(t.lateral.replace(/\d+/, '#')); if (t && u.rescue?.phase === 'rolling') rolling.add(`${t.remaining} ${t.under}`) })
      expect(u.rescue?.phase).toBe('stopped')
      const goal = u.rescue!.goal!, end = goal.runway.ends.find((e) => e.name === goal.end.name)!
      const g = geodesic(end.place, c.place), a = signed(g.bearing - end.bearing)
      expect(Math.abs(g.distance * Math.sin(a))).toBeLessThan(8)
      expect(g.distance * Math.cos(a)).toBeGreaterThan(150)
      expect(g.distance * Math.cos(a)).toBeLessThan(goal.runway.length)
      expect(c.worst.sink).toBeLessThan(1.5)
      expect(c.worst.bank).toBeLessThan(33 * D)
      expect(c.worst.load).toBeLessThan(0.6)
      expect(rung(u).slice(before).filter((r) => r === 'altitude' || r === 'message')).toEqual([]) // it leaves its height for the runway, and none of the pilot's chimes tells of it
      expect(u.radio.code).toBe('7700')
      expect(said(u).filter((s) => s === 'Emergency autoland activating')).toHaveLength(3)
      expect(seen.has('Aligning with Runway')).toBe(true)
      // down the runway it has no way left to it, and says no longer time than it did over its start
      expect([...rolling].filter((s) => !/^0 (LANDING IN LESS THAN 1 MINUTE|Informing Air Traffic Control)$/.test(s))).toEqual([])
      expect(rolling.size).toBeGreaterThan(0)
      // its radio calls, every word of them recorded, and the last that it has stopped
      run(u, c, w, 1, () => false)
      expect(said(u).flatMap((s) => cut(s).lost)).toEqual([])
      expect(said(u).filter((s) => /^Mayday.* mike oscar charlie hotel india, pilot incapacitation, .+ miles? \w+ of Henderson Field, landing runway (zero six|two four)( in .+ minutes?)?$/.test(s)).length).toBeGreaterThan(1)
      expect(said(u).filter((s) => /^mike .*emergency autoland, stopped on runway (zero six|two four), Henderson Field$/.test(s))).toHaveLength(1)
    }, 120000)
  it("holds back a message's chime while it flies, and keeps the message", async () => {
    const w = await world(), c = new Craft(from(180, 25, 6000), 0, 140)
    const heard = (saved: boolean) => {
      const u = begin(SR22, c.flight, 'M-OCHI', w)
      if (saved) start(u, 'switch')
      run(u, c, w, 40, () => false)
      expect(u.rescue?.phase).toBe(saved ? 'flying' : undefined)
      u.sounds = []
      u.notices.push({ words: 'CHANGE TANKS', every: 0, next: u.time })
      step(u, c.flight, w, 0.05)
      expect(u.messages['notice CHANGE TANKS']).toBeDefined()
      return rung(u)
    }
    expect(heard(false)).toContain('message')
    expect(heard(true)).toEqual([])
  })
  it('is let go by the autopilot key, and leaves the aircraft to the pilot', async () => {
    const w = await world(), c = new Craft(from(180, 25, 6000), 0, 140)
    const u = begin(SR22, c.flight, 'M-OCHI', w)
    start(u, 'switch')
    run(u, c, w, 40, () => false)
    expect(u.rescue?.phase).toBe('flying')
    expect(u.servo.hands.whole).toBe(true)
    press(u, 'AP')
    run(u, c, w, 1, () => false)
    expect(u.rescue?.phase).toBe('over')
    expect(u.servo.hands.whole).toBe(false)
    run(u, c, w, 62, () => false)
    expect(u.rescue).toBeNull()
  })
})
