// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { DEGREE, destination, geodesic, type Place } from '../earth'
import type { Airport, Line, Obstacle } from './database'
import midway from './midway.json'
import { read } from './records'
import { along, look, loss, ready, Relief, shade, strip, watch, type Alert, type Flight, type Limits, type Survey } from './terrain'

const D = DEGREE, MILE = 1852, FOOT = 0.3048, KNOT = MILE / 3600, RATE = FOOT / 60
const spot = (latitude: number, longitude: number, altitude = 0): Place => ({ latitude: latitude * D, longitude: longitude * D, altitude })
const graph = (points: [number, number][], x: number, y: number) => points.map(([a, b]) => [a * x, b * y] as const)

// The Cirrus's, read off its guide's graphs (190-02955-03 Rev A, PDF pages 495 to 500).
const LIMITS: Limits = {
  look: { caution: 60, warning: 40 },
  near: 1,
  delay: { caution: 10, warning: 5 },
  width: { least: 0.1 * MILE, spread: 0.05 },
  clearance: graph([[0.5, 0], [1.7, 100], [3.3, 160], [5, 300], [13, 300], [15, 500]], MILE, FOOT),
  cautions: true,
  quiet: { height: 200 * FOOT, distance: 0.5 * MILE },
  slow: null,
  descent: { caution: graph([[1300, 0], [2400, 1500], [4900, 3070], [12000, 5500]], RATE, FOOT), warning: graph([[1300, 0], [2400, 1200], [4900, 2450], [12000, 4400]], RATE, FOOT) },
  premature: graph([[0.5, 0], [1, 120], [2, 205], [3, 265], [5, 350], [10, 420], [13, 500], [14, 540], [15, 700]], MILE, FOOT),
  sink: { loss: graph([[50, 10], [700, 70]], FOOT, FOOT), rate: graph([[50, 80], [700, 500]], FOOT, RATE), height: 700 * FOOT, distance: 5 * MILE, turn: 110 * D },
  calls: [500 * FOOT],
  datum: 5 * MILE,
}
const source = read(midway)
const field = async () => (await source.square('28,-178'))!.airports[0]
const filled = (survey: Survey, centre: Place, radius: number) => {
  const relief = new Relief(survey)
  while (relief.fill(centre, radius, 0, 1e6));
  return relief
}
const flat = (height: number): Survey => () => ({ height, water: false })
const level = (place: Place, track: number, speed: number, climb = 0, turn = 0): Flight => ({ place, track, speed, climb, turn })
// after runs one look with the aircraft already in the air, so that nothing reads as a take-off
const once = (relief: Relief, flight: Flight, airports: Airport[] = [], to: Airport | null = null, obstacles: Obstacle[] = [], lines: Line[] = [], limits = LIMITS) => {
  const state = watch()
  state.flying = true
  return look(state, limits, relief, flight, airports, to, obstacles, lines)
}
const kinds = (alerts: Alert[]) => alerts.map((a) => `${a.level} ${a.kind} ${a.threat}`)

describe('the ground as it is known', () => {
  it('fills a little each time, from the aircraft outward, and says nothing of what it has not seen', () => {
    let asked = 0
    const relief = new Relief((p) => { asked++; return { height: Math.round(p.latitude / D) * 10, water: false } })
    const here = spot(28.1, -177.4)
    expect(relief.at(here)).toBeNull()
    expect(relief.fill(here, 5000, 0, 500)).toBe(true)
    expect(asked).toBe(500)
    while (relief.fill(here, 5000, 0, 5000));
    expect(relief.at(here)!.height).toBe(280)
    const before = asked
    expect(relief.fill(here, 5000, 0, 5000)).toBe(false)
    expect(asked).toBe(before)
    expect(relief.at(spot(35, -177))).toBeNull()
    relief.drop(spot(0, 0), 50000)
    expect(relief.at(here)).toBeNull()
  })

  it('covers every point in reach at any latitude, over the 180th meridian and round the poles, each cell where it was asked', () => {
    const height = (p: { latitude: number; longitude: number }) => 1000 * Math.sin(3 * p.latitude) + 500 * Math.cos(p.latitude) * Math.sin(p.longitude)
    for (const centre of [spot(28, -179.95), spot(0.01, 180), spot(66, 24), spot(-89.7, 100), spot(89.95, -20)]) {
      const relief = filled((p) => ({ height: height(p), water: false }), centre, 40000)
      for (let k = 0; k < 60; k++) {
        const place = destination(centre, k * 0.7, 39900 * Math.sqrt((k + 1) / 60))
        expect(Math.abs((relief.at(place)?.height ?? 1e9) - height(place)), `${centre.latitude / D} ${k}`).toBeLessThan(0.3) // half a cell on this slope
      }
    }
  })

  it('sketches every tile in reach at once for a picture, and keeps the sketch from anything but a picture', () => {
    let asked = 0
    const height = (p: { latitude: number }) => 1000 * Math.sin(3 * p.latitude), here = spot(28.1, -177.4)
    const relief = new Relief((p) => { asked++; return { height: height(p), water: false } }), places = Array.from({ length: 60 }, (_, k) => destination(here, k * 0.7, 27000 * Math.sqrt((k + 1) / 60)))
    expect(places.every((p) => relief.drawn(p, 100) === null)).toBe(true)
    while (relief.sketch(here, 27000, 0, 250));
    expect(asked).toBeLessThan(2000)
    for (const p of places) {
      expect(relief.at(p)).toBeNull()
      expect(Math.abs(relief.drawn(p, 100)!.height - height(p))).toBeLessThan(1.5) // half a block on this slope
      expect(relief.drawn(p, 1e6)).not.toBeNull() // a wider picture has nothing better yet
    }
    while (relief.fill(here, 27000, 1, 1e6)); // a wider grid's cells are finer than a sketch's blocks
    expect(places.every((p) => relief.drawn(p, 100)!.height === relief.at(p, 1)!.height)).toBe(true)
    while (relief.fill(here, 27000, 0, 1e6));
    expect(places.every((p) => relief.drawn(p, 100)!.height === relief.at(p)!.height)).toBe(true)
  })

  it('takes the open sea for water at its own level', () => {
    const relief = filled(() => null, spot(10, 10), 1000)
    expect(relief.at(spot(10, 10))).toEqual({ height: 0, water: true })
  })

  it('draws a wide map from a coarser grid', () => {
    expect(Relief.level(50)).toBe(0)
    expect(Relief.level(1000)).toBe(1)
    expect(Relief.level(1e6)).toBe(3)
  })

  it('colours by height against the aircraft, from the highest band down', () => {
    const bands = [{ above: -100 * FOOT, colour: 'red' }, { above: -1000 * FOOT, colour: 'yellow' }]
    expect(shade(bands, 1000, 1020)).toBe('red')
    expect(shade(bands, 1000, 1200)).toBe('yellow')
    expect(shade(bands, 1000, 1500)).toBeNull()
    expect(along([[1, 10], [3, 30]], 2)).toBe(20)
    expect([along([[1, 10], [3, 30]], 0), along([[1, 10], [3, 30]], 9)]).toEqual([10, 30])
  })
})

describe('the runway nearest', () => {
  it('is measured to its strip, and knows when the aircraft is over it', async () => {
    const airport = await field(), [a, b] = airport.runways[0].ends
    const middle = destination(a.place, a.bearing, airport.runways[0].length / 2)
    expect(strip([airport], middle)).toMatchObject({ between: true, distance: expect.closeTo(0, 0) })
    const short = strip([airport], destination(a.place, a.bearing + Math.PI, 3 * MILE))!
    expect(short.distance).toBeCloseTo(3 * MILE, -1)
    expect(short.elevation).toBeCloseTo(a.place.altitude, 3)
    expect(strip([airport], destination(b.place, b.bearing + Math.PI, 3 * MILE))!.elevation).toBeCloseTo(b.place.altitude, 3)
    expect(strip([airport], spot(0, 0))).toBeNull()
  })
})

describe('what lies ahead', () => {
  // The standard's own trials (ETSO-C151b, appendix 3). Each descent toward flat ground must be warned of above the height
  // in column E, and no caution may come above the one in column F.
  const trials: [string, number, [number, number, number][]][] = [
    ['en route', 30, [[1000, 567, 1200], [2000, 669, 1400], [4000, 978, 1800]]],
    ['terminal', 10, [[1000, 334, 700], [2000, 402, 900], [3000, 506, 1100]]],
    ['approach', 1.7, [[500, 112, 350], [750, 122, 400], [1000, 135, 450], [1500, 164, 550]]],
  ]
  for (const [phase, miles, rows] of trials)
    it(`warns of a descent in time, and not too soon: ${phase}`, async () => {
      const airport = await field(), a = airport.runways[0].ends[0], place = destination(a.place, a.bearing + Math.PI, miles * MILE)
      const relief = filled(flat(0), place, 15000)
      for (const [rate, least, most] of rows) {
        let caution = 0, warning = 0
        for (let height = 3000; height > 0; height -= 5) {
          const { alerts } = once(relief, level({ ...place, altitude: height * FOOT }, a.bearing, 120 * KNOT, -rate * RATE), [airport])
          const ahead = alerts.find((x) => x.kind === 'clearance' || x.kind === 'impact')
          if (ahead?.level === 'caution' && !caution) caution = height
          if (ahead?.level === 'warning' && !warning) warning = height
        }
        expect(warning, `${rate} ft/min`).toBeGreaterThanOrEqual(least)
        expect(caution, `${rate} ft/min`).toBeGreaterThan(warning)
        expect(caution, `${rate} ft/min`).toBeLessThanOrEqual(most)
      }
    })

  it('warns of ground higher than the aircraft in time to climb over it: a second to act, a quarter of a g, six degrees', async () => {
    const airport = await field(), a = airport.runways[0].ends[0]
    const rows = [[200, 10000, 30, 9000], [250, 10000, 30, 9000], [300, 10000, 30, 9000], [400, 10000, 30, 8000], [500, 10000, 30, 8000], [150, 2000, 10, 1500], [200, 2000, 10, 1500], [250, 2000, 10, 1500], [100, 600, 5, 500], [120, 600, 5, 500], [140, 600, 5, 500], [160, 600, 5, 500], [100, 600, 4, 200], [120, 600, 4, 200], [140, 600, 4, 200], [160, 600, 4, 200]]
    for (const [knots, top, miles, altitude] of rows) {
      const wall = destination(a.place, 0, miles * MILE), speed = knots * KNOT
      const relief = filled((p) => ({ height: Math.abs(geodesic(a.place, p).distance - miles * MILE) < 300 && geodesic(wall, p).distance < 5000 ? top * FOOT : 0, water: false }), wall, 20000)
      let alarm = Infinity
      // it comes from beyond, toward the runway
      for (let far = 16000; far > 300; far -= speed / 2) {
        const { alerts } = once(relief, level({ ...destination(wall, 0, far), altitude: altitude * FOOT }, Math.PI, speed), [airport])
        if (alerts.some((x) => x.threat === 'terrain' && x.kind === 'impact' && x.level === 'warning')) { alarm = far - 450; break }
      }
      expect(alarm, `${knots} kt`).toBeLessThan(Infinity)
      let along = speed, climb = 0, height = altitude * FOOT
      for (; along < alarm; along += speed * 0.05) { climb = Math.min(speed * Math.tan(6 * D), climb + 0.25 * 9.80665 * 0.05); height += climb * 0.05 }
      expect(height, `${knots} kt at ${top} ft`).toBeGreaterThan(top * FOOT)
    }
  }, 60000)

  it('says a clearance is short while still above the ground, and an impact below it, and shows where', () => {
    const here = spot(20, -156, 1000), hill = destination(here, 1, 3300)
    const high = (top: number) => filled((p) => ({ height: geodesic(hill, p).distance < 600 ? top : 0, water: false }), here, 12000)
    const near = once(high(950), level(here, 1, 60))
    expect(kinds(near.alerts)).toEqual(['caution clearance terrain'])
    expect(near.danger.every((p) => geodesic(p, hill).distance < 900)).toBe(true)
    expect(kinds(once(high(1100), level(here, 1, 60)).alerts)).toEqual(['caution impact terrain'])
    expect(kinds(once(high(1100), level(here, 1, 120)).alerts)).toEqual(['warning impact terrain'])
    expect(once(high(1100), level(here, 1 + Math.PI / 2, 60)).alerts).toEqual([])
    expect(once(high(1100), level(here, 1, 60), [], null, [], [], { ...LIMITS, cautions: false }).alerts).toEqual([])
    expect(once(high(1100), level(here, 1, 60), [], null, [], [], { ...LIMITS, slow: 70 }).alerts).toEqual([])
    expect(look({ ...watch(), flying: true }, LIMITS, high(1100), level(here, 1, 60), [], null, [], [], true).alerts).toEqual([])
  })

  it('looks where a turn is going, not only along the nose', () => {
    const here = spot(20, -156, 1000), ridge = destination(here, 1.2, 2600)
    const relief = filled((p) => ({ height: geodesic(ridge, p).distance < 500 ? 1500 : 0, water: false }), here, 12000)
    expect(once(relief, level(here, 0, 60)).alerts).toEqual([])
    expect(once(relief, level(here, 0, 60, 0, 3 * D)).alerts.map((a) => a.threat)).toEqual(['terrain'])
    expect(once(relief, level(here, 0, 60, 0, -3 * D)).alerts).toEqual([])
  })

  it('warns of a mast and of a wire between its supports, each by its own name', () => {
    const here = spot(40, -100, 300), relief = filled(flat(0), here, 12000)
    const mast: Obstacle = { identifier: 'm', kind: 'tower', place: { ...destination(here, 2, 1500), altitude: 320 }, height: 320, lit: true }
    expect(kinds(once(relief, level(here, 2, 60), [], null, [mast]).alerts)).toEqual(['warning impact obstacle'])
    expect(once(relief, level(here, 3, 60), [], null, [mast]).alerts).toEqual([])
    const middle = destination(here, 2, 3000)
    const wire: Line = { identifier: 'w', places: [{ ...destination(middle, 2 + Math.PI / 2, 4000), altitude: 280 }, { ...destination(middle, 2 - Math.PI / 2, 4000), altitude: 280 }] }
    expect(kinds(once(relief, level(here, 2, 60), [], null, [], [wire]).alerts)).toEqual(['caution clearance wire'])
    expect(once(relief, level(here, 2 + Math.PI, 60), [], null, [], [wire]).alerts).toEqual([])
  })

  it('waits for the ground ahead to be surveyed before it calls itself ready', () => {
    const here = spot(20, -156, 1000), relief = new Relief(flat(0))
    relief.fill(here, 100, 0, 200)
    expect(ready(relief, level(here, 1, 60), LIMITS)).toBe(false)
    while (relief.fill(here, 10000, 0, 1e6));
    expect(ready(relief, level(here, 1, 60), LIMITS)).toBe(true)
  })

  it('counts how far a descent goes on: the delay, then the pull', () => {
    expect(loss(-2000 * RATE, 3) / FOOT).toBeCloseTo(169, 0)
    expect(loss(5, 3)).toBe(0)
  })
})

describe('the other warnings', () => {
  const flight = async (steps: [number, number, number][], { to = true, ground = 0 } = {}) => {
    // each step: metres before the threshold of runway 06, height above it in feet, climb in ft/min
    const airport = await field(), a = airport.runways[0].ends[0]
    const relief = filled(flat(ground), a.place, 40000), state = watch(), out: string[][] = []
    for (const [before, height, climb] of steps) {
      const place = { ...destination(a.place, a.bearing + Math.PI, Math.max(before, 0)), altitude: a.place.altitude + height * FOOT }
      const at = before >= 0 ? place : { ...destination(a.place, a.bearing, -before), altitude: place.altitude }
      out.push(kinds(look(state, LIMITS, relief, level(at, a.bearing, 45, climb * RATE), [airport], to ? airport : null, [], []).alerts))
    }
    return out
  }

  it('says nothing on a normal approach but five hundred, once', async () => {
    const steps: [number, number, number][] = []
    for (let before = 9000; before > -300; before -= 45) steps.push([before, Math.max(0, before / 0.3048) * Math.tan(3 * D) + 55, -465])
    const said = (await flight(steps)).flat()
    expect(said).toEqual(['advisory call terrain'])
  })
  it('says nothing in a circuit at 800 ft or on a normal climb away', async () => {
    const climb: [number, number, number][] = []
    for (let k = 0; k < 120; k++) climb.push([-1200 - k * 45, k * 15, 900])
    expect((await flight(climb)).flat()).toEqual([])
    expect((await flight(Array.from({ length: 60 }, (_, k) => [4000 + k * 45, 800, 0]))).flat()).toEqual([])
  })
  it('says too fast a descent for its height, more urgently when lower', async () => {
    const [high, middle, low] = await flight([[25 * MILE, 2500, -3000], [25 * MILE, 1700, -3000], [25 * MILE, 1300, -3000]], { to: false })
    expect(high.filter((k) => k.includes('descent'))).toEqual([])
    expect(middle).toContain('caution descent terrain')
    expect(low[0]).toBe('warning descent terrain')
  })
  it('says too low on the way in, and not on a proper path or a level circuit', async () => {
    const [good, low, flatly] = await flight([[3 * MILE, 950, -400], [3 * MILE, 240, -400], [3 * MILE, 800, 0]])
    expect(good).toEqual([])
    expect(low).toContain('caution premature terrain')
    expect(flatly).toEqual([])
    expect((await flight([[3 * MILE, 240, -400]], { to: false }))[0]).not.toContain('caution premature terrain')
  })
  it('says when height is lost after take-off, by the loss or by the rate, near the field and near its heading', async () => {
    const start: [number, number, number][] = [[-1500, 0, 0], [-1700, 60, 600], [-2500, 300, 600]]
    expect((await flight([...start, [-3000, 296, -50]], { to: false }))[3]).toEqual([])
    expect((await flight([...start, [-3000, 250, -100]], { to: false }))[3]).toContain('caution sink terrain')
    expect((await flight([...start, [-3000, 298, -400]], { to: false }))[3]).toContain('caution sink terrain')
    expect((await flight([...start, [-6 * MILE, 250, -400]], { to: false }))[3]).not.toContain('caution sink terrain')
  })
  it('is quiet close in and low, and between the runway ends', async () => {
    const airport = await field(), a = airport.runways[0].ends[0], place = destination(a.place, a.bearing + Math.PI, 700)
    const relief = filled(flat(3), place, 8000)
    expect(once(relief, level({ ...place, altitude: 40 }, a.bearing, 45, -2.4), [airport], airport).alerts.filter((x) => x.kind !== 'call')).toEqual([])
  })
})
