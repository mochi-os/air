// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import ford from '../assets/ford.json'
import { FRAGMENT, VERTEX } from './ocean'
import { type Contract, layout } from './ship'
import {
  AGE,
  BAND,
  GROUP,
  GROUPS,
  LAID,
  LANE,
  LANE_OVER,
  POINTS,
  REACH,
  ROW,
  row,
  SHIPS,
  STEP,
  TRAIL,
  WAKE,
  WAKE_RISE,
  WANDER,
  Wake,
  before,
  BOW,
  hull,
  point,
  reading as carrier_reading,
  type Pose,
} from './wake'

// The carrier's bow wave and wake: the sea's shader draws them from the path
// her stern swept, which Wake keeps from the ship's pose on the clock that
// poses her, and from her waterline in the ship file.
const source = readFileSync(
  fileURLToPath(new URL('./engine.ts', import.meta.url)),
  'utf8'
)
const ship = layout(ford as unknown as Contract)
const waterline = ship.waterline!
const length = waterline.stem - waterline.stern

// A ship steaming steadily on heading h at speed v, at the origin at time 0;
// or turning to port at v/700 rad/s from time 0, straight before it.
function steady(h: number, v: number) {
  return (t: number): Pose => ({
    x: Math.cos(h) * v * t,
    z: -Math.sin(h) * v * t,
    heading: h,
    speed: v,
  })
}
function turning(v: number) {
  const rate = v / 700
  return (t: number): Pose => {
    if (t < 0) return steady(0, v)(t)
    const h = rate * t
    return {
      x: 700 * Math.sin(h),
      z: 700 * (Math.cos(h) - 1),
      heading: h,
      speed: v,
    }
  }
}
function drawn(wake: Wake, time: number, now: Pose) {
  const points = new Float32Array(POINTS * 4)
  const trail = new Float32Array(TRAIL * 2)
  const groups = new Float32Array(GROUPS * 4)
  const result = wake.path(time, now, waterline, points, trail, groups)
  const at = (i: number) => ({
    x: points[i * 4],
    z: points[i * 4 + 1],
    run: points[i * 4 + 2],
    age: points[i * 4 + 3],
  })
  // the trail as the shader reads it: the water's age and her speed when her stern churned it, along metres astern
  const along = (metres: number) => {
    const k = Math.min(Math.max(metres / result.step, 0), TRAIL - 1)
    const i = Math.min(Math.floor(k), TRAIL - 2)
    const f = k - i
    return {
      age: trail[i * 2] + (trail[i * 2 + 2] - trail[i * 2]) * f,
      speed: trail[i * 2 + 1] + (trail[i * 2 + 3] - trail[i * 2 + 1]) * f,
    }
  }
  return { ...result, points, trail, groups, at, along }
}

describe("the ship file's waterline", () => {
  it('runs from the stern to the stem in stations, port inside starboard, a fine bow to a point', () => {
    expect(waterline.stem - waterline.stern).toBeCloseTo(316.11, 1) // the Ford's 316.1 m at the waterline, as measured from the photos (1040 ft, 317.0 m, cited)
    expect(waterline.sides.length).toBeGreaterThan(2)
    expect(waterline.sides.length).toBeLessThanOrEqual(2 * 21)
    for (const [port, starboard] of waterline.sides)
      expect(port).toBeLessThanOrEqual(starboard)
    const stem = waterline.sides[waterline.sides.length - 1]
    expect(stem[1] - stem[0]).toBeLessThan(0.5)
  })
  it('is packed for the shader two stations to a vec4, with its span and its greatest breadth', () => {
    const shape = hull(waterline)
    expect(shape.span).toEqual([
      waterline.stern,
      waterline.stem,
      length / (waterline.sides.length - 1),
      waterline.sides.length,
    ])
    waterline.sides.forEach(([port, starboard], i) => {
      expect(shape.stations[i * 2]).toBeCloseTo(port, 4)
      expect(shape.stations[i * 2 + 1]).toBeCloseTo(starboard, 4)
    })
    expect(shape.beam).toBeCloseTo(41.03, 2) // the Ford's 134 ft (40.8 m) at the waterline, as her stations are resampled
    // a ship without screws in her file draws no races
    expect(shape.screws).toEqual([-1, -1, -1, -1])
    expect(shape.screw).toBe(0)
  })
  it('carries her four screws, a pair either side of her centre line, 6.4 m across, which the engine hands the shader', () => {
    expect(ship.screws!.lateral).toEqual([6, 13])
    expect(ship.screws!.diameter).toBe(6.4)
    const shape = hull(waterline, ship.screws)
    expect(shape.screws).toEqual([6, 13, -1, -1])
    expect(shape.screw).toBe(6.4)
    // and the bow wave's entrance and draught, which the shader reads as wake_bow
    expect(shape.bow).toEqual(BOW)
  })
  it('has the bow wave of its own entrance and draught where the ship file measures them, the Ford keeping hers', () => {
    const shaped = new Function(
      'wake_hull',
      `${/^function wake_shaped\([^\n]*/m.exec(source)![0]}\nreturn wake_shaped;`
    )(hull)
    const kit = { waterline, screws: ship.screws, entrance: 12, draught: 7 }
    expect(shaped({ ...kit, key: 'ford' }).bow).toEqual(BOW)
    const finer = shaped({ ...kit, key: 'burke' }).bow
    expect(finer).toEqual(hull(waterline, ship.screws, { entrance: 12, draught: 7 }).bow)
    expect(finer).not.toEqual(BOW)
    expect(shaped({ ...kit, key: 'burke', draught: undefined }).bow).toEqual(BOW)
    expect(shaped({ key: 'raft' })).toBeNull() // no waterline: neither bow wave nor wake
  })
})

describe('where the ship has been', () => {
  it('places a point of her own frame forward along her heading and to starboard', () => {
    const pose = { x: 100, z: -50, heading: 0.4, speed: 0 }
    const ahead = point(pose, 10, 0)
    expect(ahead.x - 100).toBeCloseTo(10 * Math.cos(0.4), 9)
    expect(ahead.z + 50).toBeCloseTo(-10 * Math.sin(0.4), 9)
    const starboard = point(pose, 0, 10)
    expect(
      (starboard.x - 100) * Math.cos(0.4) - (starboard.z + 50) * Math.sin(0.4)
    ).toBeCloseTo(0, 9) // square to the heading
  })
  it('takes her as steaming steadily on before her track begins', () => {
    const ship = steady(0.7, 15.4)
    const back = before(ship(0), 40)
    const want = ship(-40)
    expect(back.x).toBeCloseTo(want.x, 9)
    expect(back.z).toBeCloseTo(want.z, 9)
    expect(back.heading).toBe(0.7)
  })
  it('samples her every STEP seconds back AGE, and only the new samples as time goes on', () => {
    const wake = new Wake()
    let asked = 0
    const ship = steady(0.3, 2.6)
    const counted = (t: number) => (asked++, ship(t))
    wake.follow(1000.5, counted)
    expect(wake.times[0]).toBeLessThanOrEqual(1000.5 - AGE)
    expect(wake.times[wake.times.length - 1]).toBe(1000)
    for (let i = 1; i < wake.times.length; i++)
      expect(wake.times[i] - wake.times[i - 1]).toBeCloseTo(STEP, 9)
    asked = 0
    wake.follow(1004.1, counted)
    expect(asked).toBe(2)
    expect(wake.times[wake.times.length - 1]).toBe(1004)
    expect(wake.times[0]).toBeLessThanOrEqual(1004.1 - AGE)
    expect(wake.times[1]).toBeGreaterThan(1004.1 - AGE)
  })
  it('starts over when the clock goes back, or leaps past the whole wake', () => {
    const wake = new Wake()
    wake.follow(500, steady(0, 15.4))
    const other = steady(1.0, 2.6)
    wake.follow(20, other)
    expect(wake.times[wake.times.length - 1]).toBe(20)
    expect(wake.poses[wake.poses.length - 1].heading).toBe(1.0)
    wake.follow(20 + AGE + 10, steady(2.0, 2.6))
    expect(wake.poses.every((pose) => pose.heading === 2.0)).toBe(true)
  })
  it('reads a speed the source does not give off where she went', () => {
    const wake = new Wake()
    const ship = steady(0.5, 7)
    wake.follow(100, (t) => ({ ...ship(t), speed: NaN }))
    for (const pose of wake.poses) expect(pose.speed).toBeCloseTo(7, 6)
  })
})

describe('the path the stern swept', () => {
  it('runs back from her stern now along her track, the run along it the distance sailed', () => {
    const ship = steady(0.4, 15.4)
    const wake = new Wake()
    wake.follow(2000.7, ship)
    const now = ship(2000.7)
    const path = drawn(wake, 2000.7, now)
    expect(path.count).toBe(2) // a way with no bend in it is one stretch: every pixel in reach of the wake searches them all
    const lateral = (waterline.sides[0][0] + waterline.sides[0][1]) / 2
    for (let i = 0; i < path.count; i++) {
      const p = path.at(i)
      const stern = point(ship(2000.7 - p.age), waterline.stern, lateral)
      expect(p.x).toBeCloseTo(stern.x - now.x, 2)
      expect(p.z).toBeCloseTo(stern.z - now.z, 2)
      expect(p.run).toBeCloseTo(15.4 * p.age, 2)
    }
    // the trail: every step metres astern the water's age, from her whole history, and her speed then
    for (const metres of [0, 7, 400, 3001, 11000]) {
      expect(path.along(metres).age).toBeCloseTo(metres / 15.4, 3)
      expect(path.along(metres).speed).toBeCloseTo(15.4, 4)
    }
    expect(path.step * (TRAIL - 1)).toBeGreaterThan(15.4 * AGE)
    expect(path.at(1).age).toBe(AGE)
    expect(AGE).toBe(1800) // half an hour: 28 km at 30 kt, as a real carrier's wake stays in sight for tens of kilometres
  })
  it('keeps the points her way bends at, and passes within a hand of the others near her and half a metre far astern', () => {
    // straight for ten minutes, a quarter turn, and straight again for five
    const turn = turning(15.4)
    const quarter = (Math.PI / 2) * (700 / 15.4)
    const ship = (t: number): Pose => {
      if (t < quarter) return turn(t)
      const p = turn(quarter)
      return { ...p, z: p.z - 15.4 * (t - quarter) }
    }
    const wake = new Wake()
    const time = quarter + 300
    wake.follow(time, ship)
    const now = ship(time)
    const path = drawn(wake, time, now)
    expect(path.count).toBeGreaterThan(5)
    expect(path.count).toBeLessThan(POINTS / 3)
    const lateral = (waterline.sides[0][0] + waterline.sides[0][1]) / 2
    for (let i = 0; i < POINTS; i++) {
      // where the path is sampled: closer together near the ship, evenly from 12 minutes back
      const age = i <= 40 ? 720 * (i / 40) ** 2 : 720 + ((AGE - 720) * (i - 40)) / (POINTS - 41)
      const stern = point(ship(time - age), waterline.stern, lateral)
      const [x, z] = [stern.x - now.x, stern.z - now.z]
      let least = Infinity
      for (let k = 1; k < path.count; k++) {
        const [a, b] = [path.at(k - 1), path.at(k)]
        const [ex, ez] = [b.x - a.x, b.z - a.z]
        const f = Math.min(Math.max(((x - a.x) * ex + (z - a.z) * ez) / (ex * ex + ez * ez), 0), 1)
        least = Math.min(least, Math.hypot(x - a.x - ex * f, z - a.z - ez * f))
      }
      expect(least, `${Math.round(age)} s ago`).toBeLessThan(Math.min(0.02 + 0.0005 * 15.4 * age * 1.05, 0.5) + 1e-3)
    }
  })
  it('has no two points together while she moves, between her newest sample and now as anywhere', () => {
    // A stretch of no length reads every point square to it as on the track: a line drawn across the sea.
    const ship = steady(1.1, 2.6)
    const wake = new Wake()
    for (const time of [300, 300.3, 301.9, 302.0, 305.5]) {
      wake.follow(time, ship)
      const path = drawn(wake, time, ship(time))
      for (let i = 1; i < path.count; i++) {
        const a = path.at(i - 1)
        const b = path.at(i)
        expect(
          Math.hypot(b.x - a.x, b.z - a.z),
          `${time} s, stretch ${i}`
        ).toBeGreaterThan(0.5)
      }
    }
  })
  it('bends through her turn: every point astern in it lies on the circle her stern sweeps', () => {
    const ship = turning(15.4)
    const wake = new Wake()
    const time = 150
    wake.follow(time, ship)
    const now = ship(time)
    const path = drawn(wake, time, now)
    const lateral = (waterline.sides[0][0] + waterline.sides[0][1]) / 2
    const radius = Math.hypot(700 + lateral, waterline.stern) // the stern sits off the reference point the turn is about
    let inside = 0
    for (let i = 0; i < path.count; i++) {
      const p = path.at(i)
      if (p.age > time) continue
      const r = Math.hypot(p.x + now.x, p.z + now.z + 700)
      expect(r, `point ${i}, ${Math.round(p.age)} s ago`).toBeCloseTo(radius, 0)
      inside++
    }
    expect(inside).toBeGreaterThan(12) // of the 19 taken 150 s back or less
  })
  it('lays a change of speed in the water where she made it, moving away from her with it, not by stretches between the points', () => {
    // steerage way until 1000 s, then 30 kt: where the fast water ends lies where she was at 1000 s
    const change = 1000
    const ship = (t: number): Pose => ({
      x: 2.6 * Math.min(t, change) + 15.4 * Math.max(t - change, 0),
      z: 0,
      heading: 0,
      speed: t < change ? 2.6 : 15.4,
    })
    const ends = [] as number[]
    for (const after of [20, 20.5, 21, 60, 60.25, 61, 200, 201]) {
      const wake = new Wake()
      wake.follow(change + after, ship)
      const path = drawn(wake, change + after, ship(change + after))
      let end = 0
      for (let metres = 0; metres < 6000; metres += 0.5)
        if (path.along(metres).speed > 9) end = metres
      expect(Math.abs(end - 15.4 * after), `${after} s on`).toBeLessThan(16) // within a history sample of it
      ends.push(end)
    }
    // and it moves away from her as fast as she leaves it: half a second, a quarter, a second later
    expect(ends[1] - ends[0]).toBeCloseTo(7.7, 0)
    expect(ends[2] - ends[0]).toBeCloseTo(15.4, 0)
    expect(ends[4] - ends[3]).toBeCloseTo(3.85, 0)
    expect(ends[5] - ends[3]).toBeCloseTo(15.4, 0)
    expect(ends[7] - ends[6]).toBeCloseTo(15.4, 0)
    // the shader reads both from the trail, by the distance along her way
    expect(WAKE).toContain(
      'vec2 trail=trail_at(along); float age=trail.x, speed=trail.y;'
    )
    expect(source).toContain(
      'u.u_wakes.value.needsUpdate=u.u_trail.value.needsUpdate=true;'
    )
  })
  it('stands still with a ship that does', () => {
    const wake = new Wake()
    const ship = steady(0.2, 0)
    wake.follow(60, ship)
    const path = drawn(wake, 60, ship(60))
    for (let i = 1; i < path.count; i++)
      expect(
        Math.hypot(path.at(i).x - path.at(0).x, path.at(i).z - path.at(0).z)
      ).toBeLessThan(1e-6)
    expect(path.speed).toBe(0)
  })
  it('groups its stretches in circles that hold them, each reaching as far as its Kelvin waves and its wash', () => {
    const ship = turning(15.4) // round and round: a way with a bend at every point
    const wake = new Wake()
    wake.follow(900, ship)
    const path = drawn(wake, 900, ship(900))
    const beam = hull(waterline).beam
    const full = Math.ceil((path.count - 1) / GROUP)
    expect(full).toBeGreaterThan(3)
    for (let k = 0; k < full; k++) {
      const [x, z, radius, reach] = path.groups.slice(k * 4, k * 4 + 4)
      for (
        let i = k * GROUP;
        i <= Math.min((k + 1) * GROUP, path.count - 1);
        i++
      ) {
        expect(
          Math.hypot(path.at(i).x - x, path.at(i).z - z)
        ).toBeLessThanOrEqual(radius + 1e-2) // float32, as below
      }
      const end = path.at(Math.min((k + 1) * GROUP, path.count - 1)).run
      expect(reach).toBeGreaterThanOrEqual(
        0.3536 * Math.min(end + length, REACH * length) - 1e-3
      )
      expect(reach).toBeGreaterThanOrEqual(
        BAND * beam * (2.0 + 0.5 * Math.sqrt(AGE / 60)) // the wash at its oldest, at full power
      )
    }
    expect(path.reach).toBe(REACH * length)
  })
  it('lies in a box along her way that holds all that is drawn of it, and little more behind a ship that has not turned', () => {
    const beam = hull(waterline).beam
    for (const [ship, time] of [[steady(2.2, 15.4), 900], [turning(15.4), 200], [steady(0.7, 0), 60]] as const) {
      const wake = new Wake()
      wake.follow(time, ship)
      const now = ship(time)
      const path = drawn(wake, time, now)
      const [c, s] = path.axis
      expect(Math.hypot(c, s)).toBeCloseTo(1, 9)
      const holds = (x: number, z: number, what: string) => {
        expect(Math.abs(x * c + z * s - path.middle[0]), what).toBeLessThanOrEqual(path.half[0] + 1e-2) // the points are float32
        expect(Math.abs(z * c - x * s - path.middle[1]), what).toBeLessThanOrEqual(path.half[1] + 1e-2)
      }
      for (const fore of [waterline.stern - 4, waterline.stem + 50])
        for (const side of [-140, 140]) {
          const p = point({ ...now, x: 0, z: 0 }, fore, side)
          holds(p.x, p.z, 'the bow wave and the sea against her')
        }
      for (let i = 1; i < path.count; i++) {
        const [a, b] = [path.at(i - 1), path.at(i)]
        const l = Math.hypot(b.x - a.x, b.z - a.z)
        if (l < 1e-3) continue
        for (let f = 0; f <= 1; f += 0.05) {
          const run = a.run + f * l
          const kelvin = 0.3536 * Math.min(run + length, REACH * length)
          const far = Math.max(kelvin, BAND * beam * (2.0 + 0.5 * Math.sqrt(AGE / 60)))
          for (const side of [-far, far]) holds(a.x + f * (b.x - a.x) - (side * (b.z - a.z)) / l, a.z + f * (b.z - a.z) + (side * (b.x - a.x)) / l, `${Math.round(run)} m astern`)
        }
      }
      if (path.count === 2 && now.speed > 0) expect(path.half[1]).toBeLessThan(0.36 * REACH * length)
    }
  })
  it("marks the groups past a short path's end empty", () => {
    const ship = steady(0, 15.4)
    const wake = new Wake()
    wake.follow(10, (t) => (t < 4 ? null : ship(t))) // nothing known before 4 s
    const path = drawn(wake, 10, ship(10))
    expect(path.count).toBeLessThan(POINTS)
    const empty = Math.floor((path.count - 1) / GROUP) + 1
    for (let k = empty; k < GROUPS; k++) expect(path.groups[k * 4 + 2]).toBe(-1)
  })
})

describe("the wash's pattern, laid in the water", () => {
  const lateral = (waterline.sides[0][0] + waterline.sides[0][1]) / 2
  it('counts her stern on as she steams, so a place in the water reads the same however far she has gone', () => {
    // The shader reads the wash's streaks at travelled less the run back from the stern: for the water her
    // stern passed at a moment, that must not change as she steams on.
    const ship = steady(0.6, 15.4)
    const wake = new Wake()
    const passed = 95 // s: the moment her stern passed the water looked at
    let place = NaN
    for (const time of [100, 100.016, 100.5, 101.25, 103, 110, 140]) {
      wake.follow(time, ship)
      const path = drawn(wake, time, ship(time))
      const run = 15.4 * (time - passed) // how far back along her path that water now lies
      const here = path.travelled - run
      if (Number.isNaN(place)) place = here
      expect(here, `${time} s`).toBeCloseTo(place, 6)
    }
  })
  it('counts the way her stern goes through a turn, on its wider circle', () => {
    const ship = turning(15.4)
    const wake = new Wake()
    const radius = Math.hypot(700 + lateral, waterline.stern)
    let first = NaN
    for (let time = 20; time <= 60; time += 1 / 60) {
      wake.follow(time, ship)
      const path = drawn(wake, time, ship(time))
      if (Number.isNaN(first)) first = path.travelled
      if (time > 59.99)
        expect(path.travelled - first).toBeCloseTo(
          (radius * 15.4 * (time - 20)) / 700,
          1
        )
    }
  })
  it('starts over with the wake, and starts again unseen past whole repeats of its lanes and their wandering', () => {
    const ship = steady(0, 15.4)
    const wake = new Wake()
    wake.follow(100, ship)
    drawn(wake, 100, ship(100))
    wake.follow(150, ship)
    expect(drawn(wake, 150, ship(150)).travelled).toBeCloseTo(15.4 * 50, 6)
    wake.follow(20, ship) // a replay sought back
    expect(drawn(wake, 20, ship(20)).travelled).toBe(0)
    wake.follow(5000, ship) // a leap past the whole wake
    expect(drawn(wake, 5000, ship(5000)).travelled).toBe(0)
    for (const repeat of [LANE, LANE_OVER, WANDER]) expect(LAID % repeat).toBe(0)
    // two sets of lanes, which fall together again only after 30 km: no stretch of the wash is seen to come round again
    for (let k = 1; k * LANE < 30000; k++) expect((k * LANE) % LANE_OVER).not.toBe(0)
    const far = new Wake()
    far.travelled = LAID - 10
    far.mark = { ...point(ship(0), waterline.stern, lateral), time: 0 }
    far.follow(1, ship)
    expect(drawn(far, 1, ship(1)).travelled).toBeCloseTo(5.4, 6)
  })
  it('is read where it lies in the water: the lanes at the travelled place, the eddies on the sea chart', () => {
    expect(WAKE).toContain('float water=wake_travelled-along,')
    expect(WAKE).toContain(`vec2(water/${LANE}.0,side/90.0)`)
    expect(WAKE).toContain(`vec2(water/${LANE_OVER}.0+0.37,side/140.0+0.21)`)
    expect(WAKE).toContain(`vec2(water/${WANDER}.0,0.31)`)
    expect(WAKE).toContain('vec2 world=p+wake_origin+u_chart;')
    expect(WAKE).not.toMatch(/along\/\d/) // nothing laid along the run back from her stern now
    expect(WAKE).not.toMatch(/water\/\(/) // nor stretched as it ages, which would stream it through the water
    expect(WAKE).not.toMatch(/texture2D\(u_detail,p\//) // nor about where she is now
  })
})

describe('what the shader draws at steerage way, and the sea breaking on her', () => {
  // The shader's own expressions, evaluated: speed in m/s, sea the wind's speed.
  const smoothstep = (a: number, b: number, x: number) => {
    const t = Math.min(Math.max((x - a) / (b - a), 0), 1)
    return t * t * (3 - 2 * t)
  }
  const clamp = (x: number, a: number, b: number) => Math.min(Math.max(x, a), b)
  const between = (from: string, to: string) => {
    const start = WAKE.indexOf(from)
    expect(start, from).toBeGreaterThan(-1)
    return WAKE.slice(start + from.length, WAKE.indexOf(to, start))
  }
  const expression =
    (text: string, ...names: string[]) =>
    (...values: number[]) =>
      new Function(
        'smoothstep',
        'clamp',
        'max',
        'min',
        'exp',
        'sqrt',
        'mix',
        ...names,
        `return ${text}`
      )(
        smoothstep,
        clamp,
        Math.max,
        Math.min,
        Math.exp,
        Math.sqrt,
        (a: number, b: number, t: number) => a + (b - a) * t,
        ...values
      ) as number
  const churn = expression(between(' churn=', ', slow='), 'speed')
  const breaking = expression(between(' breaking=', ';'), 'sea')
  const smooth = expression(between('\t\t\tslick=', '*exp(-age/calm)'), 'speed')
  const lasting = (name: string, to: string) => {
    const f = expression(between(` ${name}=`, to), 'sea', 'slow', 'speed')
    return (speed: number, sea: number) =>
      f(sea, Math.max(speed, 0.3), speed) * speed // metres astern it lasts, e-folding
  }
  const white = (speed: number, sea: number) => {
    const text = between('slow=max(speed,0.3);\n\t\t\tfloat white=', ', green=')
    return expression(text, 'sea', 'slow', 'speed')(sea, Math.max(speed, 0.3), speed) * speed
  }
  const green = lasting('green', ', calm=')
  const calm = lasting('calm', ';')
  const trades = 12.9
  it('churns the water at steerage way a third as hard as at full speed, not a fiftieth', () => {
    expect(churn(0)).toBe(0)
    expect(churn(2.6)).toBeGreaterThan(0.3)
    expect(churn(2.6)).toBeLessThan(0.5)
    expect(churn(15.4)).toBe(1)
    expect(smooth(2.6)).toBeGreaterThan(0.5)
    expect(smooth(15.4)).toBe(1)
  })
  it('lasts at steerage way as far as the screws go on churning it, and at speed as long as the sea lets it', () => {
    expect(white(2.6, trades)).toBeGreaterThanOrEqual(100)
    expect(green(2.6, trades)).toBeGreaterThanOrEqual(300)
    expect(calm(2.6, trades)).toBeGreaterThanOrEqual(600)
    // At speed the screws churn far harder, so it lasts far further: white for most of a kilometre in the trades,
    // its smooth band for kilometres, each well past steerage way's, and the sea still undoes it sooner than a calm.
    expect(white(15.4, trades)).toBeGreaterThan(800)
    expect(white(15.4, trades)).toBeGreaterThan(5 * white(2.6, trades))
    expect(green(15.4, trades)).toBeGreaterThan(4 * green(2.6, trades))
    expect(calm(15.4, trades)).toBeGreaterThan(4000)
    for (const last of [white, green, calm])
      expect(last(15.4, trades)).toBeLessThan(last(15.4, 0))
  })
  it('is as broad as her flight deck at speed, leaving the transom at half that and spreading slowly, and less than half as broad at steerage way', () => {
    const power = expression(between('float power=', ', spread='), 'speed')
    const spread = expression(
      between('power=smoothstep(3.0,14.0,speed), spread=', ', behind='),
      'hull_beam',
      'age',
      'power',
      'along'
    )
    expect(power(2.6)).toBe(0)
    expect(power(15.4)).toBe(1)
    expect(spread(41, 0, 1, 80)).toBeCloseTo(82, 6) // twice her breadth once clear of the transom: her flight deck's
    expect(spread(41, 0, 1, 0)).toBeCloseTo(0.55 * 82, 6) // leaving the transom
    expect(spread(41, 65, 1, 1000) / 41).toBeGreaterThan(2.4) // a kilometre astern at 30 kt
    expect(spread(41, 65, 1, 1000) / 41).toBeLessThan(2.6)
    expect(spread(41, 0, 0, 80)).toBeCloseTo(0.6 * spread(41, 0, 1, 80), 6)
    // its white thins out toward its edge, with nowhere a step
    const within = expression(between(', within=', '*behind;'), 'edge')
    expect(within(0.4)).toBe(1)
    expect(within(1.2)).toBe(0)
    for (let edge = 0; edge < 1.3; edge += 0.05) expect(Math.abs(within(edge + 0.05) - within(edge))).toBeLessThan(0.15)
  })
  it("clears from its middle first, its screws' races later and its edges last, so its white never ends square across", () => {
    const worn = expression(between('float worn=', ','), 'age', 'last')
    const spent = expression(between(', spent=', ';'), 'age', 'last')
    const white = expression(
      between('float fresh=', '*(0.88+0.75*eddy('),
      'churn',
      'within',
      'age',
      'last',
      'power',
      'rim',
      'races',
      'worn',
      'spent'
    )
    const fresh = (
      churn: number,
      within: number,
      age: number,
      last: number,
      power: number,
      rim: number,
      races: number
    ) =>
      white(
        churn,
        within,
        age,
        last,
        power,
        rim,
        races,
        worn(age, last),
        spent(age, last)
      )
    const last = 54 // s: its white's lasting at 30 kt in the trades (white above)
    const middle = (age: number) => fresh(1, 1, age, last, 1, 5, 0) // clear of the races and the edge bands
    const race = (age: number) => fresh(1, 1, age, last, 1, 5, 1)
    const edge = (age: number) => fresh(1, 1, age, last, 1, 0, 0)
    for (const age of [60, 120, 240]) {
      expect(race(age)).toBeGreaterThan(1.5 * middle(age))
      expect(edge(age)).toBeGreaterThan(race(age))
    }
    // white across its breadth as it leaves her; at 30 kt its edges keep some 4 km astern, its middle long clear
    expect(middle(0)).toBeGreaterThan(0.9)
    expect(race(120)).toBeGreaterThan(0.2)
    expect(edge(4000 / 15.4)).toBeGreaterThan(0.1)
    expect(middle(4000 / 15.4)).toBeLessThan(0.01)
    // at steerage way the screws only churn it: no races, and its white lasts as long as their churn
    expect(fresh(1, 1, last, last, 0, 5, 0)).toBeCloseTo(0.95 * Math.exp(-1), 9)
    expect(fresh(0.39, 1, 30, last, 0, 5, 1)).toBeCloseTo(
      fresh(0.39, 1, 30, last, 0, 5, 0),
      9
    )
    // a race behind each of the ship file's screws, spreading as the water ages, and its share where it is narrower than the pixel
    expect(WAKE).toContain(
      'float r=0.35*wake_screw+0.6*sqrt(age), seen=sqrt(r*r+0.25*px*px);'
    )
    expect(WAKE).toContain(
      'float d=(y-o)/seen; races=1.0-(1.0-races)*(1.0-r/seen*exp(-d*d)); } }'
    )
    // how long it lasts differs from stretch to stretch of the water, by the lane it lies in, and goes with the
    // water's age and its place across the wash alone: no length of it ends at a set distance behind her
    expect(WAKE).toContain(
      'float last=white*(0.8+0.4*smoothstep(0.3,0.7,lanes))*(1.0+1.2*uneven), edge=y*(0.9+0.2*lanes)/max((0.45+0.15*power)*width,1.0);'
    )
  })
  it('breaks the sea white on her in a working breeze and never in a calm', () => {
    expect(breaking(0)).toBe(0)
    expect(breaking(5)).toBe(0)
    expect(breaking(trades)).toBeGreaterThan(0.8)
    expect(WAKE).toContain('if((v>0.5||breaking>0.0)&&')
    expect(WAKE).toContain(
      'float phase=-dot(world,u_downwind)/wavelength+u_time*sea_drift(vec2(pace/wavelength,0.0)).x+texture2D(u_detail,world/170.0).b-0.5;'
    ) // crests laid in the water, running downwind, seamless as the sea's clock wraps, their lines wandering
  })

  // The flight deck overhangs the bow's waterline (13 m past the stem, 12 m and more to either side), so what
  // the bow does is seen from above only where it reaches out past the deck's edge.
  const deck = ship.outline as number[][]
  const tip = Math.max(...deck.map((p) => p[0])) - waterline.stem
  const stem = waterline.sides[waterline.sides.length - 1]
  const middle = (stem[0] + stem[1]) / 2
  const across = (fore: number, board: number, points: number[][]) => {
    // how far out from the stem's centre line an outline reaches, to starboard (board 1) or port (-1), at a station
    let most = 0
    points.forEach((a, i) => {
      const b = points[(i + 1) % points.length]
      if ((a[0] - fore) * (b[0] - fore) > 0 || a[0] === b[0]) return
      const z = a[1] + ((b[1] - a[1]) * (fore - a[0])) / (b[0] - a[0])
      most = Math.max(most, board * (z - middle))
    })
    return most
  }
  // The shader's own bow wave surface, run as written: its height in metres at a point of her frame.
  const surface = (() => {
    const start = WAKE.indexOf('float bow_height(')
    expect(start).toBeGreaterThan(-1)
    const open = WAKE.indexOf('{', start)
    const body = WAKE.slice(open + 1, WAKE.indexOf('}', open))
      .replace(/\/\/.*$/gm, '')
      .replace(/float /g, 'let ')
    const f = new Function(
      'max',
      'min',
      'exp',
      'wake_bow',
      'back',
      'lateral',
      'v',
      'fine',
      'sqrt',
      body
    )
    const bow = { x: BOW[0], y: BOW[1] } // the shader's wake_bow, as the engine hands it the ship's
    return (back: number, lateral: number, v: number, fine = 0) =>
      f(Math.max, Math.min, Math.exp, bow, back, lateral, v, fine, Math.sqrt) as number
  })()
  const kelvin = Math.tan(Math.asin(1 / 3))
  // the crest at a station: the lateral where the surface stands highest
  const ridge = (back: number, v: number) => {
    let best = 0
    for (let l = 0; l < 120; l += 0.02)
      if (surface(back, l, v) > surface(back, best, v)) best = l
    return best
  }
  const breaks = expression(between(', broken=', ';'), 'height')
  // Noblesse et al.'s height for a fine bow's bow wave (J. Fluid Mech. 600, 2008): 2.2 tan a / ((1 + F) cos a) of
  // v^2/g, F = v / sqrt(g D), for her waterline's entrance (tan a 0.11) and her 11.3 m draft
  const measured = (v: number) => {
    const a = Math.atan(0.11)
    const F = v / Math.sqrt(9.81 * 11.3)
    return (((2.2 * Math.tan(a)) / ((1 + F) * Math.cos(a))) * v * v) / 9.81
  }
  it("is a wave: a ridge her stem heaps up and sends off along the Kelvin wedge's edge, as high as a fine bow's is measured", () => {
    for (const v of [7.7, 10.3, 15.4])
      for (const back of [20, 60, 100])
        expect(Math.abs(ridge(back, v) - kelvin * back)).toBeLessThan(0.05)
    for (const v of [2.6, 5.1, 7.7, 10.3, 15.4])
      expect(surface(0, 0, v) / measured(v)).toBeCloseTo(1, 3)
    // so at half speed it stands more than the quarter of full speed's height v^2 alone would give
    expect(surface(0, 0, 7.7) / surface(0, 0, 15.4)).toBeGreaterThan(0.33)
    // and it dies away over her bow's own 12 m and a sixth of its wavelength, 2 pi v^2/g
    for (const v of [5.1, 7.7, 15.4]) {
      const decay = 12 + (2 * Math.PI * v * v) / 9.81 / 6
      expect(surface(decay, kelvin * decay, v) / surface(0, 0, v)).toBeCloseTo(
        Math.exp(-1),
        2
      )
    }
    // at and ahead of the stem only a point, never a disc or a front: within a few metres of it, nothing
    expect(surface(0, 3, 15.4) / surface(0, 0, 15.4)).toBeLessThan(0.001)
    expect(surface(-3, 0, 15.4) / surface(0, 0, 15.4)).toBeLessThan(0.15)
    // one smooth surface: no step anywhere, across the stem or out from it
    expect(
      Math.abs(surface(1e-6, 0, 15.4) - surface(-1e-6, 0, 15.4))
    ).toBeLessThan(1e-4)
    for (let l = 0; l < 60; l += 0.5)
      expect(
        Math.abs(surface(40, l + 0.01, 15.4) - surface(40, l, 15.4))
      ).toBeLessThan(0.01)
  })
  // how far aft along its crest it breaks white enough to show, a tenth of the water white
  const reach = (v: number) => {
    let most = 0
    for (let back = 0; back < 300; back += 0.5)
      if (breaks(surface(back, kelvin * back, v)) >= 0.1) most = back
    return most
  }
  it('is shaded by how steeply its own surface rises, at every range', () => {
    const start = WAKE.indexOf('vec2 bow_lean(')
    const body = WAKE.slice(WAKE.indexOf('{', start) + 1, WAKE.indexOf('}', start)).replace(/\/\/.*$/gm, '').replace(/float /g, 'let ')
    const lean = new Function('max', 'min', 'sqrt', 'smoothstep', 'vec2', 'back', 'lateral', 'v', 'fine', body)
    const smoothstep = (a: number, b: number, x: number) => { const t = Math.min(Math.max((x - a) / (b - a), 0), 1); return t * t * (3 - 2 * t) }
    const step = 1e-4
    for (const v of [2.6, 15.4])
      for (const fine of [0, 3, 20])
        for (const [back, lateral] of [[-2, 0.5], [-0.8, 1.5], [1, 0], [5, 2.5], [20, 6], [60, 24], [150, 50]]) {
          const height = surface(back, lateral, v, fine)
          const [aft, out] = lean(Math.max, Math.min, Math.sqrt, smoothstep, (x: number, y: number) => [x, y], back, lateral, v, fine) as number[]
          const where = `${v} m/s, ${back} m aft, ${lateral} m out, seen ${fine} m apart`
          expect(aft * height, where).toBeCloseTo((surface(back + step, lateral, v, fine) - surface(back - step, lateral, v, fine)) / (2 * step), 5)
          expect(out * height, where).toBeCloseTo((surface(back, lateral + step, v, fine) - surface(back, lateral - step, v, fine)) / (2 * step), 5)
        }
  })
  it('overturns as a fine bow does, its white growing with its height, all of it foam laid in the water', () => {
    expect(breaks(0.2)).toBe(0)
    expect(breaks(1.3)).toBe(1)
    // at steerage way only a ripple; at 10 kt some white at the stem; at full speed all white there
    expect(breaks(surface(0, 0, 2.6))).toBe(0)
    expect(breaks(surface(0, 0, 5.14))).toBeGreaterThan(0.05)
    expect(breaks(surface(0, 0, 15.4))).toBe(1)
    expect(WAKE).toContain('foam=froth(white*(0.9+0.5*eddy(world,71.0)),world,34.0,1.0);')
    // what broke stays where it broke, going as she leaves it, and never whiter than where it broke
    expect(WAKE).toContain('if(met<back) broken=max(broken,0.7*smoothstep(0.2,1.3,bow_height(met,lateral,v,0.0))*exp(-(back-met)/(3.0*max(v,0.5))));')
    // nothing painted on: no collar, band, crest mask, spill or taper of its own
    for (const shape of ['collar', 'cap=', 'float crest', 'spill', 'taper', 'band=']) expect(WAKE).not.toContain(shape)
  })
  it('shows white further aft the faster she goes, for about a quarter of her length at full speed', () => {
    expect(reach(7.72)).toBeGreaterThan(5) // 15 kt
    expect(reach(10.29)).toBeGreaterThan(reach(7.72) + 8) // 20 kt
    expect(reach(15.43)).toBeGreaterThan(50) // 30 kt
    expect(reach(15.43)).toBeLessThan(105)
  })
  it('fades where it is finer than what reads it, the pixel or the mesh, and never stands higher for being read coarsely', () => {
    for (const back of [0, 20, 60]) {
      const crest = kelvin * back
      expect(surface(back, crest, 15.4, 40)).toBeLessThan(0.4 * surface(back, crest, 15.4))
      for (const fine of [1, 5, 40]) expect(surface(back, crest, 15.4, fine)).toBeLessThanOrEqual(surface(back, crest, 15.4))
    }
  })
  it('shades the sea with its slope, as a wave does', () => {
    expect(WAKE).toContain(
      'vec2 rise=height*bow_lean(back,lateral,v,px), gradient=-rise.x*vec2(c,-s)+(across>middle?1.0:-1.0)*rise.y*vec2(s,c);'
    )
    expect(WAKE).toContain(
      'lean-=gradient*min(1.0,0.35/max(length(gradient),1.0e-4));'
    )
  })
  // how far past the deck's edge its white reaches, at its furthest 30-70 m aft, on the side where it reaches least
  const past = (v: number) =>
    Math.min(
      ...[1, -1].map((board) => {
        let most = -Infinity
        for (let back = 30; back <= 70; back += 2)
          for (let l = 0; l < 80; l += 0.5)
            if (breaks(surface(back, l, v)) > 0)
              most = Math.max(
                most,
                l - across(waterline.stem - back, board, deck)
              )
        return most
      })
    )
  it('at speed runs out past the deck that overhangs her bow, and at steerage way stays under it, as the real ship does', () => {
    expect(tip).toBeGreaterThan(12)
    expect(past(15.4)).toBeGreaterThan(5)
    expect(past(2.6)).toBe(-Infinity) // nothing breaks at all
  })
  it("throws the sea's white out off her from the hull as it falls back, left behind as she steams on", () => {
    const spread = expression(
      between(', spread=', ';'),
      'breaking',
      'exposed',
      'since'
    )
    const burst = expression(
      between('float burst=', ';'),
      'breaking',
      'exposed',
      'hard',
      'since'
    )
    const b = breaking(trades)
    expect(spread(b, 1, 0)).toBeLessThanOrEqual(1.5) // it starts at the hull
    expect(spread(b, 1, 2)).toBeGreaterThan(6) // and is thrown out off the bow
    expect(spread(b, 0, 2)).toBeLessThanOrEqual(1.5) // but runs along her flanks
    expect(burst(b, 1, 1, 0)).toBe(0) // it whitens, it does not switch on
    expect(burst(b, 1, 1, 0.3)).toBeLessThan(burst(b, 1, 1, 0.8))
    expect(burst(b, 1, 1, 0.8)).toBeLessThan(burst(b, 1, 1, 1.4)) // building over a second and a half
    // thinning out at a ragged edge as it spreads, never a sheet whitened full on the crest's line
    expect(WAKE).toContain(
      'thrown=burst*(1.0-smoothstep(0.5*spread,spread,off+0.8*spread*eddy(world,29.0)))*step(-0.5,off);'
    )
    expect(burst(b, 0, 1, 1)).toBeLessThan(0.5 * burst(b, 1, 1, 1)) // less on her flanks than at the bow
    expect(WAKE).toContain('float then=fore+v*since;') // the water it lies in was that much further forward along her when the crest struck
    // and gone before the next crest strikes, so nothing vanishes as it does
    const pace = 0.8 * trades
    const period = (2 * Math.PI * pace) / 9.81 // the wavelength 2 pi c^2 / g over the crests' speed
    expect(burst(b, 1, 1, period)).toBeLessThan(0.08)
  })
  it('draws foam as threads in the water that part as it goes, and from afar as white as they were', () => {
    const start = WAKE.indexOf('float froth(')
    const body = WAKE.slice(WAKE.indexOf('{', start) + 1, WAKE.indexOf('\tvoid wake_at', start))
    // the cover froth gives at one place, whose eddies there stand so far from nothing: along a thread's middle, 0
    const threads = (white: number, off: number) => {
      const bare = expression(body.slice(body.indexOf('float bare=') + 11, body.indexOf('; return mix(smoothstep(bare')), 'white')
      const cover = expression(body.slice(body.lastIndexOf('return mix(') + 11, body.lastIndexOf(',even,fine)')), 'white', 'bare', 'm')
      const own = expression(body.slice(body.indexOf('white=(') + 6, body.indexOf('; float fine=')), 'white')(white)
      return cover(own, bare(own), off)
    }
    const even = (white: number) => {
      const own = expression(body.slice(body.indexOf('white=(') + 6, body.indexOf('; float fine=')), 'white')(white)
      return expression(body.slice(body.indexOf('even=') + 5, body.indexOf('; if(fine>=1.0)')), 'white')(own)
    }
    // a sheet where it is thrown up; as it goes the clear water opens between the threads, and the threads last longest
    expect(threads(1, 0.2)).toBeGreaterThan(0.5)
    expect(threads(0.5, 0.2)).toBeLessThan(0.05)
    expect(threads(0.5, 0)).toBeGreaterThan(0.6)
    for (const off of [0, 0.05, 0.1, 0.2])
      for (let white = 0.1; white < 1; white += 0.1) expect(threads(white, off)).toBeLessThanOrEqual(threads(white + 0.1, off) + 1e-9)
    // its last threads fade out: nothing stale stands out bright
    expect(threads(0.1, 0)).toBeLessThan(0.15)
    expect(threads(0.02, 0)).toBeLessThan(0.01)
    // the even cover it becomes as they grow too fine for the pixel goes the same way, without a step, and has gone too
    expect(even(1)).toBeGreaterThan(0.85)
    expect(even(0.05)).toBeLessThan(0.02)
    for (let white = 0; white < 1; white += 0.05) expect(even(white + 0.05) - even(white)).toBeLessThan(0.12)
  })
})

describe('the Kelvin waves the shader draws', () => {
  // The shader's two roots, the transverse and the divergent wave whose phase is stationary at a point a
  // ratio r off the track: tan(theta) = t solving t / (1 + 2 t^2) = r. Both meet at the wedge's edge.
  const roots = (r: number) => {
    const disc = Math.sqrt(Math.max(1 - 8 * r * r, 0))
    return [(2 * r) / (1 + disc), (1 + disc) / (4 * r)]
  }
  it("are the shader's own expressions", () => {
    expect(WAKE).toContain('y>=0.3536*x) return 0.0;')
    expect(WAKE).toContain('disc=sqrt(max(1.0-8.0*r*r,0.0))')
    expect(WAKE).toContain(
      'float t=2.0*r/(1.0+disc), q=sqrt(1.0+t*t), phase=k0*(x-y*t)*q,'
    )
    expect(WAKE).toContain(
      't=(1.0+disc)/(4.0*max(r,1.0e-4)); q=sqrt(1.0+t*t); phase=k0*(x-y*t)*q;'
    )
    expect(WAKE.match(/\*sin\(phase\)\*vec2\(1\.0,-t\)\/q[;,]/g)?.length).toBe(2)
    expect(WAKE).toContain('k0=9.81/max(speed*speed,0.25)')
    // they die away into the wedge's edge over at least 6 m rather than stopping at it, and grow over her first half
    // length, where the bow wave itself is the wave: no straight line in the sea's shading or the crests' white
    expect(WAKE).toContain(
      '*(1.0-smoothstep(0.3536*x-max(0.044*x,6.0),0.3536*x,y))*smoothstep(0.0,0.5*waterline,x);'
    )
  })
  it("stand out at speed, their crests breaking white along the wedge's edges for a few hull lengths, and are nothing at steerage way", () => {
    const smoothstep = (a: number, b: number, x: number) => {
      const t = Math.min(Math.max((x - a) / (b - a), 0), 1)
      return t * t * (3 - 2 * t)
    }
    const read = (from: string, to: string, ...names: string[]) => {
      const start = WAKE.indexOf(from)
      expect(start, from).toBeGreaterThan(-1)
      const text = WAKE.slice(start + from.length, WAKE.indexOf(to, start))
      return (...values: number[]) =>
        new Function('smoothstep', ...names, `return ${text}`)(
          smoothstep,
          ...values
        ) as number
    }
    const length = waterline.stem - waterline.stern
    const froude = (speed: number) => speed / Math.sqrt(9.81 * length)
    const steep = read(' steep=', ';', 'froude')
    const text = 'smoothstep(0.15,0.30,froude)' + WAKE.slice(WAKE.indexOf('*smoothstep(0.10,0.30,y/max(x,1.0))'), WAKE.indexOf(';\n\t\tif(cusp*crest.y>0.0)')).replace('y/max(x,1.0)', 'r')
    const cusp = (froude: number, r: number, x: number, waterline: number) =>
      new Function('smoothstep', 'froude', 'r', 'x', 'waterline', `return ${text}`)(smoothstep, froude, r, x, waterline) as number
    expect(WAKE).toContain('cusp=smoothstep(0.15,0.30,speed/sqrt(9.81*waterline))*')
    expect(steep(froude(2.6))).toBe(0)
    expect(steep(froude(15.4))).toBeGreaterThan(0.15) // steep enough to show through the trades' sea
    expect(cusp(froude(15.4), 0.33, 1.5 * length, length)).toBeGreaterThan(0.5)
    expect(cusp(froude(15.4), 0.1, 1.5 * length, length)).toBe(0) // only along the edges
    expect(cusp(froude(15.4), 0.33, 5 * length, length)).toBe(0) // and only near her
    expect(cusp(froude(2.6), 0.33, 1.5 * length, length)).toBe(0)
    // on the divergent wave's crests, faint, and in stretches hundreds of metres long: shorter ones read as dashes from the air
    expect(WAKE).toContain('foam=max(foam,0.4*cusp*min(crest.y,1.0)*kept*smoothstep(0.78,1.0,crest.x+0.3*eddy(world,83.0))*smoothstep(-0.05,0.35,eddy(world,2300.0)+0.35*eddy(world,610.0)))')
  })
  it('raise the sea itself: its mesh is lifted by the bow wave, the stern wave and the Kelvin waves the shading leans by', () => {
    const sea = VERTEX(WAKE_RISE)
    expect(sea).toContain('d.y+=wakes_rise(wp.xz,gap);')
    for (const wave of ['bow_height(', 'stern_height(', 'ship_waves(']) {
      expect(WAKE_RISE.slice(WAKE_RISE.indexOf('float wakes_rise(')).includes(wave), wave).toBe(true)
      expect(WAKE.slice(WAKE.indexOf('void wake_at(')).includes(wave), wave).toBe(true)
    }
  })
  it('meet a point inside the 19.47 degree wedge with the phase and slope of the wave stationary there', () => {
    for (const r of [0.01, 0.1, 0.2, 0.3, 0.35]) {
      for (const t of roots(r)) {
        expect(t / (1 + 2 * t * t)).toBeCloseTo(r, 9)
        // A wave at angle a to the track, x = 1 astern and y = r off it, has phase (x cos a + y sin a) / cos^2 a
        // (over k0). It is stationary at a = -atan(t), where the shader's phase (x - y t) q must equal it, and
        // the phase's gradient - the slope's direction - runs along (1, -t).
        const phase = (a: number, x = 1, y = r) =>
          (x * Math.cos(a) + y * Math.sin(a)) / Math.cos(a) ** 2
        const a = -Math.atan(t)
        expect((phase(a + 1e-6) - phase(a - 1e-6)) / 2e-6).toBeCloseTo(0, 4)
        const q = Math.sqrt(1 + t * t)
        expect((1 - r * t) * q).toBeCloseTo(phase(a), 9)
        const gradient = [
          (phase(a, 1 + 1e-6) - phase(a, 1 - 1e-6)) / 2e-6,
          (phase(a, 1, r + 1e-6) - phase(a, 1, r - 1e-6)) / 2e-6,
        ]
        expect(gradient[1] / gradient[0]).toBeCloseTo(-t, 6)
      }
    }
    expect(Math.atan(Math.sqrt(1 / 8)) * (180 / Math.PI)).toBeCloseTo(19.47, 2)
    const [a, b] = roots(0.3536)
    expect(a).toBeCloseTo(b, 2)
  })
  it('run along the track at the wavelength 2 pi v^2 / g', () => {
    const v = 15.4
    const k0 = 9.81 / (v * v)
    const [t] = roots(1e-9)
    const q = Math.sqrt(1 + t * t)
    expect((2 * Math.PI) / (k0 * q * q)).toBeCloseTo(
      (2 * Math.PI * v * v) / 9.81,
      6
    ) // 152 m at 30 kt
  })
  it('read as many stretches and groups as the path carries', () => {
    expect(GROUPS * GROUP).toBe(POINTS - 1)
    expect(WAKE).toContain(`vec4 group=wake_number(${POINTS}+k);`)
    expect(WAKE).toContain(`for(int j=0;j<${GROUP};j++)`)
  })
})

describe("the engine's wake", () => {
  it("reads the ship's speed and how far back her track is known from the core", () => {
    expect(carrier_reading([1, 2, 0.3, 1, 15.4, 120])).toEqual({
      x: 1,
      z: 2,
      heading: 0.3,
      closed: true,
      speed: 15.4,
      known: 120,
    })
    expect(carrier_reading([1, 2, 0.3, 0, 2.6, -Infinity])?.known).toBe(
      -Infinity
    )
    const older = carrier_reading([1, 2, 0.3, 0]) // a core that predates them
    expect(older?.speed).toBeNaN()
    expect(older?.known).toBe(-Infinity)
    expect(carrier_reading([1, NaN, 0, 0])).toBeNull()
    expect(carrier_reading(null)).toBeNull()
  })
  it('takes her as steaming steadily on before the earliest time her track covers', () => {
    const lift = (name: string) => {
      const start = source.search(new RegExp(`function ${name}\\(`))
      let depth = 0
      for (let i = source.indexOf('{', start); i < source.length; i++) {
        if (source[i] === '{') depth++
        else if (source[i] === '}' && --depth === 0)
          return source.slice(start, i + 1)
      }
      throw new Error(name)
    }
    const known = 50
    const ship = steady(0.9, 15.4)
    // the core's track begins at 50 s with a turn: carried back, it would circle
    let asked = 0
    const core = (t: number) => (
      asked++,
      t >= known
        ? { ...ship(t), closed: false, known }
        : { x: 0, z: 0, heading: 9, speed: 15.4, closed: false, known }
    )
    const { ship_known, ship_past } = new Function(
      'flight_carrier',
      'wake_before',
      `const hand={ number:2 }; ${lift('ship_known')}\n${lift('ship_past')}\nreturn { ship_known, ship_past };`
    )((t: number, number: number) => (number === 2 ? core(t) : null), before)
    expect(ship_known(80)).toMatchObject(ship(80))
    const back = ship_known(10)
    expect(back.x).toBeCloseTo(ship(10).x, 6)
    expect(back.z).toBeCloseTo(ship(10).z, 6)
    expect(back.heading).toBe(0.9)
    // half an hour of her wake is laid as a flight begins, nearly all of it before her track: the core is asked for that once
    const past = ship_past()
    asked = 0
    for (let t = known - 1800; t < known; t += 2) expect(past(t)).toEqual(before({ ...ship(known), closed: false, known } as never, known - t))
    expect(asked).toBe(2)
    expect(past(80)).toMatchObject(ship(80))
    expect(source).toMatch(/wake\.follow\(time,playback\?source:ship_past\(\)\);/)
  })
  it("draws a recording's ship in a replay, her heading from its compass yaw, steaming on past her last sample", () => {
    const lift = (name: string) => {
      const start = source.search(new RegExp(`^function ${name}\\(`, 'm'))
      let depth = 0
      for (let i = source.indexOf('{', start); i < source.length; i++) {
        if (source[i] === '{') depth++
        else if (source[i] === '}' && --depth === 0)
          return source.slice(start, i + 1)
      }
      throw new Error(name)
    }
    const scene = { x: 5, y: 0, z: 6, yaw: 70, vx: -3, vy: 0, vz: 4 }
    const recorded = (hand: unknown) =>
      new Function(
        'playback',
        'playback_scene',
        'hand',
        'D2R',
        `${lift('ship_scene')}\n${lift('ship_recorded')}\nreturn ship_recorded;`
      )({}, () => [scene], hand, Math.PI / 180) as (t: number) => Pose | null
    const sailed = recorded({ recording: { times: [10, 11, 12] } })
    const pose = sailed(12)!
    expect(pose).toMatchObject({ x: 5, z: 6, speed: 5 })
    expect(pose.heading).toBeCloseTo(Math.PI / 2 - (70 * Math.PI) / 180, 9) // as the replay poses the ship
    expect(sailed(12.8)!.x).toBeCloseTo(5 - 3 * 0.8, 9) // she is recorded once a second, and the recording ends between two
    expect(sailed(12.8)!.z).toBeCloseTo(6 + 4 * 0.8, 9)
    expect(source).toMatch(
      /function carrier_place\(at,yaw\)\{[^\n]*heading=Math\.PI\/2-yaw;/
    )
    expect(recorded({ recording: null })(12)).toBeNull() // a recording made before the ship sailed
  })
  it("lays every ship's wake in a row of her own, as the shader reads them", () => {
    const lift = (name: string) => {
      const start = source.search(new RegExp(`^function ${name}\\(`, 'm'))
      let depth = 0
      for (let i = source.indexOf('{', start); i < source.length; i++) {
        if (source[i] === '{') depth++
        else if (source[i] === '}' && --depth === 0)
          return source.slice(start, i + 1)
      }
      throw new Error(name)
    }
    const shape = hull(waterline, ship.screws)
    const poses = [steady(0.4, 15.4), steady(-1.2, 2.6)]
    const u = {
      u_wakes: { value: { image: { data: new Float32Array(ROW * 4 * 3) }, needsUpdate: false } },
      u_trail: { value: { image: { data: new Float32Array(TRAIL * 2 * 3) }, needsUpdate: false } },
      u_wake_ships: { value: 0 },
      u_wake_sea: { value: 0 },
    }
    const engine = (shapes: unknown[]) =>
      new Function(
        'ocean_mat', 'shapes', 'poses', 'Wake', 'wake_row', 'waterline',
        `const WAKE_SHIPS=${SHIPS}, WAKE_ROW=${ROW}, WAKE_TRAIL=${TRAIL}, WAKE_POINTS=${POINTS}, WAKE_GROUPS=${GROUPS}, running=true, playback=null, playback_clock=0, carrier_time=100, weather=()=>({ wind:{ x:3, z:4 } });
        const HOME={ sea:(x,z)=>({ point:{ x, z } }) }, theatre={ charted:null }, chart_point=(p)=>({ x:p.x+1000, z:p.z-2000 }), earth_vector=(_,v)=>({ x:v.x, z:v.z });
        const SHIP={ waterline }, ship_recorded=null, hands=shapes.map((shape,i)=>({ row:-1, shape, pose:poses[i], wake:new Wake() }));
        let hand, wake, wake_shape; const ship_known=(t)=>hand.pose(t), ship_past=()=>ship_known, ships_each=(f)=>{ for(const b of hands){ hand=b; wake=b.wake; wake_shape=b.shape; f(b); } };
        ${lift('wake_frame')}\n${lift('wake_draw')}\nwake_frame(); return hands.map(b=>b.row);`
      )({ uniforms: u }, shapes, poses, Wake, row, waterline) as number[]
    expect(engine([shape, shape])).toEqual([0, 1])
    expect(u.u_wake_ships.value).toBe(2)
    expect(u.u_wake_sea.value).toBe(5)
    expect(u.u_wakes.value.needsUpdate && u.u_trail.value.needsUpdate).toBe(true)
    for (const [k, pose] of poses.entries()) {
      const read = (i: number) => Array.from(u.u_wakes.value.image.data.subarray((k * ROW + i) * 4, (k * ROW + i) * 4 + 4))
      const tail = ROW - 7
      const now = pose(100)
      // what wakes_at reads, each at the place it reads it from
      const [place, box, way, span, screws, sizes, last] = [0, 1, 2, 3, 4, 5, 6].map((i) => read(tail + i))
      expect(place[0]).toBeCloseTo(now.x + 1000, 2)
      expect(place[1]).toBeCloseTo(now.z - 2000, 2)
      expect(way).toEqual([expect.closeTo(1, 6), expect.closeTo(0, 6), expect.closeTo(now.heading, 5), expect.closeTo(now.speed, 5)])
      // the box as wake_of takes it: a point of the engine's frame, by the ship's place, turned into the box's axes about its middle
      const within = (x: number, z: number) => [Math.abs(box[0] * x - box[1] * z - place[2]) / box[2], Math.abs(box[1] * x + box[0] * z - place[3]) / box[3]]
      const astern = point({ ...now, x: 0, z: 0 }, -now.speed * 1700, 0)
      expect(Math.max(...within(astern.x, astern.z))).toBeLessThan(1)
      expect(within(astern.x, astern.z)[1]).toBeLessThan(0.05) // along its middle
      expect(within(-astern.x, -astern.z)[0]).toBeGreaterThan(1) // nothing of hers lies as far ahead
      expect(span).toEqual(Array.from(shape.span, Math.fround))
      expect(screws).toEqual(shape.screws)
      expect(sizes.slice(0, 2)).toEqual([shape.beam, shape.screw].map(Math.fround))
      expect(last).toEqual([2, ...shape.bow.map(Math.fround), Math.fround(REACH * length)])
      for (let i = 0; i < 2 * waterline.sides.length; i++)
        expect(read(POINTS + GROUPS + (i >> 2))[i & 3]).toBe(Math.fround(shape.stations[i]))
      expect(read(0).slice(2)).toEqual([0, 0]) // her stern now, no way run
    }
    // one that draws no wake leaves no empty row, and past the shader's count none is laid
    expect(engine([null, shape])).toEqual([-1, 0])
    expect(u.u_wake_ships.value).toBe(1)
  })
  it('reads each number of a row from where it is laid', () => {
    const at = (name: string) => {
      const found = new RegExp(`${name}=wake_number\\((\\d+)\\)`).exec(WAKE)
      expect(found, name).toBeTruthy()
      return Number(found![1]) - (ROW - 7)
    }
    expect(['place', 'box', 'wake_ship', 'hull_span', 'wake_screws', 'numbers', 'last'].map(at)).toEqual([0, 1, 2, 3, 4, 5, 6])
    expect(WAKE).toContain('hull_beam=numbers.x; wake_screw=numbers.y; wake_travelled=numbers.z; wake_step=numbers.w; wake_count=last.x; wake_bow=last.yz; wake_reach=last.w;')
    expect(WAKE).toContain(`wake_number(${POINTS + GROUPS}+j/2)`)
    for (const reader of [WAKE, WAKE_RISE]) expect(reader).toContain(`for(int k=0;k<${SHIPS};k++){ if(k>=u_wake_ships) break; vec2 p; if(!wake_of(k,at,p)) continue;`)
  })
  it('lays the wake each frame once the camera is placed, and the sea draws it', () => {
    const frame = source.slice(
      source.indexOf('function frame(){'),
      source.indexOf('render_frame();', source.indexOf('function frame(){'))
    )
    expect(frame).toMatch(
      /if\(ocean\)\{ ocean\.position\.x=camera\.position\.x; ocean\.position\.z=camera\.position\.z; \}\n\twake_frame\(\);/
    )
    const sea = source.slice(
      source.indexOf('const ocean_mat'),
      source.indexOf("// The sea's waves (waves.ts):")
    )
    expect(sea).toContain('clock:SEA_CLOCK, wake:WAKE })')
    const shader = FRAGMENT({
      shadow: '',
      atmosphere: '',
      sky: '',
      clock: '[clock]',
      wake: '[wake]',
    })
    expect(shader.indexOf('[clock]')).toBeGreaterThan(0) // her wake reads the sea's clock and wind
    expect(shader.indexOf('[clock]')).toBeLessThan(shader.indexOf('[wake]'))
    expect(shader).toContain('wakes_at(v_world.xz,')
    // her slick smooths the waves a pixel shows and those it does not, her own lean over them; it carries no
    // whitecaps, her foam lies over the sea's, and the air beneath her pales the water
    expect(shader).toMatch(
      /calm=\(1\.0-0\.3\*v_calm\)\*\(1\.0-0\.8\*wake_slick\), swells=\(1\.0-0\.88\*v_calm\)\*\(1\.0-0\.8\*wake_slick\), glassy=\(1\.0-0\.3\*v_calm\)\*\(1\.0-0\.45\*wake_slick\);/
    )
    expect(shader).toMatch(/lean\+=wake_lean-v_sag;/)
    expect(shader).toMatch(
      /foamed=rolling<1\.0\?slopes\(u_breakers,[^;]*\*\(1\.0-wake_slick\)/
    )
    expect(shader).toMatch(
      /cover=clamp\(max\(max\(caps,surf\*1\.25\),wake_foam\),0\.0,1\.0\)/
    )
    expect(shader).toMatch(/reflectance\+=[^;]*\*wake_air\*0\.8;/)
  })
})
