// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))

import { CATALOGUE, planned } from './aircraft'
import { AHEAD, blended, BREAK, dropping, drones, falling, FUJIAN, lamps, MIDWAY, need, PAD, parted, posed, routed, shows, SITS, standing, waiting, WALES, type Drone, type Fall, type Pose, type Route } from './drones'
import { HOME, rotate } from './earth'
import { place } from './fleet'
import { FEET } from './h125-rotors'
import { light as sky_light } from './sky'
import { Sortie } from './sortie'

const FOOT = 0.3048, KNOT = 1852 / 3600
const ford = place('free', 'ford') // where she sails as the flight begins
const all = drones(ford)
const routes = new Map(all.map((d) => [d.kind, routed(d)]))
const level = all.filter((d) => !d.round) // those that hold a height
const find = (kind: string): Drone => all.find((d) => d.kind === kind)!
const flown = (kind: string, time: number): Pose => posed(find(kind), routes.get(kind)!, time)
const apart = (a: Pose, b: Pose) => Math.hypot(a.position.x - b.position.x, a.position.y - b.position.y, a.position.z - b.position.z)

// middle is the centre of the ground a drone's round covers, on the chart.
function middle(kind: string): { x: number; z: number } {
  const xs: number[] = [], zs: number[] = [], route = routes.get(kind)!
  for (let t = 0; t < route.lap; t += 1) {
    const { x, z } = route.at(t)
    xs.push(x)
    zs.push(z)
  }
  return { x: (Math.min(...xs) + Math.max(...xs)) / 2, z: (Math.min(...zs) + Math.max(...zs)) / 2 }
}
const within = (kind: string, place: { x: number; z: number }) => {
  const at = middle(kind)
  return Math.hypot(at.x - place.x, at.z - place.z)
}

// Midway's runway 06/24 on the chart: its middle, the way 06 lands, and the
// way north of it. Both ends are flown left-handed, so 06's circuit lies to
// the north over the lagoon and 24's to the south over the sea.
const field = { x: -1429, z: 3537 }, down = { x: 0.931, z: -0.365 }, half = 1184
const beside = (at: { x: number; z: number }) => {
  const x = at.x - field.x, z = at.z - field.z
  return { along: x * down.x + z * down.z, north: x * down.z - z * down.x }
}

describe("free flight's drones", () => {
  it('are one of each aircraft, the F/A-18C and the tanker aside, each named by the catalogue', () => {
    const kinds = all.map((d) => d.kind)
    expect(new Set(kinds).size).toBe(16)
    expect(kinds).not.toContain('fa18c')
    expect(kinds).not.toContain('kc30a')
    const named = new Set([...CATALOGUE, ...planned(true)].map((a) => a.kind))
    expect(kinds.filter((kind) => !named.has(kind))).toEqual([])
    expect([...named].filter((kind) => kind !== 'fa18c' && !kinds.includes(kind))).toEqual([]) // and none of the catalogue's left out
  })

  it('fly where they belong', () => {
    for (const [ship, at] of [['wales', WALES], ['fujian', FUJIAN]] as const) expect(Math.hypot(place('free', ship).x - at.x, place('free', ship).z - at.z), ship).toBeLessThan(10)
    for (const kind of ['f22', 'f35a', 'typhoon', 'f16c52', 'a10c', 'h125', 'sr22', 'sr22t']) expect(within(kind, MIDWAY), kind).toBeLessThan(14000)
    const between = { x: (MIDWAY.x + ford.x) / 2, z: (MIDWAY.z + ford.z) / 2 }
    for (const kind of ['rafale', 'f16c52plus']) expect(within(kind, between), kind).toBeLessThan(100)
    expect(within('f35c', ford)).toBeLessThan(100)
    expect(within('f35b', WALES)).toBeLessThan(100)
    for (const kind of ['j15t', 'j35', 'j20']) expect(within(kind, FUJIAN), kind).toBeLessThan(100)
    const beyond = middle('su57')
    expect(Math.hypot(beyond.x, beyond.z)).toBeGreaterThan(Math.hypot(FUJIAN.x, FUJIAN.z) + 25000)
  })

  it('fly at the heights and speeds settled on', () => {
    for (const kind of ['f22', 'f35a', 'typhoon', 'f16c52']) {
      expect(find(kind).height / FOOT, kind).toBeGreaterThanOrEqual(15000)
      expect(find(kind).height / FOOT, kind).toBeLessThan(20000) // under the tanker's track
    }
    for (const kind of ['f35c', 'f35b', 'j15t', 'j35']) expect(find(kind).height / FOOT, kind).toBeLessThanOrEqual(6000) // low over their ships
    expect(routes.get('f22')!.at(0).speed / KNOT).toBeCloseTo(377, 0) // 280 kt on its dial at 19,000 ft
    const tour = (kind: string) => {
      const route = routes.get(kind)!, speeds: number[] = []
      for (let t = 0; t < route.lap; t += 0.5) speeds.push(route.at(t).speed / KNOT)
      return { feet: find(kind).height / FOOT, slowest: Math.min(...speeds), fastest: Math.max(...speeds) }
    }
    const h125 = tour('h125'), sr22 = tour('sr22'), sr22t = tour('sr22t')
    expect(h125.fastest).toBeCloseTo(90, 0)
    expect(h125.slowest).toBeCloseTo(0, 6)
    expect(sr22.feet).toBeCloseTo(1500, 6)
    expect(sr22.slowest).toBeCloseTo(120, 6)
    expect(sr22.fastest).toBeCloseTo(120, 6)
    expect(sr22t.feet).toBeCloseTo(2500, 6)
    expect(sr22t.slowest).toBeCloseTo(140, 6)
    expect(sr22t.fastest).toBeCloseTo(140, 6)
  })

  it('stand over the curved sea at their height, wherever they are', () => {
    for (const d of level)
      for (const time of [0, 100, 777]) {
        const { position, velocity } = flown(d.kind, time)
        expect(HOME.altitude(position), d.kind).toBeCloseTo(d.height, 0)
        const next = { x: position.x + velocity.x, y: position.y + velocity.y, z: position.z + velocity.z }
        expect(Math.abs(HOME.altitude(next) - HOME.altitude(position)), d.kind).toBeLessThan(0.05) // m: level with the sea under it
      }
  })

  // The bound on place holds the two things a quarter of a second's step leaves:
  // the turn begun part way through it, and the velocity over the ground being
  // the sea's under the jet, under a thousandth short of its own up there.
  it('go round without a step in place, speed or attitude, from one lap to the next', () => {
    for (const d of all) {
      const route = routes.get(d.kind)!, axes = d.round ? (['x', 'y', 'z'] as const) : (['x', 'z'] as const)
      let was = flown(d.kind, 0)
      for (let t = 0.25; t < route.lap * 1.2; t += 0.25) {
        const now = flown(d.kind, t)
        for (const axis of axes) {
          const mean = (now.velocity[axis] + was.velocity[axis]) / 2
          expect(Math.abs((now.position[axis] - was.position[axis]) / 0.25 - mean), `${d.kind} at ${t}`).toBeLessThan(0.5) // m/s
        }
        const steady = Math.abs(now.attitude.x * was.attitude.x + now.attitude.y * was.attitude.y + now.attitude.z * was.attitude.z + now.attitude.w * was.attitude.w)
        expect(2 * Math.acos(Math.min(1, steady)), `${d.kind} at ${t}`).toBeLessThan((6 * Math.PI) / 180) // rad in a quarter of a second
        was = now
      }
      const lap = flown(d.kind, route.lap + 5)
      expect(apart(flown(d.kind, 5), lap), d.kind).toBeLessThan(0.01)
    }
  })

  it('bank into their turns, gently for the sightseers, with the nose along the path', () => {
    const steepest = (d: Drone) => {
      const route = routes.get(d.kind)!
      let most = 0
      for (let t = 0; t < route.lap; t += 1) most = Math.max(most, Math.abs((route instanceof Sortie ? route.at(t) : route.at(t, d.aside)).bank))
      return (most * 180) / Math.PI
    }
    for (const d of all) expect(steepest(d), d.kind).toBeLessThan(['h125', 'sr22', 'sr22t'].includes(d.kind) ? 15 : 30)
    for (const d of level) {
      const route = routes.get(d.kind)! as Route
      for (let t = 0; t < route.lap; t += 7) {
        const pose = flown(d.kind, t), later = flown(d.kind, t + 0.5)
        const nose = rotate(pose.attitude, { x: 1, y: 0, z: 0 }), right = rotate(pose.attitude, { x: 0, y: 0, z: 1 })
        const speed = Math.hypot(pose.velocity.x, pose.velocity.y, pose.velocity.z)
        const along = (nose.x * pose.velocity.x + nose.y * pose.velocity.y + nose.z * pose.velocity.z) / speed
        expect(along, d.kind).toBeGreaterThan(Math.cos((6 * Math.PI) / 180))
        if (Math.abs(route.at(t + d.start * route.lap, d.aside).bank) < 0.001) expect((Math.acos(Math.min(1, along)) * 180) / Math.PI, d.kind).toBeCloseTo(Math.abs(d.incidence), 1)
        const port = later.velocity.x * pose.velocity.z - later.velocity.z * pose.velocity.x // positive as the path swings to port
        if (Math.abs(port) / speed ** 2 > 0.01) expect(Math.sign(right.y), `${d.kind} at ${t}`).toBe(Math.sign(port)) // the right wing up in a turn to port
      }
    }
  })

  it('never come near one another, but for the two that fly together', () => {
    for (const at of [ford, { x: -18500, z: 7500 }]) { // and with her elsewhere
      const list = drones(at), ways = list.map(routed)
      const least = new Map<string, number>()
      for (let t = 0; t < 3600; t += 2) {
        const poses = list.map((d, i) => posed(d, ways[i], t))
        for (let i = 0; i < list.length; i++)
          for (let j = i + 1; j < list.length; j++) {
            const pair = `${list[i].kind} ${list[j].kind}`
            least.set(pair, Math.min(least.get(pair) ?? Infinity, apart(poses[i], poses[j])))
          }
      }
      const together = least.get('rafale f16c52plus')!
      expect(together).toBeGreaterThan(280)
      expect(together).toBeLessThan(360)
      least.delete('rafale f16c52plus')
      expect([...least].filter(([, range]) => range < 300)).toEqual([])
    }
  })

  it("leave the runway's approaches and its circuit to the pilot", () => {
    for (const kind of ['sr22', 'sr22t']) {
      const route = routes.get(kind)!, height = find(kind).height
      for (let t = 0; t < route.lap; t += 0.5) {
        const { along, north } = beside(route.at(t)), out = Math.abs(along) - half
        if (Math.abs(north) < 700 && out < 12000) expect(height - Math.max(0, out) * Math.tan((3 * Math.PI) / 180), `${kind} at ${t}`).toBeGreaterThan(140) // m over the 3° path, or over the runway
        const pattern = Math.abs(along) < 3500 && north > -2800 && north < 2800 // the two downwinds and all between them
        if (pattern) expect(height / FOOT, `${kind} at ${t}`).toBeGreaterThanOrEqual(1500) // over the circuit's 600 ft and the break's 800
      }
    }
  })
})

describe("the H125's round", () => {
  const drone = find('h125'), route = routes.get('h125') as Sortie, DEGREE = Math.PI / 180
  const legs = drone.round!.waypoints, every = (step: number) => Array.from({ length: Math.floor(route.lap / step) }, (_, k) => ({ time: k * step, ...route.at(k * step) }))
  const course = (at: { velocity: { x: number; z: number } }) => Math.atan2(-at.velocity.z, at.velocity.x)
  const apart = (a: number, b: number) => Math.abs(Math.atan2(Math.sin(a - b), Math.cos(a - b)))

  it('begins on its pad, level on its skids as the model stands, and has left it within two minutes', () => {
    const at = flown('h125', 0), up = rotate(at.attitude, { x: 0, y: 1, z: 0 })
    expect(SITS.height).toBe(-FEET[0][1])
    expect(at.position).toEqual({ x: expect.closeTo(PAD.x, 6), y: expect.closeTo(PAD.ground + SITS.height, 6), z: expect.closeTo(PAD.z, 6) })
    expect([at.stands, Math.hypot(at.velocity.x, at.velocity.y, at.velocity.z) < 1e-9]).toEqual([true, true])
    expect(up.y).toBeGreaterThan(Math.cos(0.5 * DEGREE))
    expect(flown('h125', 30).stands).toBe(true)
    expect(Math.hypot(flown('h125', 120).position.x - PAD.x, flown('h125', 120).position.z - PAD.z)).toBeGreaterThan(500)
  })
  it('lands on ground as high as the map has it, all but level under its skids', () => {
    const field = JSON.parse(readFileSync(fileURLToPath(new URL('../../../../../world/games/air/maps/midway.json', import.meta.url)), 'utf8')).fields[4].relief
    const packed = Buffer.from(field.heights, 'base64')
    let at = 0
    const next = () => { let value = 0; for (let shift = 0; ; shift += 7) { const b = packed[at++]; value |= (b & 127) << shift; if (b < 128) return value } }
    const columns = next(), list: number[] = []
    for (let height = 0; at < packed.length; ) {
      const value = next()
      for (let count = value ? 1 : 1 + next(); count > 0; count--) {
        if (list.length % columns === 0) height = 0
        list.push((height += value & 1 ? -(value >> 1) - 1 : value >> 1))
      }
    }
    const column = Math.floor((PAD.x - field.x) / field.step), row = Math.floor((PAD.z - field.z) / field.step)
    for (const k of [0, 1, columns, columns + 1]) expect(Math.abs(list[row * columns + column + k] / 100 - PAD.ground)).toBeLessThan(0.04) // m
  })
  it('hovers at 200 ft to look at each island, turning, then goes on', () => {
    const over = (x: number, z: number) => every(0.5).filter((p) => p.speed < 0.5 && Math.hypot(p.x - x, p.z - z) < 5)
    const stops = legs.filter((w) => w.speed === 0 && w.height > 50)
    expect(stops).toHaveLength(2)
    for (const { x, z } of stops) {
      const held = over(x, z), noses = held.map((p) => p.heading)
      expect(held.length / 2).toBeGreaterThan(30) // s
      for (const p of held) expect(p.y / FOOT).toBeCloseTo(200, -1)
      expect((Math.max(...noses) - Math.min(...noses)) / DEGREE).toBeGreaterThan(40)
    }
  })
  it('flies nose first, leans as it speeds up, slows and turns, and never far', () => {
    let forward = 0, back = 0
    for (const p of every(0.5)) {
      expect(Math.abs(p.pitch) / DEGREE, `${p.time}`).toBeLessThan(7)
      expect(Math.abs(p.velocity.y), `${p.time}`).toBeLessThan(5) // m/s, 1,000 ft a minute
      if (p.speed > 5) expect(apart(p.heading, course(p)) / DEGREE, `${p.time}`).toBeLessThan(1)
      const faster = route.at(p.time + 1).speed - p.speed
      if (p.speed > 5 && p.speed < 15 && faster > 0.7) forward = Math.min(forward, p.pitch / DEGREE)
      if (p.speed > 5 && p.speed < 15 && faster < -0.4) back = Math.max(back, p.pitch / DEGREE)
    }
    expect(forward).toBeLessThan(-2)
    expect(back).toBeGreaterThan(4)
    expect(route.at(20).bank).toBeCloseTo(0, 3) // on its skids, and at a hover its left skid high (its tail rotor pushes it to the left)
    expect(route.at(4).bank / DEGREE).toBeCloseTo(-3.31, 1)
  })
  it('keeps below the circuit by the runway, off its middle, and clear of its approaches', () => {
    for (const p of every(0.5)) {
      const { along, north } = beside(p)
      if (Math.abs(along) < 3500 && Math.abs(north) < 2800) expect(p.y / FOOT, `${p.time}`).toBeLessThanOrEqual(300)
      expect(Math.abs(north) > (Math.abs(along) < half ? 500 : 700) || Math.abs(along) > 14000, `${p.time}`).toBe(true)
    }
  })
  it('works its turbine hardest at a hover, and least on its skids', () => {
    const [stood, hovered] = [20, 4].map((t) => route.at(t).torque), cruised = every(1).find((p) => p.speed / KNOT > 85)!.torque
    expect(stood).toBeLessThan(cruised)
    expect(cruised).toBeLessThan(hovered)
    for (const p of every(1)) expect(p.torque).toBeLessThan(0.8)
  })
  it('waits, standing or hovering short, while the pilot is at its pad or in its way, and for nothing else', () => {
    const pad = { x: PAD.x, y: 7, z: PAD.z }, off = drone.start * route.lap, short = legs[legs.length - 2]
    expect(route.holds).toHaveLength(2)
    const [lift, land] = route.holds.map((t) => t - off)
    for (const time of [lift, land]) {
      const at = flown('h125', time)
      expect(Math.hypot(at.velocity.x, at.velocity.y, at.velocity.z)).toBeLessThan(1e-6)
      expect(waiting(drone, route, time, pad)).toBe(true)
      expect(waiting(drone, route, time, { ...pad, x: (PAD.x + short.x) / 2, z: (PAD.z + short.z) / 2 + 20 })).toBe(true)
      expect(waiting(drone, route, time, { ...pad, y: 60 })).toBe(false)
      expect(waiting(drone, route, time, { ...pad, z: pad.z - 188 })).toBe(false) // where the pilot's own flight begins
    }
    expect([flown('h125', lift).stands, flown('h125', land).stands]).toEqual([true, false])
    expect(waiting(drone, route, lift + 20, pad)).toBe(false)
    expect(waiting(find('sr22'), routes.get('sr22')!, 0, pad)).toBe(false)
  })
})

describe('a stricken helicopter', () => {
  const UP = { x: 0, y: 1, z: 0 }, still: Fall = { velocity: { x: 0, y: 0, z: 0 }, attitude: { x: 0, y: 0, z: 0, w: 1 } }
  const drop = (start: Fall, thrust: number, seconds: number, rate = 60) => {
    let now = start, height = 0
    for (let k = 0; k < seconds * rate; k++) {
      now = dropping(now, UP, thrust, 1 / rate)
      height += now.velocity.y / rate
    }
    return { ...now, height }
  }
  it('comes down from a hover, upright, no faster than its turning rotor lets it', () => {
    const early = drop(still, 1, 0.5), late = drop(still, 1, 8)
    expect(early.velocity.y).toBeLessThan(-3.5)
    expect(late.velocity.y).toBeGreaterThan(-18.01)
    expect(late.height).toBeLessThan(-80)
    expect(rotate(late.attitude, UP).y).toBeGreaterThan(0.8)
  })
  it('swings round only while its turbine turns, and loses its way', () => {
    const nose = (thrust: number) => rotate(drop(still, thrust, 1).attitude, { x: 1, y: 0, z: 0 })
    expect(nose(1).z).toBeLessThan(-0.5) // to port
    expect(Math.abs(nose(0).z)).toBeLessThan(1e-6)
    expect(drop({ ...still, velocity: { x: 40, y: 0, z: 0 } }, 0, 8).velocity.x).toBeCloseTo(40 / Math.E, 1)
  })
  it('falls the same whatever the frame rate', () => {
    expect(Math.abs(drop(still, 1, 6, 30).height - drop(still, 1, 6, 240).height)).toBeLessThan(2)
  })
})

describe('which drones fly', () => {
  const list = drones(ford)
  const whole = Object.fromEntries(list.map((d) => [d.kind, { exterior: {}, far: 'far.glb' }]))
  it('leaves the two SR22s without a jet\'s roar', () => {
    expect(list.filter((d) => d.quiet).map((d) => d.kind)).toEqual(['sr22', 'sr22t'])
  })
  it('takes those with both models in the build and an airframe the core knows', () => {
    expect(standing(list, whole, () => true)).toHaveLength(16)
    expect(standing(list, { ...whole, f22: { exterior: {} } }, () => true).map((d) => d.kind)).not.toContain('f22') // no distant model yet
    expect(standing(list, { ...whole, j20: { far: 'far.glb' } }, () => true).map((d) => d.kind)).not.toContain('j20')
    expect(standing(list, whole, (kind) => kind !== 'h125').map((d) => d.kind)).not.toContain('h125')
    expect(standing(list, {}, () => true)).toEqual([])
  })
})

describe('a stricken drone', () => {
  const UP = { x: 0, y: 1, z: 0 }, LEVEL = { x: 0, y: 0, z: 0, w: 1 }, SPEED = 180
  // fall steps one flying level along x for some seconds, at the frame rate given.
  const fall = (torn: number, thrust: number, seconds: number, rate = 60, start: Fall = { velocity: { x: SPEED, y: 0, z: 0 }, attitude: LEVEL }) => {
    let now = start, height = 0
    for (let k = 0; k < seconds * rate; k++) {
      now = falling(now, UP, torn, thrust, SPEED, 1 / rate)
      height += now.velocity.y / rate
    }
    const nose = rotate(now.attitude, { x: 1, y: 0, z: 0 }), wing = rotate(now.attitude, { x: 0, y: 0, z: 1 })
    return { ...now, height, nose, wing, pace: Math.hypot(now.velocity.x, now.velocity.y, now.velocity.z) }
  }

  it('keeps flying for a while with both wings, and winds down into the sea', () => {
    const early = fall(0, 1, 5), late = fall(0, 1, 90)
    expect(Math.abs(early.height)).toBeLessThan(60)
    expect(early.pace).toBeGreaterThan(0.95 * SPEED)
    expect(late.height).toBeLessThan(-3000)
    expect(late.velocity.y).toBeLessThan(-40)
    for (let seconds = 5; seconds < 90; seconds += 5) expect(rotate(fall(0, 1, seconds).attitude, { x: 0, y: 1, z: 0 }).y, `${seconds} s`).toBeGreaterThan(0) // never onto its back
  })
  it('turns the way it was banked', () => {
    const banked = (lean: number) => fall(0, 1, 10, 60, { velocity: { x: SPEED, y: 0, z: 0 }, attitude: { x: Math.sin(lean / 2), y: 0, z: 0, w: Math.cos(lean / 2) } })
    expect(banked(0.4).velocity.z).toBeGreaterThan(20) // its right wing is down, and right of x is z
    expect(banked(-0.4).velocity.z).toBeLessThan(-20)
  })
  it('sinks sooner without its engines', () => {
    expect(fall(0, 0, 15).height).toBeLessThan(1.5 * fall(0, 1, 15).height) // the spiral takes both down in the end
  })
  it('drops short of a wing, rolling toward the one it lost', () => {
    const left = fall(-1, 1, 0.3), right = fall(1, 1, 0.3)
    expect(left.wing.y).toBeGreaterThan(0.5) // the left wing going down lifts the right
    expect(right.wing.y).toBeLessThan(-0.5)
    expect(fall(1, 1, 10).height).toBeLessThan(-300)
  })
  it('keeps its nose near its path and its attitude a rotation', () => {
    for (const torn of [-1, 0, 1]) {
      const { nose, velocity, pace, attitude } = fall(torn, 0.5, 40)
      expect((nose.x * velocity.x + nose.y * velocity.y + nose.z * velocity.z) / pace, `torn ${torn}`).toBeGreaterThan(0.9)
      expect(Math.hypot(attitude.x, attitude.y, attitude.z, attitude.w)).toBeCloseTo(1, 6)
      expect(pace).toBeLessThan(400)
    }
  })
  it('falls the same whatever the frame rate', () => {
    for (const torn of [0, 1]) {
      const slow = fall(torn, 1, 20, 30), fast = fall(torn, 1, 20, 240)
      expect(Math.abs(slow.height - fast.height), `torn ${torn}`).toBeLessThan(0.1 * Math.abs(fast.height) + 20)
    }
  })
})

describe("a distant model's wing", () => {
  // Two triangles a side, one inboard of the break and one outside it, and one across the break.
  const span = 10, edge = (span / 2) * BREAK
  const across = [0, 1, 2, edge + 0.1, edge + 1, 5, edge - 1, edge + 1, 5, 0, -1, -2, -edge - 0.1, -edge - 1, -5]
  const index = across.map((_, k) => k)
  it('parts outboard of the break on the side torn off', () => {
    expect(parted(across, index, 1, span)).toEqual({ kept: [0, 1, 2, 6, 7, 8, 9, 10, 11, 12, 13, 14], lost: [3, 4, 5] })
    expect(parted([2.4, 2.4, 2.4], [0, 1, 2], 1, span).lost).toEqual([]) // the inner half always stays
    expect(parted(across, index, -1, span)).toEqual({ kept: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], lost: [12, 13, 14] })
  })
})

describe("an aircraft's lights at night", () => {
  // each drone's own, from its points file
  const sheet = (kind: string) => [kind, `${kind}-new`].map((name) => fileURLToPath(new URL(`../assets/${name}.json`, import.meta.url))).find((path) => existsSync(path))!
  const own = new Map(all.map(({ kind }) => [kind, lamps(JSON.parse(readFileSync(sheet(kind), 'utf8')).points.lights)]))
  const lights = (kind: string) => own.get(kind)!
  const eye = (bearing: number) => ({ x: Math.cos((bearing * Math.PI) / 180), y: 0, z: Math.sin((bearing * Math.PI) / 180) })

  it('are red on the left, green on the right and white, and a strobe on all but the Rafale', () => {
    for (const { kind } of all) {
      const list = lights(kind), steady = list.filter((l) => !l.flash)
      expect([...new Set(steady.map((l) => l.colour))].sort(), kind).toEqual(['green', 'red', 'white'])
      for (const l of steady) if (l.colour !== 'white') expect(Math.sign(l.place.z), `${kind} ${l.colour}`).toBe(l.colour === 'red' ? -1 : 1)
      expect(list.some((l) => l.flash), kind).toBe(kind !== 'rafale')
      for (const l of list) expect(['red', 'green', 'white'], kind).toContain(l.colour)
    }
  })
  it('show one colour from any side but dead ahead, and white from astern', () => {
    for (const { kind } of all) {
      const seen = (bearing: number) => [...new Set(lights(kind).filter((l) => !l.flash && shows(l, eye(bearing), 100).share > 0).map((l) => l.colour))].sort()
      expect([seen(-90), seen(-20), seen(0), seen(20), seen(90), seen(180), seen(-130)], kind).toEqual([['red'], ['red'], ['green', 'red'], ['green'], ['green'], ['white'], ['white']])
    }
  })
  it('leave no bearing from which none is seen', () => {
    for (const { kind } of all) {
      const dark = Array.from({ length: 360 }, (_, k) => k - 180).filter((bearing) => !lights(kind).some((l) => !l.flash && shows(l, eye(bearing), 100).share === 1))
      expect(dark, kind).toEqual([])
    }
  })
  it('are as bright as a star giving as much light, and are lost where the faintest stars are', () => {
    const [red] = lights('f22').filter((l) => l.colour === 'red' && !l.flash), [strobe] = lights('f22').filter((l) => l.flash)
    const at = (lamp: typeof red, miles: number) => shows(lamp, eye(-60), miles * 1852)
    // 400 candela 3 nm off gives 9.4 millionths of a lux, near Sirius's; 40 candela a tenth of that
    expect(at(strobe, 3).magnitude).toBeCloseTo(-1.4, 1)
    expect(at(red, 3).magnitude).toBeCloseTo(1.1, 1)
    expect(at(red, 1).magnitude - at(red, 0.1).magnitude).toBeCloseTo(5 + 0.9 * 0.114, 2)
    expect([at(red, 0.1), at(red, 10), at(red, 20), at(strobe, 20), at(strobe, 40)].map((s) => s.share)).toEqual([1, 1, 0, 1, 0])
  })
  it('look as one star giving all their light where they run into one, and each as its own where the eye parts them', () => {
    const lamp = (x: number, y: number) => ({ ...lamps({ strobe: { position: [x, y, 0], colour: 'red' } })[0] })
    const share = (x: number, y: number, width = 10, level = 0.4) => {
      const one = { lamp: lamp(0, 0), toward: { x: 500, y: 0, z: 0 }, level: 0.4, width }
      return blended(one, [one, { ...one, lamp: lamp(x, y), level }])
    }
    const twice = sky_light(3 - 2.5 * Math.log10(2)).brightness / (2 * sky_light(3).brightness)
    expect(share(0, 0)).toBeCloseTo(twice, 6)
    expect(share(30, 0), 'one behind the other, however far').toBeCloseTo(twice, 6)
    expect(share(0, 10)).toBe(1)
    expect(share(0, 5)).toBeGreaterThan(twice)
    expect(share(0, 5)).toBeLessThan(1)
    expect(share(0, 0, 10, 0), 'one gone out').toBeCloseTo(1, 9)
  })
})

describe('how much a drone calls for its full model', () => {
  it('is by its size without zoom, from a share of the size the model is drawn from', () => {
    expect(need(AHEAD * 0.99, 0)).toBe(0)
    expect([need(AHEAD, 0), need(3, 0)]).toEqual([AHEAD, 3])
  })
  it('is by its size as zoomed only once the model would be drawn, and only in view', () => {
    expect(need(0.1, 0.99)).toBe(0)
    expect(need(0.3, 1.2)).toBe(1.2)
    expect(need(0.3, 0)).toBe(0) // zoomed as far, and out of view
  })
})
