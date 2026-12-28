// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { SR22, SR22T } from '../cirrus'
import { destination, type Place } from '../earth'
import { type Airport, Database } from '../garmin/database'
import midway from '../garmin/midway.json'
import * as plans from '../garmin/plan'
import { read } from '../garmin/records'
import { Relief } from '../garmin/terrain'
import * as displays from './display'
import type { Flight } from './flight'
import { D, FOOT, MILE } from './paint'
import { kit } from './pane'
import { flight, make, paper } from './testing'
import { begin, direct, edit, type Feature, LAYOUTS, step, type Unit, type World } from './unit'

const FIELD: Place = { latitude: 28.2014839 * D, longitude: -177.3813089 * D, altitude: 0 }
const at = (bearing: number, miles: number, feet: number): Place => ({ ...destination(FIELD, bearing * D, miles * MILE), altitude: feet * FOOT })
const database = new Database(read(midway))
const world = async (): Promise<World> => { await database.load(FIELD); return { database, relief: new Relief(() => ({ height: 0, water: true })), variation: () => 10 * D } }
const NOWHERE: World = { database: null, relief: null, variation: () => 0 }
const pass = (u: Unit, seconds: number, w: World, o: Partial<Flight> = {}) => { for (let t = 0; t < seconds - 0.05; t += 0.25) step(u, { ...u.flight, ...o }, w, 0.25) }
const arriving = (w: World, profile = SR22): Unit => {
  const other = { identifier: 'N1', place: at(200, 19, 3400), altitude: true, track: 1, speed: 60, climb: 0 }
  const u = begin(profile, flight({ place: at(200, 20, 3000), pressure: 3000 * FOOT, others: [other, { ...other, identifier: 'N2', place: at(200, 30, 9000), altitude: false, track: null }] }), 'M-OCHI', w)
  const airport = w.database?.within(FIELD, MILE, ['airport'])[0].record as Airport | undefined, way = airport?.procedures.find((p) => p.name === 'RNAV (GPS) RWY 6')
  if (airport && way) {
    edit(u, plans.load(plans.arrive(plans.depart(plans.fresh(), airport), airport), airport, way, way.transitions[0] ?? null))
    const leg = u.navigator.legs[0]
    direct(u, { identifier: leg.name, place: leg.place! }, { key: leg.key })
  }
  pass(u, 1, w)
  return u
}
// words draws both displays, and answers what they say. The canvas refuses a number that is none, and a state saved and not put back.
const words = (u: Unit, w: World): string[] => {
  const k = kit(make), all = [displays.primary, displays.map].map((draw) => { const p = paper(); draw(p.c, u, w, k); expect(p.depth()).toBe(0); return p.words.map((t) => t.text) }).flat()
  expect(all.filter((t) => /undefined|NaN|null|Infinity|\[object/.test(t))).toEqual([])
  return all
}
const FEATURES: Feature[] = ['map', 'traffic', 'terrain', 'weather', 'plan', 'chart', 'checklist', 'trip', 'weight', 'status', 'engine', 'electrical', 'ice']

describe('the displays', () => {
  it('draw every pane, at every range and in every orientation, with a flight plan and with nothing at all', async () => {
    for (const w of [await world(), NOWHERE])
      for (const feature of FEATURES) {
        const u = arriving(w, feature === 'engine' || feature === 'ice' ? SR22T : SR22)
        u.panes[1].feature = feature
        for (const up of ['north', 'track', 'heading'] as const)
          for (const inset of ['off', 'profile', 'plan', 'progress'] as const) {
            Object.assign(u.panes[1].chart, { up, inset, terrain: inset === 'plan' ? 'both' : 'relative', range: { off: 0.5, profile: 6, plan: 100, progress: 1000 }[inset] * MILE })
            words(u, w)
          }
      }
  })
  it('draw the flight display in every layout of its map, beside a pane, and alone in display backup', async () => {
    const w = await world()
    for (const [, layout] of LAYOUTS) { const u = arriving(w); u.settings.layout = layout; expect(words(u, w).includes('TAS: OPERATING')).toBe(true) } // on the third pane, at least
    const split = arriving(w), backup = arriving(w)
    split.split = true
    words(split, w)
    backup.backup = true
    words(backup, w)
  })
  it('mark a warning not yet acknowledged before the messages, and the messages after', async () => {
    const w = await world(), u = arriving(w)
    pass(u, 10, w, { supplies: { ...u.flight.supplies, fuel: [3, 3] } })
    const seen = () => { const all = new Set<string>(); for (let i = 0; i < 5; i++) { pass(u, 0.25, w); for (const t of words(u, w)) all.add(t) } return all }
    expect(seen().has('WARN')).toBe(true)
    for (const s of Object.values(u.crew.standing)) s.seen = true
    expect(seen().has('WARN')).toBe(false)
  })
  it('say that traffic warned of lies off the map', async () => {
    const w = await world(), u = arriving(w), p = u.panes[1].chart, close = { others: [{ identifier: 'N1', place: { ...destination(u.flight.place, 1, 0.5 * MILE), altitude: u.flight.place.altitude }, altitude: true, track: 1 + Math.PI, speed: 70, climb: 0 }] }
    p.range = 5 * MILE
    pass(u, 1, w, close)
    expect(words(u, w)).not.toContain('TA OFF SCALE')
    p.range = 250 * FOOT
    expect(words(u, w)).toContain('TA OFF SCALE')
  })
  it('draw with the engine stopped, on the ground, upside down and with the alignment lost', async () => {
    const w = await world()
    for (const o of [{ grounded: true, speed: 0, airspeed: 0, height: 0 }, { roll: Math.PI, pitch: 1.2 }, { airspeed: 0, attack: 0.6 }, { height: null }] as Partial<Flight>[]) { const u = arriving(w); pass(u, 1, w, o); words(u, w) }
    const u = arriving(w)
    pass(u, 1, w, { engine: { ...u.flight.engine, running: false, speed: 0, power: 0, flow: 0 } })
    words(u, w)
  })
})
