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
import { cut } from '../garmin/voice'
import { Craft } from './craft'
import type { Flight } from './flight'
import { D, FOOT, INCH, KNOT, MILE, MINUTE } from './paint'
import { flight } from './testing'
import { aim, ahead, altitude, advice, begin, check, course, direct, edit, face, final, finished, heading, indicated, keys, level, minimum, navigate, nearest, observe, press, proven, range, release, scroll, sense, setting, softkey, standard, step, tells, type Unit, type World, trimmed } from './unit'

const FIELD: Place = { latitude: 28.2014839 * D, longitude: -177.3813089 * D, altitude: 0 }
const at = (bearing: number, miles: number, feet: number): Place => ({ ...destination(FIELD, bearing * D, miles * MILE), altitude: feet * FOOT })
const world = async (ground = 0): Promise<World> => {
  const database = new Database(read(midway))
  await database.load(FIELD)
  return { database, relief: new Relief(() => ({ height: ground, water: false })), variation: () => 10 * D }
}
const EMPTY: World = { database: null, relief: null, variation: () => 10 * D }
const unit = (o: Partial<Flight> = {}, w = EMPTY, profile = SR22) => begin(profile, flight({ setting: 101325, ...o }), 'M-OCHI', w)
const pass = (u: Unit, seconds: number, w = EMPTY, o: Partial<Flight> = {}) => { for (let t = 0; t < seconds - 0.05; t += 0.1) step(u, { ...u.flight, ...o }, w, 0.1) }
const said = (u: Unit) => u.sounds.flatMap((s) => ('say' in s ? [s.say] : []))
const rung = (u: Unit) => u.sounds.flatMap((s) => ('ring' in s ? [s.ring] : []))
const key = (u: Unit, word: string) => {
  const n = keys(u).findIndex((k) => k?.key.words.join(' ') === word)
  if (n < 0) throw new Error(`no key ${word} among ${keys(u).map((k) => k?.key.words.join(' ')).join(', ')}`)
  softkey(u, n)
}

describe('the altimeter', () => {
  it('reads higher by the pressure set, a thousand feet or so an inch', () => {
    const low = indicated(3000 * FOOT, 101325 - INCH) / FOOT, high = indicated(3000 * FOOT, 101325) / FOOT
    expect(high).toBeCloseTo(3000, 6)
    expect(high - low).toBeGreaterThan(900)
    expect(high - low).toBeLessThan(970)
  })
  it('is set a hundredth at a time, and goes to standard and back to what was set meanwhile', () => {
    const u = unit()
    setting(u, 3)
    expect(u.baro.pressure / INCH).toBeCloseTo(29.95, 3)
    standard(u)
    setting(u, -10)
    expect(u.baro.standard).toBe(true)
    expect(u.baro.pressure / INCH).toBeCloseTo(29.95, 3)
    standard(u)
    expect(u.baro.pressure / INCH).toBeCloseTo(29.85, 3)
    u.settings.hectopascals = true
    setting(u, 1)
    expect(u.baro.pressure / 100).toBeCloseTo(1012, 3)
  })
})

describe('what is heard of', () => {
  const count = (list: string[], one: string) => list.filter((x) => x === one).length
  const fresh = (u: Unit) => { u.sounds.length = 0 }

  it('a stall: a horn and the words, for as long as it lasts, the words first of all that waits', () => {
    const u = unit()
    pass(u, 6, EMPTY, { stalling: true })
    expect(count(said(u), 'Stall, stall, stall')).toBe(3)
    expect(u.sounds.filter((s) => 'say' in s && s.say.startsWith('Stall')).every((s) => 'first' in s && s.first)).toBe(true)
    expect(count(rung(u), 'stall')).toBeGreaterThanOrEqual(9)
    expect(rung(u)).not.toContain('warning') // the horn is its alert's sound
    fresh(u)
    pass(u, 6, EMPTY, { stalling: false })
    expect(rung(u)).not.toContain('stall')
    expect(said(u)).toEqual([])
  })
  it('a warning: a chime until it is acknowledged in the air, one on the ground, and one of a caution', () => {
    const hot = (u: Unit, grounded: boolean) => ({ grounded, engine: { ...u.flight.engine, oil: { ...u.flight.engine.oil, pressure: 5 } } })
    for (const [grounded, least, most] of [[false, 4, 6], [true, 1, 1]] as const) {
      const u = unit()
      pass(u, 22, EMPTY, hot(u, grounded)) // the oil's warning waits ten seconds of them
      expect(face(u, EMPTY).alerts.some((a) => a.level === 'warning')).toBe(true)
      expect(count(rung(u), 'warning')).toBeGreaterThanOrEqual(least)
      expect(count(rung(u), 'warning')).toBeLessThanOrEqual(most)
      expect(count(rung(u), 'caution')).toBeLessThanOrEqual(1)
      key(u, 'WARNING') // what the alerts' key reads meanwhile
      fresh(u)
      pass(u, 6, EMPTY, hot(u, grounded))
      expect(rung(u)).not.toContain('warning')
    }
  })
  it('a planned descent: called a minute before it begins and a minute before it ends, once each, on the path or a little off it', () => {
    const way = (3000 * FOOT) / Math.tan(3 * D), plan = plans.point(plans.point(plans.fresh(), 'AAA', at(0, 0, 0)), 'BBB', at(0, 30, 0))
    for (const off of [-3, 0, 3]) {
      const u = unit({ place: at(180, 1, 5000), pressure: 5000 * FOOT, track: 0, speed: 60 }), called: number[] = []
      edit(u, plans.amend(plan, plan.enroute[1].key, { chosen: { rule: 'at', altitude: 2000 * FOOT }, angle: 3 * D }))
      direct(u, { identifier: 'BBB', place: at(0, 30, 0) })
      // along the line at 60 m/s: level to where the path begins, and down it from there, swinging a little about it
      for (let gone = 0; gone < 30 * MILE; gone += 60) {
        const left = 30 * MILE - gone, high = 2000 * FOOT + Math.min(3000 * FOOT, left * Math.tan(3 * D) + off * Math.cos(gone / 300))
        fresh(u)
        pass(u, 1, EMPTY, { place: { ...at(0, gone / MILE, 0), altitude: high }, pressure: high })
        if (said(u).includes('Vertical track')) called.push(left)
      }
      expect(called, String(off)).toHaveLength(2)
      expect(Math.abs(called[0] - way - 3600)).toBeLessThan(130)
      expect(Math.abs(called[1] - 3600)).toBeLessThan(130)
    }
  })
  it('the autopilot let go: three seconds by hand, on until the red button by itself, and never of the yaw damper alone', () => {
    const by = (go: (u: Unit) => void, seconds: number) => { const u = unit(); press(u, 'AP'); pass(u, 1); fresh(u); go(u); pass(u, seconds); return u }
    const hand = by((u) => press(u, 'AP'), 9)
    expect([4, 5]).toContain(count(rung(hand), 'disconnect'))
    const alone = by(trimmed, 9)
    expect(count(rung(alone), 'disconnect')).toBeGreaterThan(10)
    fresh(alone)
    release(alone)
    pass(alone, 5)
    expect(rung(alone)).not.toContain('disconnect')
  })
  it('the airspeed falling to the least the autopilot flies at: once as its trend gets there, then every five seconds while it holds the height', () => {
    const u = unit()
    press(u, 'AP')
    press(u, 'ALT')
    pass(u, 2)
    fresh(u)
    const slow = sense(u).protect.slow
    pass(u, 1, EMPTY, { airspeed: slow + 12 * KNOT, quickening: 0 })
    expect(said(u)).toEqual([])
    pass(u, 3, EMPTY, { airspeed: slow + 5 * KNOT, quickening: -1.5 * KNOT })
    expect(said(u)).toEqual(['Airspeed'])
    fresh(u)
    const spoken: string[] = []
    pass(u, 21, EMPTY, { airspeed: slow - 4 * KNOT, quickening: 0, stalling: true, lift: 0.9 })
    spoken.push(...said(u).filter((x) => x === 'Airspeed'))
    expect(u.director.guard).toBe('slow')
    expect(spoken.length).toBeGreaterThanOrEqual(4)
    expect(spoken.length).toBeLessThanOrEqual(5)
    release(u)
    fresh(u)
    pass(u, 11)
    expect(said(u)).not.toContain('Airspeed')
  })
  it('an automatic descent: the chime for as long as it goes on', () => {
    const high = 22000 * FOOT, u = unit({ place: at(0, 0, 22000), pressure: high })
    press(u, 'AP')
    pass(u, 1)
    u.idle = 1000 // nobody has touched it
    u.descent = u.time
    pass(u, 2)
    for (const s of Object.values(u.crew.standing)) s.seen = true // no alert chimes for itself
    fresh(u)
    pass(u, 10)
    expect(u.descent).not.toBeNull()
    expect(count(rung(u), 'warning')).toBeGreaterThanOrEqual(3)
    fresh(u)
    u.idle = 0
    pass(u, 0.3)
    expect(u.descent).toBeNull()
    fresh(u)
    pass(u, 6)
    expect(rung(u)).not.toContain('warning')
  })
  it('the ground the terrain warnings know: lost, found again, and none at all', async () => {
    const w = await world(), u = unit({ place: at(0, 5, 3000) }, w)
    while (w.relief!.fill(at(0, 5, 0), 12 * MILE, 0, 1e6));
    direct(u, { identifier: 'BBB', place: at(90, 30, 0) })
    pass(u, 2, w)
    expect(u.cry).toEqual([])
    expect(face(u, w).course!.across).not.toBeNull()
    fresh(u)
    pass(u, 8, w, { position: false })
    expect(said(u)).toEqual(['TAWS not available'])
    expect(u.cry.map((c) => c.words)).toEqual(['TAWS N/A'])
    expect(Object.values(u.messages).map((m) => m.title)).toEqual(expect.arrayContaining(['GPS NAV LOST', 'SURFACEWATCH FAIL']))
    expect(face(u, w).course!.across).toBeNull()
    pass(u, 8, w, { position: true })
    expect(said(u)).toEqual(['TAWS not available', 'TAWS available'])
    expect(u.cry).toEqual([])
    const none = unit()
    pass(none, 8)
    expect(said(none)).toEqual(['TAWS system failure'])
    expect(none.cry.map((c) => c.words)).toEqual(['TAWS FAIL'])
  })
  it("the terrain warnings' own test: a chime when it is passed", async () => {
    const w = await world(), u = unit({ place: at(0, 5, 3000) }, w)
    while (w.relief!.fill(at(0, 5, 0), 12 * MILE, 0, 1e6));
    pass(u, 1, w)
    fresh(u)
    proven(u)
    pass(u, 1, w)
    expect(u.cry.map((c) => c.words)).toEqual(['TAWS TEST'])
    expect(rung(u)).toEqual([])
    pass(u, 6, w)
    expect(rung(u)).toEqual(['message'])
    expect(u.cry).toEqual([])
  })
  it('a take-off from beside the runway: a taxiway, unless it is inhibited', async () => {
    const w = await world(), field = w.database!.nearest(FIELD, ['airport'], 1)[0].record as Airport, end = field.runways[0].ends[0]
    const place = destination(destination(end.place, end.bearing, 900), end.bearing + Math.PI / 2, 150)
    for (const inhibited of [false, true]) {
      const u = unit({ place, grounded: true, height: 0, speed: 1, airspeed: 0, heading: end.bearing, track: end.bearing }, w)
      u.settings.unwatched = inhibited
      pass(u, 1, w)
      fresh(u)
      pass(u, 6, w, { speed: 6, engine: { ...u.flight.engine, power: 1 } })
      expect(count(said(u), 'Taxiway')).toBe(inhibited ? 0 : 1)
      expect(face(u, w).surface?.call?.words ?? null).toBe(inhibited ? null : 'TWY TAKEOFF')
      expect(face(u, w).alerts.some((a) => a.words === 'SFC WATCH INHIB')).toBe(inhibited)
    }
  })
})

describe('the panel knobs', () => {
  it('turn the heading bug by degrees and bring it to the nose', () => {
    const u = unit({ heading: 250 * D })
    heading(u, 125)
    expect(u.chosen.heading / D).toBeCloseTo(5, 6)
    ahead(u)
    expect(u.chosen.heading / D).toBeCloseTo(240, 6)
  })
  it('choose an altitude by whole hundreds, and by tens where pushed', () => {
    const u = unit({ pressure: 3048 * FOOT })
    pass(u, 0.1)
    level(u)
    expect(u.chosen.altitude! / FOOT).toBeCloseTo(3050, 6)
    altitude(u, 1)
    expect(u.chosen.altitude! / FOOT).toBeCloseTo(3100, 6)
    altitude(u, 1)
    level(u)
    altitude(u, -1)
    expect(u.chosen.altitude! / FOOT).toBeCloseTo(3000, 6)
  })
  it('take the needle round the three sources, letting go a course being followed', () => {
    const u = unit()
    edit(u, plans.point(plans.point(plans.fresh(), 'AAA', at(0, 5, 0)), 'BBB', at(0, 50, 0)))
    direct(u, { identifier: 'BBB', place: at(0, 50, 0) })
    press(u, 'NAV')
    expect(u.director.on).toBe(true)
    navigate(u)
    expect(u.source).toBe('nav1')
    expect(u.director.lateral).toBe('ROL')
    navigate(u)
    navigate(u)
    expect(u.source).toBe('gps')
    course(u, 5)
    expect(u.navigator.observed).toBeNull()
  })
})

describe('the softkeys', () => {
  it('go down a level and come back by themselves after 45 seconds', () => {
    const u = unit()
    key(u, 'PFD Settings')
    key(u, 'Other PFD Settings')
    key(u, 'Wind')
    expect(u.menu.name).toBe('wind')
    key(u, 'Off')
    expect(u.settings.wind).toBe(0)
    pass(u, 44)
    expect(u.menu.name).toBe('wind')
    pass(u, 2)
    expect(u.menu.name).toBe('top')
  })
  it.each([['full', 12, 10], ['split', 7, 5], ['in display backup', 7, 5]] as const)('lead out of every level, and every key that is lit does something: %s', (mode, count, back) => {
    const seen = new Set<string>(['top']), left = ['top']
    while (left.length) {
      const u = unit()
      u.settings.layout = 'rose'
      u.split = mode === 'split'
      u.backup = mode === 'in display backup'
      u.menu = { name: left.pop() as Unit['menu']['name'], since: 0 }
      const all = keys(u)
      expect(all).toHaveLength(count)
      if (u.menu.name !== 'top') expect(all[back]?.key.words[0]).toBe('Back')
      expect(all[count - 1]).toBe(null) // where the alerts' key stands
      for (const k of all) {
        if (!k || k.key.off) continue
        expect(!!k.press || !!k.open).toBe(true)
        if (k.open && !seen.has(k.open)) { seen.add(k.open); left.push(k.open) }
      }
    }
    expect(seen.size).toBe(mode === 'full' ? 14 : 17)
  })
  it('put a pane on the flight display, which takes its own map away', () => {
    const u = unit()
    u.settings.layout = 'inset'
    key(u, 'PFD Settings')
    key(u, 'PFD Mode')
    expect(u.split).toBe(true)
    expect(u.settings.layout).toBe('off')
    u.menu.name = 'top'
    key(u, 'Traffic')
    expect(u.panes[0].feature).toBe('traffic')
    u.settings.layout = 'rose' // the one on the compass may stand beside it, at a range of its own
    const beside = u.panes[0].chart.range, own = u.inset.chart.range
    key(u, 'PFD Map Settings')
    expect(keys(u).filter(Boolean).map((k) => k!.key.words.join(' '))).toEqual(['HSI Map Layout', 'Map Range -', 'Map Range +', 'Map Overlays', 'Back'])
    key(u, 'Map Range +')
    expect([u.panes[0].chart.range, u.inset.chart.range > own]).toEqual([beside, true])
  })
  it('tell of the worst alert on the last of them, which acknowledges it', () => {
    for (const split of [false, true]) {
      const u = unit(), last = split ? 6 : 11, tones = new Set<string | undefined>()
      u.split = split
      const told = () => keys(u)[last]?.key.words[0]
      expect(told()).toBeUndefined()
      for (const [words, level] of [['ONE', 'advisory'], ['TWO', 'caution'], ['THREE', 'warning']] as const) u.crew.standing[words] = { level, text: '', raised: 0, clear: null, seen: false }
      for (u.time = 0; u.time < 1; u.time += 0.25) tones.add(keys(u)[last]?.key.tone)
      expect([...tones]).toEqual(['warning', undefined]) // it flashes
      for (const words of ['WARNING', 'CAUTION', 'ALERTS']) {
        expect(told()).toBe(words)
        softkey(u, last)
      }
      expect(told()).toBeUndefined()
      expect(Object.values(u.crew.standing).every((s) => s.seen)).toBe(true)
    }
  })
})

describe('the plan', () => {
  it('is flown direct, and the course is chosen by OBS', () => {
    const u = unit({ place: at(180, 20, 3000), track: 0, speed: 60 })
    direct(u, { identifier: 'HOME', place: FIELD })
    const f = face(u, EMPTY)
    expect(f.to?.name).toBe('HOME')
    expect(f.to?.direct).toBe(true)
    expect(f.to!.distance / MILE).toBeCloseTo(20, 1)
    expect(f.course!.course / D).toBeCloseTo(350, 0) // magnetic, ten east
    observe(u)
    course(u, 10)
    expect(face(u, EMPTY).course!.held).toBe('OBS')
    expect(Math.sin(face(u, EMPTY).course!.course)).toBeCloseTo(0, 2)
    observe(u)
    expect(face(u, EMPTY).course!.held).toBeNull()
  })
  it('gives an approach its path down, shown and followed', async () => {
    const w = await world(), airport = w.database!.within(FIELD, MILE, ['airport'])[0].record as Airport
    const u = unit({ place: at(248.6, 4, 1300), heading: 68.6 * D, track: 68.6 * D, speed: 50, pressure: 1300 * FOOT, height: 1290 * FOOT }, w)
    edit(u, plans.load(plans.fresh(), airport, airport.procedures.find((p) => p.name === 'RNAV (GPS) RWY 6')!))
    const leg = u.navigator.legs.find((l) => l.role === 'missed')!
    direct(u, { identifier: leg.name, place: leg.place! }, { key: leg.key })
    pass(u, 0.2, w)
    expect(final(u)?.name).toBe('06')
    const s = sense(u)
    expect(s.glide?.kind).toBe('GP')
    expect(s.glide!.climb / MINUTE).toBeCloseTo((-50 * Math.tan(3 * D)) / MINUTE, 0)
    expect(face(u, w).glide?.deviation).not.toBeNull()
    press(u, 'APR')
    expect(u.director.lateral).toBe('GPS')
  })
  it('tells of a turn ten seconds before it', () => {
    const u = unit({ place: at(180, 5, 3000), track: 0, speed: 60 })
    edit(u, plans.point(plans.point(plans.point(plans.fresh(), 'A', at(180, 10, 0)), 'B', at(0, 1, 0)), 'C', at(80, 10, 0)))
    direct(u, { identifier: 'B', place: at(0, 1, 0) })
    const words: string[] = []
    for (let miles = -4.9; miles < 1; miles += 0.03) {
      u.flight = { ...u.flight, place: at(miles < 0 ? 180 : 0, Math.abs(miles), 3000) }
      step(u, u.flight, EMPTY, 0.1)
      words.push(...advice(u))
    }
    expect(words.some((x) => /^Turn right to \d{3}° in \d+ seconds?$/.test(x))).toBe(true)
  })
})

describe('what it calls out', () => {
  it('is the minimums once, on the way down, and not again until it is set anew', () => {
    const u = unit({ pressure: 700 * FOOT })
    u.minimums = { kind: 'baro', altitude: 500 * FOOT, temperature: 15, stage: 'waiting' }
    for (const feet of [700, 600, 510, 490, 400, 560, 480]) pass(u, 0.3, EMPTY, { pressure: feet * FOOT })
    expect(said(u).filter((s) => s === 'Minimums, minimums')).toHaveLength(1)
  })
  it('raises a cold day\'s minimum by what the altimeter overreads', () => {
    const u = unit()
    u.minimums = { kind: 'temperature', altitude: 1000 * FOOT, temperature: -25, stage: 'waiting' }
    expect(minimum(u) / FOOT).toBeGreaterThan(1150)
    expect(minimum(u) / FOOT).toBeLessThan(1180)
    u.minimums.temperature = 20
    expect(minimum(u) / FOOT).toBeCloseTo(1000, 6)
  })
  it('is an altitude left by two hundred feet, once it has been held', () => {
    const u = unit({ pressure: 4000 * FOOT })
    altitude(u, 0)
    u.chosen.altitude = 3000 * FOOT
    pass(u, 0.3, EMPTY, { pressure: 3500 * FOOT })
    pass(u, 0.3, EMPTY, { pressure: 3010 * FOOT })
    expect(rung(u)).not.toContain('altitude')
    pass(u, 0.3, EMPTY, { pressure: 3230 * FOOT })
    expect(rung(u).filter((r) => r === 'altitude')).toHaveLength(1)
  })
  it('is a timer that has run out, which then counts on', () => {
    const u = unit()
    Object.assign(u.timers[0], { count: 2, up: false, running: true })
    pass(u, 5)
    expect(Object.values(u.messages).map((m) => m.title)).toContain('TIMER EXPIRD')
    expect(u.timers[0].count).toBeCloseTo(3, 0)
  })
  it('names the danger by its kind', () => {
    const danger = { place: null, height: 0 }
    expect(tells({ ...danger, kind: 'impact', threat: 'wire', level: 'warning' })).toEqual({ cry: 'PULL UP', over: 'WIRE AHEAD - PULL-UP', words: 'Wire ahead, pull up; wire ahead, pull up' })
    expect(tells({ ...danger, kind: 'clearance', threat: 'terrain', level: 'caution' }).words).toBe('Caution, terrain; caution, terrain')
  })
  it('warns of ground ahead', async () => {
    const w = await world(1000)
    w.relief!.fill(at(0, 60, 0), 12 * MILE, 0, 1e6)
    while (w.relief!.fill(at(0, 60, 0), 12 * MILE, 0, 1e6));
    const u = unit({ place: at(0, 60, 0.001), pressure: 3300 * FOOT, height: null, heading: 0, track: 0, climb: -8, speed: 70 }, w)
    u.flight.place = { ...at(0, 60, 0), altitude: 1080 }
    pass(u, 12, w)
    expect(u.cry.length).toBeGreaterThan(0)
    expect(said(u).join(' ')).toMatch(/errain|Pull up|Sink rate/)
  })
  it('has all that the terrain alerts say', () => {
    for (const kind of ['impact', 'clearance', 'descent', 'premature', 'sink', 'call'] as const)
      for (const threat of ['terrain', 'obstacle', 'wire'] as const)
        for (const level of ['warning', 'caution'] as const) {
          const { words } = tells({ kind, threat, level, place: null, height: 0 })
          expect(cut(words), words).toMatchObject({ lost: [] })
          expect(cut(words).clips.length, words).toBeGreaterThan(0)
        }
  })
})

describe('a pilot flying by hand', () => {
  it('is leaned on past 45 degrees of bank, and not under 200 ft or with the red button held', () => {
    const u = unit({ roll: 50 * D })
    pass(u, 0.3)
    expect(u.servo.hands.whole).toBe(false)
    expect(u.servo.hands.roll).toBeLessThan(-0.1)
    pass(u, 0.3, EMPTY, { roll: 35 * D })
    expect(u.servo.hands.roll).toBeLessThan(0)
    pass(u, 0.3, EMPTY, { roll: 29 * D })
    expect(u.servo.hands.roll).toBe(0)
    pass(u, 0.3, EMPTY, { roll: 50 * D, height: 40 })
    expect(u.servo.hands.roll).toBe(0)
    u.servo.held = true
    pass(u, 0.3, EMPTY, { roll: 50 * D, height: 1000 })
    expect(u.servo.hands.roll).toBe(0)
  })
  it('who leans on it for more than 24 seconds of two minutes finds the autopilot in', () => {
    const u = unit({ roll: 50 * D })
    pass(u, 23)
    expect(u.director.autopilot).toBe(false)
    pass(u, 4)
    expect(u.director.autopilot).toBe(true)
    expect(u.director.lateral).toBe('LVL')
    expect(said(u)).toContain('Engaging autopilot')
  })
})

describe('the autopilot', () => {
  it('flies a heading and an altitude through the controls, and lets go at the red button', () => {
    const c = new Craft(at(0, 40, 4000), 0, 130), u = begin(SR22, c.flight, 'M-OCHI', EMPTY)
    const fly = (seconds: number) => { for (let t = 0; t < seconds; t += 0.05) { step(u, c.flight, EMPTY, 0.05); c.fly(u.servo.hands, 0.05) } }
    press(u, 'AP')
    press(u, 'HDG')
    ahead(u)
    heading(u, 90)
    u.chosen.altitude = 5000 * FOOT
    press(u, 'VS')
    u.director.climb = 500 * MINUTE
    fly(240)
    expect(c.heading / D).toBeCloseTo(90, 0)
    expect(Math.abs(c.place.altitude / FOOT - 5000)).toBeLessThan(40)
    expect(c.worst.bank / D).toBeLessThan(30)
    release(u)
    fly(1)
    expect(u.director.autopilot).toBe(false)
    expect(u.servo.hands.whole).toBe(false)
  })
  it('runs the trim until it holds nothing itself, and lets go without a jump', () => {
    const c = new Craft(at(0, 40, 4000), 0, 150), u = begin(SR22, c.flight, 'M-OCHI', EMPTY)
    let ran = 0
    const fly = (seconds: number) => { for (let t = 0; t < seconds; t += 0.05) { step(u, c.flight, EMPTY, 0.05); ran += Math.abs(u.servo.hands.trim); c.fly(u.servo.hands, 0.05) } }
    press(u, 'AP')
    press(u, 'ALT')
    fly(20)
    c.power -= 0.2 // slower, which wants more of the stick aft
    ran = 0
    fly(90)
    expect(ran).toBeGreaterThan(0)
    expect(Math.abs(u.servo.hands.pitch)).toBeLessThan(0.02)
    expect(face(u, EMPTY).trim).toBeNull()
    const pitch = c.pitch
    release(u)
    fly(5)
    expect(u.servo.hands).toMatchObject({ pitch: 0, trim: 0 })
    expect(Math.abs(c.pitch - pitch) / D).toBeLessThan(2)
  })
  it('says which way the elevator is held where its trim does not answer, and red where the motor is dead', () => {
    const c = new Craft(at(0, 40, 4000), 0, 150), u = begin(SR22, c.flight, 'M-OCHI', EMPTY)
    const fly = (seconds: number) => { for (let t = 0; t < seconds; t += 0.05) { step(u, c.flight, EMPTY, 0.05); c.fly({ ...u.servo.hands, trim: 0 }, 0.05) } }
    press(u, 'AP')
    press(u, 'ALT')
    c.trim = u.flight.trim
    fly(20)
    expect(face(u, EMPTY).trim).toBeNull()
    c.trim -= 0.3 // out of trim, nose heavy
    fly(30)
    expect(face(u, EMPTY).trim).toBe('↑ELE')
    c.more = { trimming: false }
    fly(1)
    expect(face(u, EMPTY).trim).toBe('PTRM')
  })
  it('is let go by the trim switch, which warns until the red button', () => {
    const u = unit()
    press(u, 'AP')
    pass(u, 1)
    expect(u.director.autopilot).toBe(true)
    trimmed(u)
    pass(u, 1)
    expect(u.director.autopilot).toBe(false)
    expect(u.director.notice).toMatchObject({ what: 'autopilot', automatic: true })
    release(u) // which takes the yaw damper too, and says so
    expect(u.director.notice).toMatchObject({ what: 'damper', automatic: false })
    release(u)
    expect(u.director.notice).toBeNull()
  })
  it('steers with the rudder toward the ball', () => {
    for (const slip of [0.05, -0.05]) {
      const u = unit()
      press(u, 'AP')
      pass(u, 2, EMPTY, { slip })
      expect(Math.sign(u.servo.hands.yaw)).toBe(Math.sign(slip))
    }
  })
})

describe('a pilot who answers nothing', () => {
  const idle = (feet: number, minutes: number, profile = SR22T) => {
    const u = unit({ pressure: feet * FOOT, height: null }, EMPTY, profile)
    press(u, 'AP')
    u.idle = minutes * 60 - 1
    return u
  }
  it('is asked, warned, and taken down from a height at the highest speed', () => {
    const u = idle(25000, 5)
    pass(u, 2)
    expect(face(u, EMPTY).alerts.map((a) => a.words)).toContain('ARE YOU ALERT?')
    pass(u, 60)
    expect(face(u, EMPTY).alerts.map((a) => a.words)).toContain('HYPOXIA ALERT')
    pass(u, 121)
    expect(u.descent).not.toBeNull()
    expect(u.chosen.altitude! / FOOT).toBeCloseTo(14000, 6)
    expect(u.director.vertical).toBe('FLC')
    pass(u, 1, EMPTY, { pressure: 14900 * FOOT })
    expect(u.rescue?.phase).toBe('warning')
  })
  it('is given up to Safe Return lower down, and any key brings the count back', () => {
    const u = idle(5000, 27)
    pass(u, 100)
    press(u, 'HDG')
    pass(u, 1.5) // an alert outlasts its cause by a second
    expect(face(u, EMPTY).alerts.map((a) => a.words)).not.toContain('ARE YOU ALERT?')
    const v = idle(5000, 27)
    pass(v, 183)
    expect(v.rescue?.phase).toBe('warning')
  })
})

describe('the rest', () => {
  it('ticks a checklist off and goes on to the next', () => {
    const u = unit(), items = u.profile.lists[0].items.length
    for (let i = 0; i < items; i++) check(u)
    expect(finished(u, 0)).toBe(true)
    check(u)
    expect(u.checklist.list).toBe(1)
    expect(u.checklist.item).toBe(0)
    check(u)
    scroll(u, -1)
    check(u)
    expect(finished(u, 1)).toBe(false)
  })
  it('lists the nearest airports with the runway asked for', async () => {
    const w = await world(), u = unit({ place: at(0, 30, 3000) }, w)
    expect(nearest(u, w)[0].airport.identifier).toBe('PMDY')
    u.settings.runway = { hard: true, length: 9000 * FOOT }
    expect(nearest(u, w)).toHaveLength(0)
  })
})

describe('the traffic map', () => {
  it('picks out the nearest contact and goes on to those further out, no further than the last', () => {
    const u = unit(), other = (identifier: string, miles: number) => ({ identifier, place: { ...destination(u.flight.place, 1, miles * MILE), altitude: u.flight.place.altitude }, altitude: true, track: 0, speed: 50, climb: 0 })
    pass(u, 1, EMPTY, { others: [other('FAR', 9), other('NEAR', 2), other('MIDDLE', 5)] })
    const picked = [0, 1, 1, 1, -1].map((clicks) => { aim(u, clicks); return u.target.name })
    expect(picked).toEqual(['NEAR', 'MIDDLE', 'FAR', 'FAR', 'MIDDLE'])
  })
})

describe('traffic warned of', () => {
  const near = { height: 3000 * FOOT, others: [{ identifier: 'N1', place: at(0, 0.4, 3000), altitude: true, track: Math.PI, speed: 60, climb: 0 }] }, over = { place: at(0, 0, 3000) }
  const cries = (u: Unit) => u.cry.map((c) => c.words).filter((c) => c !== 'TAWS FAIL') // there is no ground here to know
  it('is cried once, and brings the traffic map up in the corner', () => {
    const u = unit(over)
    pass(u, 1)
    expect([u.settings.layout, cries(u)]).toEqual(['off', []])
    pass(u, 2, EMPTY, near)
    expect([u.settings.layout, cries(u)]).toEqual(['inset traffic', ['TRAFFIC']])
    const traffic = () => u.cry.find((c) => c.words === 'TRAFFIC')!, since = traffic().since
    pass(u, 4)
    expect(traffic().since).toBe(since) // the same aircraft is not new again
    expect(said(u).filter((s) => s.startsWith('Traffic'))).toHaveLength(1)
    expect(said(u).flatMap((s) => cut(s).lost)).toEqual([])
    pass(u, 1, EMPTY, { others: [] })
    expect(cries(u)).toEqual([])
  })
  it('has a range of its own on the flight display, which the softkeys turn', () => {
    const u = unit(over), was = u.inset.chart.range
    key(u, 'Traffic Map')
    expect([u.settings.layout, u.settings.scope / MILE]).toEqual(['inset traffic', 6])
    key(u, 'Map Range -')
    key(u, 'Map Range -')
    key(u, 'Map Range -')
    expect([u.settings.scope / MILE, u.inset.chart.range]).toEqual([2, was])
    key(u, 'Traffic Map')
    expect(u.settings.layout).toBe('off')
  })
  it('says a transponder left on standby in flight, and not on the ground', () => {
    const u = unit(over)
    u.radio.mode = 'standby'
    pass(u, 1)
    expect(cries(u)).toEqual(['XPDR STBY'])
    pass(u, 1, EMPTY, { grounded: true })
    expect(cries(u)).toEqual([])
  })
  it('goes on the map already there, and brings up none beside a pane', () => {
    const u = unit(over), split = unit(over)
    u.settings.layout = 'rose'
    u.inset.chart.shown.traffic = false
    pass(u, 1, EMPTY, near)
    expect([u.settings.layout, u.inset.chart.shown.traffic]).toEqual(['rose', true])
    split.split = true
    pass(split, 1, EMPTY, near)
    expect(split.settings.layout).toBe('off')
  })
})

describe('automatic zoom', () => {
  const over = { place: at(0, 0, 3000), height: 3000 * FOOT, speed: 60 }
  const flown = () => { // toward a fix twelve miles off
    const u = unit(over)
    direct(u, { identifier: 'AHEAD', place: at(0, 12, 0) }, {})
    u.panes[1].chart.automatic = true
    return u
  }
  const miles = (u: Unit, seconds = 1, o: Partial<Flight> = {}) => { pass(u, seconds, EMPTY, o); return u.panes[1].chart.range / MILE }
  it('takes the closest range that shows the fix ahead, no nearer and no further than the times set', () => {
    const u = flown()
    expect(miles(u)).toBeCloseTo(15, 6)
    u.settings.zoom.most = 4 // minutes at 60 m/s: 7.8 miles
    expect(miles(u)).toBeCloseTo(7.5, 6)
    u.settings.zoom = { most: 0, least: 10, hold: 0 } // 19.4 miles
    expect(miles(u)).toBeCloseTo(25, 6)
  })
  it('is held off by a range set by hand until its time, a warning or the next fix', () => {
    const u = flown()
    miles(u)
    range(u, u.panes[1], 1)
    expect(miles(u, 30)).toBeCloseTo(25, 6)
    u.settings.zoom.hold = 1
    expect(miles(u, 32)).toBeCloseTo(15, 6)
    range(u, u.panes[1], 1)
    expect(miles(u, 1, { others: [{ identifier: 'N1', place: at(60, 0.4, 3000), altitude: true, track: 4, speed: 60, climb: 0 }] })).toBeCloseTo(0.5, 6) // the traffic warned of, close
    expect(miles(u, 10, { others: [] })).toBeCloseTo(15, 6)
    range(u, u.panes[1], -1)
    direct(u, { identifier: 'NEXT', place: at(0, 4, 0) }, {})
    expect(miles(u)).toBeCloseTo(5, 6)
  })
})

describe('the touch controllers', () => {
  it('start on the ground with what a flight needs to know, and in the air at their homes', () => {
    const f = flight(), cold = unit({ grounded: true, engine: { ...f.engine, running: false } })
    expect([cold.controllers.map((c) => [c.mode, c.pages.map((p) => p.name)]), cold.panes[0].feature]).toEqual([[['primary', []], ['map', ['initialization']]], 'checklist'])
    expect(unit().controllers.flatMap((c) => c.pages)).toEqual([])
  })
})
