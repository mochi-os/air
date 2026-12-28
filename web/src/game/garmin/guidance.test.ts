// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { DEGREE, destination, geodesic, type Place } from '../earth'
import { PATHS, type Part, type Path } from './database'
import midway from './midway.json'
import { adopt, activate, begin, direct, glide, navigator, observe, read as reading, remaining, resume, steer, step, targets, trip, vectors, vertical, type Here, type Navigator, type Unit } from './guidance'
import { begin as opening, finish, length, near, signed, turned } from './path'
import { amend, arrive, depart, fresh, hold, insert, load, remove, route, type Leg, type Plan } from './plan'
import { read } from './records'
import { radius, sector, trace, type Performance } from './trace'

const D = DEGREE, MILE = 1852, FOOT = 0.3048
const spot = (latitude: number, longitude: number, altitude = 0): Place => ({ latitude: latitude * D, longitude: longitude * D, altitude })
const UNIT: Unit = { leave: 30 * MILE, arrive: 31 * MILE, bank: 25 * D, rate: 3 * D, descent: 1.7 * D, width: null }
const performance: Performance = { speed: 60, bank: UNIT.bank, rate: UNIT.rate, climb: 3 }
const source = read(midway)
const field = async () => (await source.square('28,-178'))!.airports[0]
const fix = async (name: string) => { const e = source.index.find((i) => i.identifier === name)!; return { kind: 'fix' as const, identifier: name, region: '', name: '', place: spot(e.latitude / D, e.longitude / D) } }
const apart = (a: Place, b: Place) => geodesic(a, b).distance
const leg = (part: Part, key: number, more: Partial<Leg> = {}): Leg => ({ ...part, key, segment: 'enroute', region: '', kind: 'fix', airway: '', pattern: '', chosen: null, angle: null, ...more })

// whole holds a run of stretches to one path without a gap or a kink, past the fixes flown over.
function whole(stretches: ReturnType<typeof trace>, slack = 15, bend = 0.03) {
  let last: ReturnType<typeof finish> | null = null
  for (const stretch of stretches)
    for (const piece of stretch.pieces) {
      expect(length(piece)).toBeGreaterThanOrEqual(-0.01)
      const start = opening(piece)
      if (last) {
        expect(apart(last.place, start.place), `${stretch.leg.path} ${stretch.leg.name}`).toBeLessThan(slack)
        if (length(piece) > 1) expect(Math.abs(signed(start.course - last.course)), `${stretch.leg.path} ${stretch.leg.name}`).toBeLessThan(bend)
      }
      if (length(piece) > 1) last = finish(piece)
    }
}

interface Log { names: string[]; paths: string[]; worst: number; time: number; here: Here }
// fly takes a point aircraft along a plan as an autopilot would, at a bank and a climb it could hold, until told to stop.
function fly(n: Navigator, here: Here, { until, climb = () => 0, limit = 9000, wind = [0, 0] }: { until: (n: Navigator, here: Here, time: number) => boolean; climb?: (n: Navigator, here: Here) => number; limit?: number; wind?: [number, number] }): Log {
  const log: Log = { names: [], paths: [], worst: 0, time: 0, here }
  let settled = 0, last: number | null = null, heading = here.track
  const air = here.speed
  for (; log.time < limit; log.time++) {
    step(n, here)
    if (n.active !== last) {
      last = n.active
      const l = n.legs.find((x) => x.key === last)
      log.names.push(l?.name ?? '')
      log.paths.push(l?.path ?? '')
    }
    if (until(n, here, log.time)) break
    const s = steer(n, here), r = reading(n, here)
    if (!s || !r) break
    settled = Math.abs(r.across) < 60 ? settled + 1 : 0
    if (settled > 60) log.worst = Math.max(log.worst, Math.abs(r.across))
    // it may bank to 30 degrees, a little past what the turns are planned at
    const most = (9.80665 * Math.tan(30 * D)) / air
    const rate = Math.max(-most, Math.min(most, s.curve * here.speed + 0.35 * signed(s.course - here.track)))
    heading = turned(heading + rate)
    const north = air * Math.cos(heading) + wind[0], east = air * Math.sin(heading) + wind[1]
    const track = turned(Math.atan2(east, north)), speed = Math.hypot(north, east)
    const up = climb(n, here)
    const place = destination(here.place, track, speed)
    here = { ...here, place: { ...place, altitude: here.place.altitude + up }, track, speed, climb: up }
  }
  log.here = here
  return log
}
const from = (place: Place, track: number, speed = 60, altitude = 600): Here => ({ place: { ...place, altitude }, track, speed, climb: 0, remote: false })

describe('the path a plan makes', () => {
  it('knows the three ways into a hold, turning either way', () => {
    // a hold east of its fix's north side: inbound 360, right turns
    const by = (course: number) => sector(course * D, 0, 'right')
    expect([0, 60, 109, 291, 359].map(by)).toEqual(Array(5).fill('direct'))
    expect([111, 150, 180].map(by)).toEqual(Array(3).fill('teardrop'))
    expect([181, 230, 289].map(by)).toEqual(Array(3).fill('parallel'))
    for (let c = 0.5; c < 360; c += 7) expect(sector(-c * D, 0, 'left')).toBe(sector(c * D, 0, 'right'))
  })

  it('runs without a gap or a kink through all four approaches from every transition, at any speed', async () => {
    const midway = await field()
    for (const procedure of midway.procedures)
      for (const transition of [null, ...procedure.transitions])
        for (const speed of [40, 60, 90, 140]) {
          const plan = load(depart(fresh(), null), midway, procedure, transition)
          whole(trace(route(plan), { ...performance, speed }))
        }
  })

  it('begins each turn ahead of its fix and hands over half way round it', async () => {
    const plan = [await fix('ADLEC'), await fix('OWODY'), await fix('EKUZY')].reduce((p, f) => insert(p, f), fresh())
    const [, a, b] = trace(route(plan), performance)
    const turn = a.pieces[a.pieces.length - 1], rest = b.pieces[0]
    expect(turn.kind).toBe('arc')
    expect(rest.kind).toBe('arc')
    expect(length(turn)).toBeCloseTo(length(rest), 0)
    const angle = signed(opening(b.own!).course - finish(a.own!).course)
    expect(length(turn) + length(rest)).toBeCloseTo(radius(performance) * Math.abs(angle), 0)
  })

  it('goes over a fix marked so, and regains the course after it', async () => {
    let plan = [await fix('ADLEC'), await fix('OWODY'), await fix('EKUZY')].reduce((p, f) => insert(p, f), fresh())
    plan = amend(plan, plan.enroute[1].key, { overfly: true })
    const path = trace(route(plan), performance)
    expect(apart(finish(path[1].pieces[path[1].pieces.length - 1]).place, plan.enroute[1].place!)).toBeLessThan(0.1)
    expect(path[2].pieces.length).toBeGreaterThan(2)
    whole(path)
  })
})

describe('every kind of leg', () => {
  // each is flown between two plain tracks, at places where a flat map or a plain longitude would go wrong
  const sites: [string, Place][] = [['Midway', spot(28.2, -177.4)], ['across the 180th meridian', spot(10, 179.95)], ['near the south pole', spot(-84, 40)], ['the north', spot(70, -30)]]
  const tested = new Set<Path>()
  const HIGH = 2400 // m: well above where the climb to the fix before leaves the aircraft
  const kinds: Record<Path, (at: Place) => { part: Part; next?: Part }> = {
    IF: (p) => ({ part: { path: 'IF', name: 'X', place: destination(p, 1, 15000) } }),
    TF: (p) => ({ part: { path: 'TF', name: 'X', place: destination(p, 1, 15000) } }),
    RF: (p) => { const centre = destination(p, Math.PI / 2 + 1, 6000); return { part: { path: 'RF', name: 'X', centre, radius: 6000, turn: 'right', place: destination(centre, geodesic(centre, p).bearing + 1.5, 6000) } } },
    CF: (p) => ({ part: { path: 'CF', name: 'X', place: destination(p, 1, 20000), course: 1.4 } }),
    DF: (p) => ({ part: { path: 'DF', name: 'X', place: destination(p, 2.6, 15000), turn: 'left' } }),
    FA: (p) => ({ part: { path: 'FA', name: 'X', place: p, course: 1.3, limit: { rule: 'above', altitude: HIGH } } }),
    FC: (p) => ({ part: { path: 'FC', name: 'X', place: p, course: 1.3, distance: 9000 } }),
    FD: (p) => ({ part: { path: 'FD', name: 'X', place: p, course: 1.3, centre: destination(p, 4, 9000), distance: 20000 } }),
    FM: (p) => ({ part: { path: 'FM', name: 'X', place: p, course: 1.3 } }),
    CA: () => ({ part: { path: 'CA', name: 'X', course: 1.5, limit: { rule: 'above', altitude: HIGH } } }),
    CD: (p) => ({ part: { path: 'CD', name: 'X', course: 1.5, centre: destination(p, 4, 9000), distance: 20000 } }),
    CI: (p) => ({ part: { path: 'CI', name: 'X', course: 1.8 }, next: { path: 'CF', name: 'Y', place: destination(p, 1.6, 30000), course: 1.1 } }),
    CR: (p) => ({ part: { path: 'CR', name: 'X', course: 1.5, centre: destination(p, 2.4, 12000), radial: 0 } }),
    AF: (p) => { const centre = destination(p, 1 - Math.PI / 2, 18520); return { part: { path: 'AF', name: 'X', centre, radius: 18520, turn: 'left', place: destination(centre, geodesic(centre, p).bearing - 1, 18520) } } },
    VA: () => ({ part: { path: 'VA', name: 'X', course: 1.5, limit: { rule: 'above', altitude: HIGH } } }),
    VD: (p) => ({ part: { path: 'VD', name: 'X', course: 1.5, centre: destination(p, 4, 9000), distance: 20000 } }),
    VI: (p) => ({ part: { path: 'VI', name: 'X', course: 1.8 }, next: { path: 'CF', name: 'Y', place: destination(p, 1.6, 30000), course: 1.1 } }),
    VM: () => ({ part: { path: 'VM', name: 'X', course: 1.5 } }),
    VR: (p) => ({ part: { path: 'VR', name: 'X', course: 1.5, centre: destination(p, 2.4, 12000), radial: 0 } }),
    PI: (p) => ({ part: { path: 'PI', name: 'X', place: p, course: 1.2, turn: 'left', distance: 10 * MILE }, next: { path: 'CF', name: 'Y', place: p, course: 1.2 + Math.PI } }),
    HA: (p) => ({ part: { path: 'HA', name: 'X', place: p, course: 2.8, turn: 'right', time: 60, limit: { rule: 'above', altitude: 1200 } } }),
    HF: (p) => ({ part: { path: 'HF', name: 'X', place: p, course: 2.8, turn: 'left', distance: 4 * MILE } }),
    HM: (p) => ({ part: { path: 'HM', name: 'X', place: p, course: 4.5, turn: 'right', time: 60 } }),
  }
  for (const path of PATHS)
    it(`flies ${path} from its beginning to its end and on to the next`, () => {
      tested.add(path)
      for (const [where, middle] of sites) {
        const { part, next } = kinds[path](middle)
        const legs = [leg({ path: 'TF', name: 'S', place: destination(middle, 1 + Math.PI, 20000) }, 10), leg({ path: 'TF', name: 'M', place: middle }, 11), leg(part, 12)]
        if (next) legs.push(leg(next, 13))
        const ends = trace(legs, performance).slice(-1)[0].pieces
        legs.push(leg({ path: 'DF', name: 'E', place: destination(ends.length ? finish(ends[ends.length - 1]).place : part.place!, 1.2, 25000) }, 14))
        whole(trace(legs, performance))
        const plan: Plan = { ...fresh(), enroute: legs, next: 20 }
        const n = navigator(UNIT, plan)
        expect(activate(n, 11)).toBe(true)
        let waited = 0
        const log = fly(n, from(legs[0].place!, geodesic(legs[0].place!, middle).bearing), {
          climb: () => 3,
          until: (m, here, time) => {
            if (m.suspended && time - waited > 400) { waited = time; if (m.active !== 14) resume(m) } // the pilot lets a hold go round, then goes on
            return m.active === 14 && apart(here.place, legs[legs.length - 1].place!) < 500
          },
        })
        expect(apart(log.here.place, legs[legs.length - 1].place!), `${path} ${where}: ${log.names.join(' ')} after ${log.time} s`).toBeLessThan(500)
        expect(log.names, where).toEqual(legs.slice(1).map((l) => l.name))
        expect(log.worst, `${path} ${where}`).toBeLessThan(60)
      }
    })
  it('is every one the coded procedures name', () => expect(tested.size).toBe(PATHS.length))
  it('passes over a leg to an altitude already reached', () => {
    const middle = sites[0][1]
    for (const path of ['FA', 'CA', 'VA'] as const) {
      const legs = [leg({ path: 'TF', name: 'S', place: destination(middle, 1 + Math.PI, 20000) }, 10), leg({ path: 'TF', name: 'M', place: middle }, 11), leg(kinds[path](middle).part, 12), leg({ path: 'DF', name: 'E', place: destination(middle, 1.2, 25000) }, 14)]
      const n = navigator(UNIT, { ...fresh(), enroute: legs, next: 20 })
      expect(activate(n, 11)).toBe(true)
      const log = fly(n, from(legs[0].place!, geodesic(legs[0].place!, middle).bearing, 60, HIGH + 100), { until: (m, here) => m.active === 14 && apart(here.place, legs[3].place!) < 500 })
      expect(apart(log.here.place, legs[3].place!), path).toBeLessThan(500)
      expect(log.names.filter((name) => name !== 'X'), path).toEqual(['M', 'E'])
      expect(log.worst, path).toBeLessThan(60)
    }
  })
})

describe("Midway's approaches", () => {
  // down flies the published altitudes and then the glidepath, as a pilot on the advisory path would
  const down = (n: Navigator, here: Here) => {
    const v = vertical(n, here)
    if (v) return v.descent > 0 ? 0 : Math.max(-8, v.required)
    return 0
  }
  it('flies both GPS approaches from each beginning to the threshold, on the course and the glidepath, and waits there', async () => {
    const midway = await field()
    for (const procedure of midway.procedures.slice(0, 2))
      for (const transition of procedure.transitions) {
        const plan = load(fresh(), midway, procedure, transition), legs = route(plan)
        const start = legs[0].place!, second = legs.find((l) => l.place && apart(l.place, start) > 100)!.place!
        const track = geodesic(start, second).bearing
        const n = navigator(UNIT, plan)
        expect(begin(n)).toBe(true)
        const runway = legs.find((l) => l.role === 'missed')!, final = legs.findIndex((l) => l.role === 'final')
        const scales: number[] = [], phases = new Set<string>()
        const log = fly(n, from(destination(start, track + Math.PI, 5000), track, 60, 900), {
          climb: (m, here) => {
            const i = m.legs.findIndex((l) => l.key === m.active)
            if (i <= final) return down(m, here)
            const g = glide(runway.place!, procedure.crossing!, procedure.slope!, here.place, procedure.vertical)
            expect(g.published).toBe(false)
            return -here.speed * Math.tan(procedure.slope!) - 0.2 * g.deviation
          },
          until: (m, here) => {
            const r = reading(m, here)
            if (r?.leg === runway || r?.leg.role === 'final') { scales.push(m.scale); phases.add(m.phase) }
            return m.suspended
          },
          limit: 20000,
        })
        const r = reading(n, log.here)!
        expect(r.leg.name, `${procedure.name} ${transition.name}`).toBe(runway.name)
        expect(log.names).toEqual(legs.filter((l) => l.path !== 'IF' && l.segment !== 'missed').map((l) => l.name))
        expect(Math.abs(r.across)).toBeLessThan(5)
        expect(apart(log.here.place, runway.place!)).toBeLessThan(70)
        expect(Math.abs(log.here.place.altitude - runway.place!.altitude - 55 * FOOT)).toBeLessThan(8)
        expect(r.suspended).toBe(true)
        expect(phases.has('approach')).toBe(true)
        // 350 ft at the threshold, and wider by the approach's angle for what is left to it
        const short = apart(log.here.place, runway.place!), last = scales[scales.length - 1]
        expect(last).toBeGreaterThanOrEqual(350 * FOOT - 0.01)
        expect(last).toBeLessThan(350 * FOOT + Math.max(short, 1) * 0.036)
        expect(Math.max(...scales)).toBeLessThanOrEqual(MILE)
      }
  })

  it('takes a beacon approach out, round its turn and back over the beacon, inside ten miles', async () => {
    const midway = await field()
    for (const procedure of midway.procedures.slice(2)) {
      const plan = load(fresh(), midway, procedure, procedure.transitions[1]), beacon = route(plan).find((l) => l.name === 'MDY')!.place!
      const n = navigator(UNIT, plan)
      begin(n)
      direct(n, route(plan)[1].key, from(destination(beacon, 80 * D, 12000), 260 * D))
      let far = 0, east = 0, west = 0
      const log = fly(n, from(destination(beacon, 80 * D, 12000), 260 * D), {
        until: (m, here) => {
          const g = geodesic(beacon, here.place)
          if (m.active !== route(plan)[1].key) { far = Math.max(far, g.distance); const c = signed(g.bearing); if (c > 0) east = Math.max(east, g.distance); else west = Math.max(west, g.distance) }
          return m.suspended
        },
      })
      expect(log.names).toEqual(['MDY', 'MDY', 'MDY'])
      expect(log.paths).toEqual(['TF', 'PI', 'CF'])
      expect(far).toBeLessThan(10 * MILE)
      expect(far).toBeGreaterThan(4 * MILE)
      if (procedure.runway === '06') expect(west).toBeGreaterThan(east)
      else expect(east).toBeGreaterThan(west)
      expect(Math.abs(reading(n, log.here)!.across)).toBeLessThan(5)
    }
  })

  it('goes round when told to, climbs, and holds where the chart says until released', async () => {
    const midway = await field(), procedure = midway.procedures[0]
    const plan = load(fresh(), midway, procedure, procedure.transitions[1]), legs = route(plan)
    const runway = legs.find((l) => l.role === 'missed')!, end = legs[legs.length - 1]
    const n = navigator(UNIT, plan)
    activate(n, runway.key)
    const log = fly(n, from(destination(runway.place!, 249 * D, 3000), 69 * D, 60, 150), { until: (m) => m.suspended })
    expect(reading(n, log.here)!.leg.name).toBe('RW06')
    // still the runway for as long as nobody says so
    const on = fly(n, log.here, { until: (_, __, time) => time > 60 })
    expect(n.active).toBe(runway.key)
    expect(reading(n, on.here)!.from).toBe(true)
    resume(n)
    let north = 0, south = 0
    const line = { kind: 'line' as const, origin: end.place!, bearing: end.course!, start: 0, end: 1 }
    const held = fly(n, on.here, { climb: (_, here) => (here.place.altitude < 1700 * FOOT ? 4 : 0), until: (_, here, time) => {
      if (n.active === end.key && n.circling) { const a = near(line, here.place).across; north = Math.max(north, a); south = Math.min(south, a) }
      return time > 2400
    } })
    expect(held.names).toEqual(['ESOVY', 'ESOVY'])
    expect(n.suspended).toBe(true)
    // right turns from an inbound 239 stay on the north-west side, which is to the right of it
    expect(north).toBeGreaterThan(1.5 * radius(performance))
    expect(-south).toBeLessThan(300)
    expect(n.legs[n.legs.length - 1].key).toBe(n.active)
  })
})

describe('flying a plan', () => {
  const long = async () => [await fix('IDOCA'), await fix('ADLEC'), await fix('OWODY'), await fix('EKUZY')].reduce((p, f) => insert(p, f), fresh())

  it('shows how far right of the course it is, and closes on it from either side', async () => {
    const plan = await long(), n = navigator(UNIT, plan)
    activate(n, plan.enroute[1].key)
    const start = plan.enroute[0].place!, course = geodesic(start, plan.enroute[1].place!).bearing
    for (const side of [1, -1]) {
      const place = destination(destination(start, course, 20000), course + (side * Math.PI) / 2, 3000)
      const here = from(place, course)
      step(n, here)
      expect(reading(n, here)!.across).toBeCloseTo(side * 3000, -1)
      const log = fly(n, here, { until: (m, h) => Math.abs(reading(m, h)!.across) < 5, limit: 400 })
      expect(log.time).toBeLessThan(250)
    }
  })

  it('goes direct from where it is, by the turn it can make, and keeps that line when blown off it', async () => {
    const plan = await long(), n = navigator(UNIT, plan), to = plan.enroute[2]
    const start = from(destination(to.place!, 200 * D, 40000), 200 * D)
    direct(n, to.key, start)
    step(n, start)
    const wind: [number, number] = [0, 15]
    let worst = 0
    const log = fly(n, start, { wind, until: (m, here, time) => { if (time > 300) worst = Math.max(worst, Math.abs(reading(m, here)!.across)); return m.active !== to.key } })
    expect(log.names[0]).toBe('OWODY')
    expect(n.active).toBe(plan.enroute[3].key)
    expect(worst).toBeLessThan(250)
  })

  it('goes direct on a course that was chosen', async () => {
    const plan = await long(), n = navigator(UNIT, plan), to = plan.enroute[2]
    const start = from(destination(to.place!, 250 * D, 40000), 60 * D)
    direct(n, to.key, start, 90 * D)
    let course = 0
    fly(n, start, { until: (m, here) => { if (m.active === to.key) course = here.track; return m.active !== to.key || apart(here.place, to.place!) < 3000 } })
    expect(course / D).toBeCloseTo(90, 0)
  })

  it('goes straight to a fix whose chosen course it has no room to settle on', async () => {
    const plan = await long(), n = navigator(UNIT, plan), to = plan.enroute[2]
    const start = from(destination(to.place!, 200 * D, 40000), 60 * D)
    direct(n, to.key, start, 90 * D)
    let least = Infinity
    fly(n, start, { until: (m, here) => { least = Math.min(least, apart(here.place, to.place!)); return m.active !== to.key } })
    expect(least).toBeLessThan(200)
  })

  it('takes vectors to the final course: the scale and the course are the approach, from any way off', async () => {
    const midway = await field(), procedure = midway.procedures[0]
    const plan = load(fresh(), midway, procedure, procedure.transitions[0]), final = route(plan).find((l) => l.role === 'final')!
    const n = navigator(UNIT, plan), start = from(destination(final.place!, 220 * D, 15000), 20 * D)
    expect(vectors(n, start)).toBe(true)
    const log = fly(n, start, { until: (m) => m.suspended })
    expect(log.names).toEqual(['EKUZY', 'RW06'])
    expect(log.worst).toBeLessThan(40)
    expect(Math.abs(reading(n, log.here)!.across)).toBeLessThan(5)
  })

  it('waits for the fix through a downwind flown past it, then takes it on the way back', async () => {
    const midway = await field(), procedure = midway.procedures[0]
    const plan = load(fresh(), midway, procedure, procedure.transitions[0]), legs = route(plan), i = legs.findIndex((l) => l.role === 'final')
    const n = navigator(UNIT, plan), fix = legs[i].place!, course = geodesic(fix, legs[i + 1].place!).bearing
    let here = from(destination(destination(fix, course, 9000), course + Math.PI / 2, 4000), turned(course + Math.PI))
    vectors(n, here)
    for (let k = 0; k < 300; k++) {
      step(n, here)
      expect(n.legs.find((l) => l.key === n.active)!.name).toBe('EKUZY')
      here = { ...here, place: { ...destination(here.place, here.track, 60), altitude: 600 } }
    }
    const log = fly(n, here, { until: (m) => m.suspended })
    expect(log.names).toEqual(['EKUZY', 'RW06'])
    expect(Math.abs(reading(n, log.here)!.across)).toBeLessThan(5)
  })

  it('keeps to one fix and any course while its course is set by hand, and goes on when it is not', async () => {
    const plan = await long(), n = navigator(UNIT, plan), to = plan.enroute[2]
    activate(n, to.key)
    observe(n, 90 * D)
    const start = from(destination(to.place!, 270 * D, 8000), 90 * D)
    const log = fly(n, start, { until: (_, __, time) => time > 300 })
    const r = reading(n, log.here)!
    expect(n.active).toBe(to.key)
    expect(r.observed).toBe(true)
    expect(r.from).toBe(true)
    expect(Math.abs(r.across)).toBeLessThan(5)
    observe(n, null)
    step(n, log.here)
    expect(n.active).toBe(plan.enroute[3].key)
  })

  it('keeps the leg it is on through an edit, and takes the next one left when that leg goes', async () => {
    const plan = await long(), n = navigator(UNIT, plan)
    activate(n, plan.enroute[1].key)
    adopt(n, insert(plan, await fix('ESOVY'), plan.enroute[0].key))
    expect(n.active).toBe(plan.enroute[1].key)
    adopt(n, remove(n.plan, plan.enroute[1].key))
    expect(n.active).toBe(plan.enroute[2].key)
    adopt(n, fresh())
    expect(n.active).toBeNull()
    expect(reading(n, from(spot(0, 0), 0))).toBeNull()
    step(n, from(spot(0, 0), 0))
  })

  it('widens and narrows its scale by the phase of flight', async () => {
    const midway = await field()
    const plan = arrive(depart(await long(), midway), midway), n = navigator({ ...UNIT, leave: 30 * MILE }, plan)
    activate(n, plan.enroute[1].key)
    const at = (origin: number, destination: number, remote = false) => { step(n, { ...from(plan.enroute[0].place!, 2), remote }, { origin: origin * MILE, destination: destination * MILE }); return [n.phase, Math.round((n.scale / MILE) * 100) / 100] }
    expect(at(10, 300)).toEqual(['terminal', 1])
    expect(at(30.5, 300)).toEqual(['enroute', 1.5])
    expect(at(40, 300)).toEqual(['enroute', 2])
    expect(at(400, 300, true)).toEqual(['oceanic', 4])
    expect(at(400, 30.5)).toEqual(['enroute', 1.5])
    expect(at(400, 29)).toEqual(['terminal', 1])
    n.unit = { ...n.unit, width: 0.3 * MILE }
    expect(at(400, 300)).toEqual(['enroute', 0.3])
  })

  it('counts the way still to go along the path, and lists every fix ahead', async () => {
    const plan = await long(), n = navigator(UNIT, plan)
    activate(n, plan.enroute[1].key)
    const here = from(plan.enroute[0].place!, geodesic(plan.enroute[0].place!, plan.enroute[1].place!).bearing)
    step(n, here)
    const list = trip(n, here)
    expect(list.map((t) => t.leg.name)).toEqual(['ADLEC', 'OWODY', 'EKUZY'])
    expect(list[0].distance / MILE).toBeCloseTo(136.39, 1)
    expect(list[2].distance / MILE).toBeCloseTo(136.39 + 30 + 5, 0)
    expect(remaining(n, here, 3)).toBeCloseTo(list[2].distance, 3)
    expect(list[2].time).toBeCloseTo(list[2].distance / 60, 3)
  })

  it('counts no less than the straight way to a fix abeam or behind that has not been gone on from', async () => {
    const plan = await long(), n = navigator(UNIT, plan), end = plan.enroute[3].place!
    activate(n, plan.enroute[3].key)
    const course = geodesic(plan.enroute[2].place!, end).bearing
    const beside = from(destination(end, course + Math.PI / 2, 6.8 * MILE), course), past = from(destination(end, course, 4 * MILE), course)
    step(n, beside)
    expect(trip(n, beside).map((t) => t.leg.name)).toEqual(['EKUZY'])
    expect(remaining(n, beside, 3)! / MILE).toBeCloseTo(6.8, 1)
    expect(trip(n, past)[0].distance / MILE).toBeCloseTo(4, 1)
    // and to a fix after it, by as much
    activate(n, plan.enroute[2].key)
    const wide = from(destination(plan.enroute[2].place!, course + Math.PI / 2, 5 * MILE), course), next = n.stretches[3].pieces.reduce((sum, piece) => sum + length(piece), 0)
    expect((remaining(n, wide, 3)! - next) / MILE).toBeCloseTo(5, 1)
  })

  it('holds at a waypoint for as long as the pilot wants, then goes on from its fix', async () => {
    const plain = await long(), plan = hold(plain, plain.enroute[2].key, { course: 100 * D, turn: 'left', time: 60 })!
    const n = navigator(UNIT, plan)
    activate(n, plan.enroute[2].key)
    const start = from(destination(plan.enroute[2].place!, 310 * D, 9000), 130 * D)
    let rounds = 0, was = false
    const log = fly(n, start, { until: (m, here, time) => {
      const close = apart(here.place, plan.enroute[2].place!) < 200
      if (close && !was && m.active === plan.enroute[3].key) rounds++
      was = close
      if (time === 1500) resume(m)
      return m.active === plan.enroute[4].key
    } })
    expect(log.names).toEqual(['OWODY', 'OWODY', 'EKUZY'])
    expect(log.time).toBeGreaterThan(1500)
    expect(apart(log.here.place, plan.enroute[2].place!)).toBeLessThan(200)
    expect(rounds).toBeGreaterThan(3)
  })
})

describe('the way down', () => {
  it('begins its descent where the default path meets the altitude held, and comes to each altitude at its fix', async () => {
    const midway = await field(), procedure = midway.procedures[0]
    const plan = load(fresh(), midway, procedure, procedure.transitions[1]), n = navigator(UNIT, plan)
    begin(n)
    const start = route(plan)[0].place!, course = geodesic(start, route(plan)[1].place!).bearing
    const here = from(start, course, 60, 1200)
    step(n, here)
    const v = vertical(n, here)!, list = targets(n, here)
    expect(list.map((t) => t.leg.name)).toEqual(['OWODY'])
    expect(v.descent).toBeCloseTo(30 * MILE - (1200 - 1700 * FOOT) / Math.tan(1.7 * D), -3)
    expect(v.path * 196.85).toBeCloseTo(-60 * Math.tan(1.7 * D) * 196.85, 3)
    let reached = 0
    fly(n, here, { climb: (m, h) => { const w = vertical(m, h); return w && w.descent === 0 ? w.path - 0.1 * w.deviation : 0 }, until: (m, h) => { if (m.active !== route(plan)[1].key) { reached = h.place.altitude; return true } return false } })
    expect(Math.abs(reached - 1700 * FOOT)).toBeLessThan(15)
  })

  it('steepens a path that would not fit between two altitudes, and keeps one the pilot set', async () => {
    let plan = [await fix('ADLEC'), await fix('OWODY'), await fix('EKUZY')].reduce((p, f) => insert(p, f), fresh())
    const [, a, b] = plan.enroute
    plan = amend(amend(plan, a.key, { chosen: { rule: 'at', altitude: 2000 } }), b.key, { chosen: { rule: 'at', altitude: 1000 } })
    const n = navigator(UNIT, plan), here = from(plan.enroute[0].place!, 130 * D, 60, 3000)
    activate(n, a.key)
    const [first, second] = targets(n, here)
    expect(first.angle).toBeCloseTo(1.7 * D, 6)
    expect(second.angle).toBeCloseTo(Math.atan2(1000, 5 * MILE), 2)
    adopt(n, amend(plan, a.key, { angle: 3 * D }))
    expect(targets(n, here)[0].angle).toBeCloseTo(3 * D, 6)
  })

  it('has no path down to a fix already behind', async () => {
    let plan = [await fix('ADLEC'), await fix('OWODY')].reduce((p, f) => insert(p, f), fresh())
    plan = amend(plan, plan.enroute[1].key, { chosen: { rule: 'at', altitude: 1000 } })
    const n = navigator(UNIT, plan), end = plan.enroute[1].place!, course = geodesic(plan.enroute[0].place!, end).bearing
    activate(n, plan.enroute[1].key)
    expect(targets(n, from(destination(end, course, -4 * MILE), course, 60, 3000))).toHaveLength(1)
    expect(targets(n, from(destination(end, course, 4 * MILE), course, 60, 3000))).toEqual([])
  })

  it('has no path down past a leg of no known length', async () => {
    let plan = [await fix('ADLEC'), await fix('OWODY'), await fix('EKUZY')].reduce((p, f) => insert(p, f), fresh())
    plan = hold(amend(plan, plan.enroute[2].key, { chosen: { rule: 'at', altitude: 300 } }), plan.enroute[1].key, { course: 1, turn: 'left' })!
    const n = navigator(UNIT, plan)
    activate(n, plan.enroute[1].key)
    expect(targets(n, from(plan.enroute[0].place!, 2, 60, 2000))).toEqual([])
  })

  it('reads a glidepath through the height it crosses the threshold at, its scale a quarter of its slope', () => {
    const threshold = spot(28.2, -177.39, 4), slope = 3 * D
    const at = (distance: number, off: number) => glide(threshold, 16.8, slope, { ...destination(threshold, 4, distance), altitude: 4 + 16.8 + distance * Math.tan(slope) + off }, true)
    expect(at(9000, 0).deviation).toBeCloseTo(0, 3)
    expect(at(9000, 40).deviation).toBeCloseTo(40, 3)
    expect(at(9000, 0).scale).toBeCloseTo(9000 * Math.tan(slope / 4), 3)
    expect(at(100, 0).scale).toBe(15)
  })
})
