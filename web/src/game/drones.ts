// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
//
// Free flight's drones (#371): one of each aircraft Air has a model of, flying
// a pattern of its own where it belongs, for the pilot to look at and to shoot
// down. They never react. Each flies a closed route laid on the chart, straight
// legs joined by arcs, so where it is, how it stands and how fast it goes are a
// function of the time since the flight began and of nothing else. The H125's has
// stops in it, on the ground and at a hover (sortie.ts).

import { attitude, HOME, rotate, type Quat, type Vec } from './earth'
import { Sortie, type Step, type Waypoint } from './sortie'

const GRAVITY = 9.80665 // m/s²
const FOOT = 0.3048 // m
const KNOT = 1852 / 3600 // m/s
const ROLL = 3 // s: a turn's bank is taken up from this long before it to this long into it

// Corner is a corner of a route: its place on the chart (x east, z south, m),
// the radius of the arc that rounds it, and the speed over the ground at the
// middle of that arc, m/s. Between corners the speed changes evenly.
export interface Corner {
  x: number
  z: number
  radius: number
  speed: number
}

// Drone is one of them. kind is its aircraft's name in the catalogue
// (aircraft.ts).
export interface Drone {
  kind: string
  height: number // m above the sea
  incidence: number // degrees its nose stands above its path in level flight
  start: number // the fraction of a lap it begins at
  corners: Corner[]
  aside?: number // m to the right of the route: a wingman's place beside the jet that flies it
  quiet?: boolean // it has no jet's roar
  round?: { waypoints: Waypoint[]; stands: number } // a helicopter's in place of a height held: the same corners, and how high it stands
}

// Pose is where a drone is and how it moves, in the chart's frame (HOME): x to
// the nose, y up and z to the right wing before attitude turns it.
export interface Pose {
  position: Vec
  velocity: Vec
  attitude: Quat
  torque?: number // a helicopter's, a share of its most
  stands?: boolean // on its skids
}

// through is the speed through the air, m/s, of an indicated speed in knots at
// a height, in the standard atmosphere.
function through(indicated: number, height: number): number {
  return (indicated * KNOT) / Math.sqrt((1 - 2.25577e-5 * height) ** 4.2559)
}

// radius is the turn's, m, at a speed and a bank in degrees.
function radius(speed: number, bank: number): number {
  return speed ** 2 / (GRAVITY * Math.tan((bank * Math.PI) / 180))
}

// racetrack is a left-hand holding pattern about a place: two legs of a length
// on a course (compass degrees) and its opposite, joined by half circles.
function racetrack(x: number, z: number, course: number, length: number, turn: number, speed: number): Corner[] {
  const angle = (course * Math.PI) / 180
  const [ax, az] = [Math.sin(angle), -Math.cos(angle)], [lx, lz] = [az, -ax] // along the first leg, and to its left
  const half = length / 2 + turn
  return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([along, left]) => ({
    x: x + ax * half * along + lx * turn * left,
    z: z + az * half * along + lz * turn * left,
    radius: turn,
    speed,
  }))
}

// hold is a jet's holding pattern at a height, flown at an indicated speed.
function hold(kind: string, x: number, z: number, feet: number, knots: number, course: number, length: number, start: number, more: Partial<Drone> = {}): Drone {
  const height = feet * FOOT, speed = through(knots, height)
  return { kind, height, incidence: 4, start, corners: racetrack(x, z, course, length, radius(speed, 28), speed), ...more }
}

// tour is a sightseer's round: its corners as [x, z, radius, knots].
function tour(kind: string, feet: number, incidence: number, start: number, corners: [number, number, number, number][]): Drone {
  return { kind, height: feet * FOOT, incidence, start, quiet: true, corners: corners.map(([x, z, turn, knots]) => ({ x, z, radius: turn, speed: knots * KNOT })) }
}

// PAD is where the H125 lands at Midway: open grass south of the main apron, clear
// of the trees, the parked aircraft and the taxiways, and how high its ground is, m.
export const PAD = { x: -1276, z: 2908, ground: 4.81 }
// SITS is how the H125 stands on level ground: how high its own middle is, m
// (h125-rotors.ts FEET), and how its nose does, rad (world parked/stances.json).
export const SITS = { height: 1.465, nose: 0.00778 }

// round is the H125's: it stands on its pad, its rotors turning, lifts off and goes
// west and north over the beach, hovers off each island to look at it, tours the
// lagoon and the reef at 500 ft, and comes back in from the west to set down. By
// the runway it keeps under 300 ft, below the circuit.
function round(): Drone {
  const stands = PAD.ground + SITS.height, low = stands + 85, sight = 61, high = 500 * FOOT
  const west = { x: -2800, z: 3195 }, line = Math.hypot(west.x - PAD.x, west.z - PAD.z)
  const at = (x: number, z: number, turn: number, knots: number, height: number, steps?: Step[]): Waypoint => ({ x, z, radius: turn, speed: knots * KNOT, height, ...(steps && { steps }) })
  const out = (metres: number, turn: number, knots: number, above: number, steps?: Step[]) =>
    at(PAD.x + ((west.x - PAD.x) * metres) / line, PAD.z + ((west.z - PAD.z) * metres) / line, turn, knots, stands + above, steps)
  const look = (from: number, to: number): Step[] => [{ seconds: 5 }, { seconds: 10, nose: from }, { seconds: 14, nose: to }, { seconds: 10, nose: 'onward' }, { seconds: 3 }]
  const waypoints = [
    out(0, 0, 0, 3, [
      { seconds: 5 },
      { seconds: 9, height: stands },
      { seconds: 70 },
      { seconds: 8, waits: true },
      { seconds: 6, height: stands + 3 },
      { seconds: 4 },
      { seconds: 15, nose: 'onward' },
      { seconds: 3 },
    ]),
    out(60, 0, 18, 5),
    out(250, 0, 45, 24),
    out(600, 0, 60, 78),
    out(1180, 450, 60, 85),
    at(-2430, 1380, 500, 60, low),
    at(-1420, 1230, 500, 45, 75),
    at(-900, 1150, 0, 0, sight, look(200, 150)),
    at(-580, 919, 500, 45, 75),
    at(960, -193, 1000, 75, low),
    at(1854, -839, 1500, 75, high),
    at(3200, 0, 500, 50, 90),
    at(3700, 200, 0, 0, sight, look(190, 230)),
    at(3790, -250, 500, 45, 85),
    at(4100, -1800, 900, 80, high),
    at(2100, -2700, 1000, 90, high),
    at(-2000, -2700, 1200, 90, high),
    at(-3400, -900, 1200, 85, high),
    at(-3100, 900, 1500, 75, low),
    at(west.x, west.z, 450, 60, low),
    out(900, 0, 60, 80),
    out(450, 0, 40, 74),
    out(45, 0, 0, 3, [{ seconds: 9, waits: true }]),
    out(22, 0, 8, 3),
  ]
  return { kind: 'h125', height: high, incidence: 0, start: 0.05, corners: waypoints, round: { waypoints, stands } }
}

// Where the free flight stations lie on the chart (claude/plans/air-defences.md,
// Where the carrier groups sail). The Ford's is where she sails when the flight
// begins.
export const MIDWAY = { x: 700, z: 2900 }
export const WALES = { x: -12020, z: -20830 }
export const FUJIAN = { x: -56750, z: -45310 }

// drones is all of them, with the Ford at a place. The land-based jets of
// NATO and its partners hold about Midway, one to each quarter of the sky and
// each at its own height, all of them under the tanker's track at 20,000 ft;
// two fly together between Midway and the Ford; the ships' own jets hold over
// their ships; and the Su-57 beyond the Fujian. Three sightseers tour Midway,
// low: the H125 from its pad there and round the lagoon, and the two SR22s round
// the reef and round the atoll.
export function drones(ford: { x: number; z: number }): Drone[] {
  const pair = { x: (MIDWAY.x + ford.x) / 2, z: (MIDWAY.z + ford.z) / 2 }
  return [
    hold('f22', MIDWAY.x + 9000, MIDWAY.z - 9000, 19000, 280, 310, 8000, 0.1),
    hold('f35a', MIDWAY.x - 9000, MIDWAY.z - 9000, 18000, 270, 40, 8000, 0.6),
    hold('typhoon', MIDWAY.x + 9000, MIDWAY.z + 9000, 17000, 270, 40, 8000, 0.35),
    hold('f16c52', MIDWAY.x - 9000, MIDWAY.z + 9000, 16000, 270, 310, 8000, 0.8),
    hold('a10c', MIDWAY.x - 4000, MIDWAY.z - 10000, 8000, 200, 270, 5000, 0.2),
    round(),
    tour('sr22', 1500, 2, 0.5, [
      [-3800, 5300, 2000, 120],
      [4700, 3900, 1800, 120],
      [4700, -600, 3000, 120],
      [1300, -5500, 2500, 120],
      [-2300, -5200, 2500, 120],
      [-6100, 800, 3000, 120],
      [-6000, 4000, 1800, 120],
    ]),
    tour('sr22t', 2500, 2, 0.25, circuit(-240, -240, 8000, 140)),
    hold('rafale', pair.x, pair.z, 14000, 280, 310, 9000, 0),
    hold('f16c52plus', pair.x, pair.z, 14200, 280, 310, 9000, 0, { aside: 300 }),
    hold('f35c', ford.x, ford.z, 6000, 250, 40, 2000, 0.5),
    hold('f35b', WALES.x, WALES.z, 5000, 250, 40, 2000, 0.5),
    hold('j15t', FUJIAN.x, FUJIAN.z, 4000, 250, 40, 2000, 0.5),
    hold('j35', FUJIAN.x, FUJIAN.z, 6000, 250, 130, 3000, 0),
    hold('j20', FUJIAN.x, FUJIAN.z, 20000, 280, 310, 9000, 0.3),
    hold('su57', FUJIAN.x - 23000, FUJIAN.z - 19300, 25000, 290, 310, 9000, 0),
  ]
}

// circuit is a left-hand round about a place: eight corners as near a circle as
// their arcs make one.
function circuit(x: number, z: number, away: number, knots: number): [number, number, number, number][] {
  const corner = away / Math.cos(Math.PI / 8)
  return Array.from({ length: 8 }, (_, n) => {
    const angle = ((n + 0.5) * Math.PI) / 4
    return [x + corner * Math.cos(angle), z - corner * Math.sin(angle), away * 0.98, knots]
  })
}

// Stretch is a leg or an arc of a route: from a place and heading (0 east,
// positive to port), turning at a rate for its length.
interface Stretch {
  start: number // m along the route
  length: number
  x: number
  z: number
  heading: number // rad, counted on from the route's first
  curvature: number // rad/m, positive to port
  area: number // rad m: the heading summed along the route to here
}

// Mark is a corner's middle: where along the route the speed is the corner's.
interface Mark {
  along: number
  speed: number
  time: number // s from the first mark
}

// Route is a drone's round, ready to be flown.
export class Route {
  readonly length: number // m
  readonly lap: number // s
  readonly turn: number // rad: what a lap turns through, one whole turn either way
  private readonly area: number // rad m: the heading summed along a lap
  private readonly stretches: Stretch[] = []
  readonly marks: Mark[] = []

  constructor(corners: Corner[]) {
    const n = corners.length
    const legs = corners.map((c, i) => {
      const next = corners[(i + 1) % n], dx = next.x - c.x, dz = next.z - c.z
      return { heading: Math.atan2(-dz, dx), span: Math.hypot(dx, dz) }
    })
    const turns = corners.map((_, i) => wrapped(legs[i].heading - legs[(i + n - 1) % n].heading))
    const cuts = corners.map((c, i) => c.radius * Math.tan(Math.abs(turns[i]) / 2)) // m of the legs either side an arc takes
    let along = 0, heading = legs[n - 1].heading, area = 0
    corners.forEach((c, i) => {
      const before = legs[(i + n - 1) % n].heading, arc = c.radius * Math.abs(turns[i])
      this.stretches.push({ start: along, length: arc, x: c.x - Math.cos(before) * cuts[i], z: c.z + Math.sin(before) * cuts[i], heading, curvature: Math.sign(turns[i]) / c.radius, area })
      this.marks.push({ along: along + arc / 2, speed: c.speed, time: 0 })
      along += arc
      area += (heading + turns[i] / 2) * arc
      heading += turns[i]
      const leg = legs[i], next = (i + 1) % n
      const span = Math.max(0, leg.span - cuts[i] - cuts[next])
      this.stretches.push({ start: along, length: span, x: c.x + Math.cos(leg.heading) * cuts[i], z: c.z - Math.sin(leg.heading) * cuts[i], heading, curvature: 0, area })
      along += span
      area += heading * span
    })
    this.length = along
    this.area = area
    this.turn = heading - legs[n - 1].heading
    let time = 0
    this.marks.forEach((m, i) => {
      m.time = time
      const next = this.marks[(i + 1) % n], span = i + 1 < n ? next.along - m.along : next.along + this.length - m.along
      time += (2 * span) / (m.speed + next.speed)
    })
    this.lap = time
  }

  // reach is how far along the route a drone is a time after its first corner,
  // and its speed there.
  private reach(time: number): { along: number; speed: number } {
    const t = modulo(time, this.lap)
    let i = this.marks.length - 1
    while (i > 0 && this.marks[i].time > t) i--
    const mark = this.marks[i], last = i + 1 === this.marks.length, next = this.marks[last ? 0 : i + 1]
    const span = (last ? next.along + this.length : next.along) - mark.along
    const rate = (next.speed ** 2 - mark.speed ** 2) / (2 * span), since = t - mark.time // m/s²
    return { along: mark.along + mark.speed * since + (rate * since ** 2) / 2, speed: mark.speed + rate * since }
  }

  private stretch(along: number): { on: Stretch; into: number; laps: number } {
    const laps = Math.floor(along / this.length), rest = along - laps * this.length
    let i = this.stretches.length - 1
    while (i > 0 && this.stretches[i].start > rest) i--
    return { on: this.stretches[i], into: rest - this.stretches[i].start, laps }
  }

  // heading is the route's a distance along it, counted on from lap to lap.
  private heading(along: number): number {
    const { on, into, laps } = this.stretch(along)
    return on.heading + on.curvature * into + laps * this.turn
  }

  // track is where the route is a distance along it, and its heading there.
  track(along: number): { x: number; z: number; heading: number } {
    const { on, into, laps } = this.stretch(along), heading = on.heading + on.curvature * into
    const [x, z] = on.curvature
      ? [on.x + (Math.sin(heading) - Math.sin(on.heading)) / on.curvature, on.z + (Math.cos(heading) - Math.cos(on.heading)) / on.curvature]
      : [on.x + Math.cos(heading) * into, on.z - Math.sin(heading) * into]
    return { x, z, heading: heading + laps * this.turn }
  }

  // summed is the heading summed along the route from its first corner, so that
  // its mean over any length of the route is one subtraction.
  private summed(along: number): number {
    const { on, into, laps } = this.stretch(along)
    return on.area + (on.heading + (on.curvature * into) / 2) * into + laps * (this.area + this.turn * (on.start + into + ((laps - 1) * this.length) / 2))
  }

  // at is where the route is a time after its first corner and how a jet flies
  // it: the speed there, its heading and its bank (rad, positive with the left
  // wing down). aside is a wingman's place to the right of the jet flying it,
  // square to that jet's heading as it takes up its bank, so that the wingman's
  // speed grows and falls with the turn and never steps.
  at(time: number, aside = 0): { x: number; z: number; heading: number; speed: number; bank: number } {
    const { along, speed } = this.reach(time), { x, z, heading } = this.track(along)
    const window = speed * ROLL, bend = (this.heading(along + window) - this.heading(along - window)) / (2 * window)
    const square = (this.summed(along + window) - this.summed(along - window)) / (2 * window), swing = aside * bend
    const ahead = Math.cos(heading) + swing * Math.cos(square), port = Math.sin(heading) + swing * Math.sin(square) // over the leader's speed
    const own = speed * Math.hypot(ahead, port)
    return {
      x: x + Math.sin(square) * aside,
      z: z + Math.cos(square) * aside,
      heading: Math.atan2(port, ahead),
      speed: own,
      bank: Math.atan((own * speed * bend) / GRAVITY),
    }
  }
}

const modulo = (a: number, b: number) => a - Math.floor(a / b) * b
const wrapped = (angle: number) => modulo(angle + Math.PI, 2 * Math.PI) - Math.PI

// spin is a turn about one of the body's axes.
function spin(axis: 'x' | 'y' | 'z', angle: number): Quat {
  return { x: 0, y: 0, z: 0, w: Math.cos(angle / 2), [axis]: Math.sin(angle / 2) }
}
const turned = (a: Quat, b: Quat): Quat => attitude({ turn: a, move: { x: 0, y: 0, z: 0 }, plain: false }, b)

// upright is the turn that stands the chart's own axes on the sea at a place,
// by its up there. Its sea level frame would not do: that is laid to true
// north, which swings from the chart's as the place goes east or west, and a
// drone's heading is the chart's.
function upright(up: Vec): Quat {
  const whole = Math.sqrt(2 * (1 + up.y))
  return { x: up.z / whole, y: 0, z: -up.x / whole, w: whole / 2 }
}

// routed is a drone's way round, ready to be flown.
export function routed(drone: Drone): Route | Sortie {
  const route = new Route(drone.corners)
  return drone.round ? new Sortie(route, drone.round.waypoints, drone.round.stands, SITS.nose) : route
}

// posed is a drone's pose a time after the flight began: its place over the
// curved sea, level with the sea under it, or for one that lands, over the chart
// as the ground is laid.
export function posed(drone: Drone, route: Route | Sortie, time: number): Pose {
  if (route instanceof Sortie) {
    const at = route.at(time + drone.start * route.lap)
    return {
      position: { x: at.x, y: at.y, z: at.z },
      velocity: at.velocity,
      attitude: turned(spin('y', at.heading), turned(spin('z', at.pitch), spin('x', -at.bank))),
      torque: at.torque,
      stands: at.stands,
    }
  }
  const at = route.at(time + drone.start * route.lap, drone.aside)
  const { point, level: sea } = HOME.sea(at.x, at.z)
  const up = rotate(sea, { x: 0, y: 1, z: 0 }), level = upright(up), h = drone.height
  const lift = (drone.incidence * Math.PI) / 180 / Math.cos(at.bank)
  return {
    position: { x: point.x + up.x * h, y: point.y + up.y * h, z: point.z + up.z * h },
    velocity: rotate(level, { x: Math.cos(at.heading) * at.speed, y: 0, z: -Math.sin(at.heading) * at.speed }),
    attitude: turned(level, turned(spin('y', at.heading), turned(spin('x', -at.bank), spin('z', lift)))),
  }
}

// waiting is whether a helicopter stays as it is a time after the flight began,
// hovering short of its pad or standing on it, because the pilot is in the way: near
// its pad or the line it comes and goes by, and low. pilot is where, on the chart.
export function waiting(drone: Drone, route: Route | Sortie, time: number, pilot: Vec): boolean {
  if (!drone.round || !(route instanceof Sortie) || !route.waits(time + drone.start * route.lap)) return false
  const legs = drone.round.waypoints, short = legs[legs.length - 2], x = short.x - PAD.x, z = short.z - PAD.z
  const along = Math.min(1, Math.max(0, ((pilot.x - PAD.x) * x + (pilot.z - PAD.z) * z) / (x * x + z * z)))
  return Math.hypot(pilot.x - PAD.x - x * along, pilot.z - PAD.z - z * along) < 30 && pilot.y - PAD.ground < 40
}

// Fall is how a stricken drone moves: its velocity, m/s, and its attitude, in
// whichever frame it is drawn in.
export interface Fall {
  velocity: Vec
  attitude: Quat
}

const GLIDE = 10 // a whole airframe's lift over its drag
const SPIRAL = 0.05 // rad/s: how fast one with nobody at the stick rolls into its turn
const TUMBLE = 3 // rad/s: how fast one short of a wing rolls toward it
const DIVE = 230 // m/s: the most one short of a wing falls at
const WEATHERCOCK = 1.5 // /s: how fast the nose comes round to the path

// falling is a stricken drone's motion some seconds on, with up away from the
// sea and speed what it flew at whole. With both wings (torn 0) it flies on,
// nobody at the stick, at the lift it was trimmed for: its turn winds up into
// a spiral, on what thrust it has left (0 to 1). One without its left wing
// (torn -1) or its right (1) drops, rolling toward it.
export function falling(now: Fall, up: Vec, torn: number, thrust: number, speed: number, seconds: number): Fall {
  const v = now.velocity, rate = Math.hypot(v.x, v.y, v.z) || 1, path = { x: v.x / rate, y: v.y / rate, z: v.z / rate }
  const top = rotate(now.attitude, { x: 0, y: 1, z: 0 }), wing = rotate(now.attitude, { x: 0, y: 0, z: 1 })
  const share = (rate / speed) ** 2
  const lift = GRAVITY * (torn ? 0.2 : Math.min(3, share))
  const drag = GRAVITY * (torn ? (rate / DIVE) ** 2 : (share - thrust) / GLIDE)
  const lean = dot(top, path) // the lift stands square to the path
  const push = (k: 'x' | 'y' | 'z') => (top[k] - path[k] * lean) * lift - path[k] * drag - up[k] * GRAVITY
  const velocity = { x: v.x + push('x') * seconds, y: v.y + push('y') * seconds, z: v.z + push('z') * seconds }
  const down = -dot(wing, up) // the sine of its bank, right wing down
  const roll = torn ? torn * TUMBLE : down < 0 ? -SPIRAL : SPIRAL
  const rolled = turned(now.attitude, spin('x', roll * seconds))
  return { velocity, attitude: turned(toward(rotate(rolled, { x: 1, y: 0, z: 0 }), velocity, Math.min(1, WEATHERCOCK * seconds)), rolled) }
}

const SINK = 18 // m/s: how fast a helicopter comes down with nobody at its controls
const SLOWING = 8 // s: how long it takes to lose most of its way
const SWING = 2.5 // rad/s: how fast its turbine swings it round, to port, with nobody at its pedals
const DROOP = 0.06 // rad/s: how fast its nose goes down

// dropping is a stricken helicopter's motion some seconds on: its rotor still turns,
// so it comes down upright, faster and faster to a limit, losing its way, and swings
// round on what thrust its turbine has left (0 to 1).
export function dropping(now: Fall, up: Vec, thrust: number, seconds: number): Fall {
  const v = now.velocity, climb = dot(v, up), slower = Math.exp(-seconds / SLOWING)
  const rise = -SINK + (climb + SINK) * Math.exp((-seconds * GRAVITY) / SINK)
  const along = (k: 'x' | 'y' | 'z') => (v[k] - up[k] * climb) * slower + up[k] * rise
  const swing = SWING * thrust * Math.min(1, Math.max(0, -climb / 5)) * seconds
  return { velocity: { x: along('x'), y: along('y'), z: along('z') }, attitude: turned(turned(now.attitude, spin('y', swing)), spin('z', -DROOP * seconds)) }
}

const dot = (a: Vec, b: Vec) => a.x * b.x + a.y * b.y + a.z * b.z

// toward is the turn that takes a unit line a share of the way round to
// another, by the shortest arc.
function toward(from: Vec, to: Vec, share: number): Quat {
  const long = Math.hypot(to.x, to.y, to.z)
  const axis = { x: from.y * to.z - from.z * to.y, y: from.z * to.x - from.x * to.z, z: from.x * to.y - from.y * to.x }
  const sine = Math.hypot(axis.x, axis.y, axis.z)
  if (sine < 1e-9 * long) return { x: 0, y: 0, z: 0, w: 1 }
  const half = (Math.atan2(sine, dot(from, to)) * share) / 2, k = Math.sin(half) / sine
  return { x: axis.x * k, y: axis.y * k, z: axis.z * k, w: Math.cos(half) }
}

// BREAK is where a distant model's wing parts when the battle model tears it
// off, as a share of its half span.
export const BREAK = 0.6

// parted shares a distant model's triangles between the airframe and a wing
// torn off it: lost holds those wholly outboard of the break on a side (-1
// left, 1 right), and kept the rest. across is how far right of the middle each
// vertex lies, m, and span the wingspan.
export function parted(across: ArrayLike<number>, index: ArrayLike<number>, side: number, span: number): { kept: number[]; lost: number[] } {
  const kept: number[] = [], lost: number[] = [], out = (corner: number) => across[corner] * side > (span / 2) * BREAK
  for (let i = 0; i + 2 < index.length; i += 3) {
    const corners = [index[i], index[i + 1], index[i + 2]]
    ;(corners.every(out) ? lost : kept).push(...corners)
  }
  return { kept, lost }
}

// Lamp is one of an aircraft's position lights or strobes: its place in the
// aircraft's own frame, m, its colour, how wide it glows near by, m, and how
// strongly it shines, candela. A position light shows over its own arc about the
// aircraft alone, half either side of its middle, in degrees right of the nose; a
// strobe flashes and shows all round.
export interface Lamp {
  place: Vec
  colour: string
  glow: number
  candela: number
  flash: boolean
  arc?: { middle: number; half: number }
}

// ARCS are the position lights' by their colours: red from dead ahead to 110
// degrees left, green as far right, and white over what is left astern (14 CFR
// 25.1387). FADE is the degrees past its edge one is lost over.
const ARCS: Record<string, { middle: number; half: number }> = { red: { middle: -55, half: 55 }, green: { middle: 55, half: 55 }, white: { middle: 180, half: 70 } }
const FADE = 5
// CANDELA is the least each must shine: 40 for red and green ahead, 20 for white
// astern (14 CFR 25.1391) and 400 for a strobe (25.1401).
const CANDELA = { red: 40, green: 40, white: 20, strobe: 400 }
// CLEAR is the share of a light a nautical mile of clear night air passes, ZERO the
// light of a star of magnitude 0, lux, and FAINTEST the magnitude the eye loses,
// as the stars' own are lost (sky.ts), over the last LOSING of a magnitude.
const CLEAR = 0.9, ZERO = 2.54e-6, FAINTEST = 6, LOSING = 0.7

// lamps are the lights an aircraft shows at night, from its points file's.
export function lamps(lights: Record<string, { position: number[]; colour: string }>): Lamp[] {
  return Object.entries(lights).flatMap(([name, { position, colour }]): Lamp[] => {
    const flash = /^(strobe|beacon)/.test(name), place = { x: position[0], y: position[1], z: position[2] }
    if (flash) return [{ place, colour, glow: 1.9, candela: CANDELA.strobe, flash }]
    if (!name.startsWith('position') || !(colour in ARCS)) return []
    return [{ place, colour, glow: 1.2, candela: CANDELA[colour as 'red' | 'green' | 'white'], flash, arc: ARCS[colour] }]
  })
}

// shows is how a lamp looks to an eye so far away, m, on the way toward it in the
// aircraft's own frame: as bright as a star of that magnitude, and the share of
// it seen, 0 to 1, past the edge of its arc or as the eye loses it.
export function shows(lamp: Lamp, toward: Vec, away: number): { share: number; magnitude: number } {
  const bearing = Math.atan2(toward.z, toward.x), share = (value: number) => Math.min(1, Math.max(0, value))
  const past = lamp.arc ? Math.abs(wrapped(bearing - (lamp.arc.middle * Math.PI) / 180)) * (180 / Math.PI) - lamp.arc.half : 0
  const magnitude = -2.5 * Math.log10((lamp.candela * Math.pow(CLEAR, away / 1852)) / (away * away) / ZERO)
  return { share: share(1 - past / FADE) * share((FAINTEST - magnitude) / LOSING), magnitude }
}

// A light the eye sees on a drone: which way the eye lies from it, on the drone's own axes, how brightly it is drawn
// (sky.ts light, 1 being white) and how wide that looks, in metres at the drone.
export interface Seen {
  lamp: Pick<Lamp, 'place'>
  toward: Vec
  level: number
  width: number
}

// blended is the share of its brightness a light is drawn with among all those seen on its drone. Far off they run into
// one, which is to look as one star giving all their light does, and not as the sum of several: a star's brightness
// goes as the 0.3 power of its light (sky.ts).
export function blended(one: Seen, all: Seen[]): number {
  const { toward, width } = one, long = Math.hypot(toward.x, toward.y, toward.z)
  let light = 0, sum = 0
  for (const other of all) {
    const x = other.lamp.place.x - one.lamp.place.x, y = other.lamp.place.y - one.lamp.place.y, z = other.lamp.place.z - one.lamp.place.z
    const along = (x * toward.x + y * toward.y + z * toward.z) / long, apart = Math.sqrt(Math.max(x * x + y * y + z * z - along * along, 0))
    const level = other.level * Math.max(1 - apart / width, 0)
    light += Math.pow(level, 1 / 0.3)
    sum += level
  }
  return Math.pow(light, 0.3) / sum
}

// Model is what the engine's table has of an aircraft (AIRCRAFT_MODELS): its
// exterior, and its distant stages once they are built.
interface Model {
  exterior?: unknown
  far?: string
}

// standing is the drones that can fly in this build: those whose exterior and
// distant models are both in it, and whose airframe the core knows (accepts).
export function standing(list: Drone[], models: Record<string, Model | undefined>, accepts: (kind: string) => boolean): Drone[] {
  return list.filter((d) => {
    const model = Object.prototype.hasOwnProperty.call(models, d.kind) ? models[d.kind] : undefined
    return !!model?.exterior && !!model.far && accepts(d.kind)
  })
}

// UNMEASURED is the size on screen, in reference pixels, at which a distant
// model is taken to stand in unseen for one whose own sizes have not been
// measured (engine.ts stage_limits): the largest measured so far, the J-35's.
export const UNMEASURED = { medium: 4.7, far: 4.7 }

// A drone is drawn with its full model from its own model's size on the screen
// (#374), however many are at once. AHEAD is how soon before then the model is
// fetched: from this share of that size, so from this many times as far off.
// LINGER is how long, in seconds, it is kept once nothing calls for it, so that
// a turn away and back, or a zoom out and in, does not fetch it twice.
export const AHEAD = 0.4
export const LINGER = 20

// need is how much a drone calls for its full model, 0 where it does not, from
// its size over the one that model is drawn from: near is that at the view's own
// field, which grows only as the two close, and seen as it is drawn now, zoom
// and all, 0 out of view. Zoom counts only for what is in view: it would
// otherwise fetch the model of every drone for tens of kilometres about.
export function need(near: number, seen: number): number {
  return seen >= 1 || near >= AHEAD ? Math.max(near, seen) : 0
}
