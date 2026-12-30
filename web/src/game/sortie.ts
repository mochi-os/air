// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
//
// A helicopter's round among free flight's drones (drones.ts): it stands on the
// ground, lifts off, flies a route with stops to hover at, comes back and sets
// down. Like theirs it is a function of time and of nothing else, so it is laid
// out once: where it is, how high and which way its nose points, a few times a
// second, smoothed so that nothing starts or stops at once. How it leans follows
// from how it moves.

import type { Corner, Route } from './drones'

const GRAVITY = 9.80665 // m/s²
const KNOT = 1852 / 3600 // m/s
const EVERY = 0.25 // s between the places laid out
const SMOOTH = 1.25 // s either side each of two passes takes the mean of

// Step is a part of what it does at a stop: over so many seconds it comes to a
// height and brings its nose round to a compass heading, or to its way onward,
// each as it was where the step names none. It waits in the middle of one marked
// so while its landing place is not clear.
export interface Step {
  seconds: number
  height?: number // m above the chart's sea
  nose?: number | 'onward'
  waits?: boolean
}

// Waypoint is a corner of its route with the height there; at a stop its speed
// and its radius are 0, and steps are what it does.
export interface Waypoint extends Corner {
  height: number
  steps?: Step[]
}

// Trim is how it stands in steady flight at each speed, its nose up and its right
// side down, and the share of its torque that takes: the flight model's own at
// 1,844 kg (world aircraft/h125). CLIMB is the torque a climb adds, a share for
// each m/s, and a descent takes off.
const TRIM = [
  [0, 1.75, 3.31, 0.56], [10, 2.12, 2.71, 0.53], [20, 2.11, 2.02, 0.45], [30, 1.83, 1.55, 0.39], [40, 2.06, 1.3, 0.35], [50, 0.5, 1.25, 0.33],
  [60, -0.41, 1.27, 0.34], [70, -0.76, 1.33, 0.36], [80, -1.33, 1.47, 0.39], [90, -1.92, 1.67, 0.44], [100, -2.49, 1.93, 0.5],
] // knots, degrees, degrees, share
const CLIMB = 0.025
const FLAT = 0.193 // the torque that turns its rotors with no lift asked of them, standing

function trim(speed: number): { nose: number; side: number; torque: number } {
  const at = Math.min(speed / KNOT / 10, TRIM.length - 1), i = Math.min(Math.floor(at), TRIM.length - 2), u = at - i
  const [nose, side, torque] = [1, 2, 3].map((k) => TRIM[i][k] + (TRIM[i + 1][k] - TRIM[i][k]) * u)
  return { nose: (nose * Math.PI) / 180, side: (side * Math.PI) / 180, torque }
}

// Flown is it at a time: its place on the chart, m, and its speeds over it; its
// heading, rad (0 east, positive to port), its bank (positive with the left side
// down) and its pitch; and its torque, a share of its most.
export interface Flown {
  x: number
  y: number
  z: number
  velocity: { x: number; y: number; z: number }
  speed: number // m/s over the ground
  heading: number
  bank: number
  pitch: number
  torque: number
  stands: boolean // on its skids
}

const modulo = (a: number, b: number) => a - Math.floor(a / b) * b
const wrapped = (angle: number) => modulo(angle + Math.PI, 2 * Math.PI) - Math.PI
const eased = (u: number) => u * u * (3 - 2 * u)
const share = (value: number) => Math.min(1, Math.max(0, value))

export class Sortie {
  readonly lap: number // s
  readonly holds: number[] = [] // s into the lap: the middles of the steps it waits in
  private readonly every: number
  private readonly turn: number // rad its nose comes round in a lap
  private readonly laid: { x: Float64Array; y: Float64Array; z: Float64Array; nose: Float64Array }

  // The route is the waypoints' own. standing is the height it stands at, and
  // sits how its nose does then, rad.
  constructor(route: Route, waypoints: Waypoint[], private readonly standing: number, private readonly sits: number) {
    const n = waypoints.length
    // each waypoint's stop: when it arrives, and each step as it begins and ends
    const legs: { arrives: number; leaves: number; steps: { from: number; until: number; height: [number, number]; nose: [number, number] }[]; height: number; swung: number }[] = []
    let time = 0, swung = 0 // swung: how much further round its nose has come than the route has
    waypoints.forEach((w, i) => {
      const next = waypoints[(i + 1) % n], onward = route.track(route.marks[i].along).heading
      const arrives = time, steps: (typeof legs)[number]['steps'] = []
      let height = w.height, nose = onward + swung
      if (w.steps) {
        nose = route.track(route.marks[i].along - 1e-6).heading + swung // as it came
        for (const step of w.steps) {
          const compass = step.nose === undefined ? nose : step.nose === 'onward' ? onward : Math.PI / 2 - (step.nose * Math.PI) / 180
          const to: [number, number] = [step.height ?? height, nose + wrapped(compass - nose)]
          if (step.waits) this.holds.push(time + step.seconds / 2)
          steps.push({ from: time, until: time + step.seconds, height: [height, to[0]], nose: [nose, to[1]] })
          time += step.seconds
          ;[height, nose] = to
        }
        swung = nose - onward
      }
      legs.push({ arrives, leaves: time, steps, height, swung })
      const along = route.marks[i].along, span = i + 1 < n ? route.marks[i + 1].along - along : route.marks[0].along + route.length - along
      time += (2 * span) / (w.speed + next.speed)
    })
    this.lap = time
    this.turn = route.turn + swung
    const count = Math.round(time / EVERY)
    this.every = time / count
    const laid = { x: new Float64Array(count), y: new Float64Array(count), z: new Float64Array(count), nose: new Float64Array(count) }
    let i = 0
    for (let k = 0; k < count; k++) {
      const t = k * this.every
      while (i + 1 < n && legs[i + 1].arrives <= t) i++
      const w = waypoints[i], next = waypoints[(i + 1) % n], leg = legs[i], from = route.marks[i].along
      const step = leg.steps.find((s) => t < s.until)
      if (step) {
        const u = eased((t - step.from) / (step.until - step.from)), blend = ([a, b]: [number, number]) => a + (b - a) * u
        ;[laid.x[k], laid.y[k], laid.z[k], laid.nose[k]] = [w.x, blend(step.height), w.z, blend(step.nose)]
      } else {
        const until = i + 1 < n ? legs[i + 1].arrives : time, span = (until - leg.leaves) * (w.speed + next.speed) / 2
        const since = t - leg.leaves, gone = w.speed * since + ((next.speed - w.speed) / (until - leg.leaves)) * since ** 2 / 2
        const at = route.track(from + gone)
        ;[laid.x[k], laid.y[k], laid.z[k], laid.nose[k]] = [at.x, leg.height + (next.height - leg.height) * (gone / span), at.z, at.heading + leg.swung]
      }
      laid.nose[k] -= (this.turn * k) / count // as if it came round to where it began
    }
    const wide = Math.round(SMOOTH / this.every)
    for (const list of Object.values(laid)) for (const _ of [1, 2]) smooth(list, wide)
    this.laid = laid
  }

  // at is it a time after it first arrived over its landing place.
  at(time: number): Flown {
    const { x, y, z, nose } = this.laid, count = x.length, place = modulo(time, this.lap) / this.every, i = Math.floor(place), u = place - i
    const near = (list: Float64Array) => [-1, 0, 1, 2].map((k) => list[(i + k + count) % count])
    const [px, py, pz, pn] = [x, y, z, nose].map(near)
    const velocity = { x: rate(px, u) / this.every, y: rate(py, u) / this.every, z: rate(pz, u) / this.every }
    const gain = (p: number[]) => (bent(p, 0) * (1 - u) + bent(p, 1) * u) / this.every ** 2
    const heading = between(pn, u) + (this.turn * place) / count, height = between(py, u), speed = Math.hypot(velocity.x, velocity.z)
    const [cos, sin] = [Math.cos(heading), Math.sin(heading)], [gx, gz] = [gain(px), gain(pz)]
    const ahead = (velocity.x * cos - velocity.z * sin), even = trim(Math.max(0, ahead))
    const carried = eased(share((height - this.standing) / 0.4)) // how much of its weight its rotor has, as it leaves its skids
    return {
      x: between(px, u), y: height, z: between(pz, u), velocity, speed, heading,
      pitch: this.sits + (even.nose - Math.atan((gx * cos - gz * sin) / GRAVITY) - this.sits) * carried,
      bank: -(even.side + Math.atan((gx * sin + gz * cos) / GRAVITY)) * carried,
      torque: FLAT + (Math.max(FLAT, even.torque + CLIMB * velocity.y) - FLAT) * carried,
      stands: height - this.standing < 0.01,
    }
  }

  // waits says whether a time is one it can stand still at until its landing
  // place is clear.
  waits(time: number): boolean {
    const t = modulo(time, this.lap)
    return this.holds.some((hold) => Math.abs(t - hold) < 0.5)
  }
}

// smooth takes each of a round of numbers to the mean of those so many either side.
function smooth(list: Float64Array, wide: number): void {
  const n = list.length, was = list.slice()
  let sum = 0
  for (let k = -wide; k <= wide; k++) sum += was[(k + n) % n]
  for (let k = 0; k < n; k++) {
    list[k] = sum / (2 * wide + 1)
    sum += was[(k + wide + 1) % n] - was[(k - wide + n) % n]
  }
}

// between is the smooth curve through the middle two of four even places, rate
// how fast it goes, and bent how it bends at the first of the two or the second.
function between([a, b, c, d]: number[], u: number): number {
  return b + u * ((c - a) / 2 + u * (a - 2.5 * b + 2 * c - d / 2 + u * (1.5 * (b - c) + (d - a) / 2)))
}
function rate([a, b, c, d]: number[], u: number): number {
  return (c - a) / 2 + u * (2 * a - 5 * b + 4 * c - d + u * (4.5 * (b - c) + 1.5 * (d - a)))
}
const bent = (p: number[], k: number) => p[k] - 2 * p[k + 1] + p[k + 2]
