// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The H125's forward view as a head-up display (claude/plans/air-h125.md, Decided 13).
// The aircraft has none, so the cockpit has none either: all of it is invented. It has
// three faces: in flight the world's horizon, pitch and flight path; in the hover the
// helicopter seen from above, and where it drifts; with the engine out the speeds to
// glide at and how far that reaches.
//
// Pure: watch keeps what a moment alone does not tell, sight gathers a frame, and draw
// draws it. The layout is in dots of a picture 900 high, from its middle, x right and y
// down, and fills the picture's height whatever its size and zoom (seat.ts enlarged);
// what lies on the world is brought in by as much.
import { outside } from './cirrus-hud'
import { theatre, type Place } from './earth'
import { ahead, signed, turned } from './garmin/path'
import { bearing, clamp, clock, D, decimals, far, FOOT, KNOT, MILE, MINUTE } from './garmin/draw'
import { first, LIMITS, type Reading } from './h125-engine'
import { LIMITS as ROTOR } from './h125-panel'
import { gliding, H125 } from './h125-profile'
import { MAIN } from './h125-rotors'
import { here, high, pedals } from './h125-systems'
import { magnetic, reading, type Suite } from './retrofit/suite'
import { reading as measured, SPEEDS } from './speeds'
import { tangents, type Attitude, type Field, type Flight, type Pen, type Vector } from './station'

const TOP = Math.tan(30 * D) // half the forward view's height, unzoomed
const DOT = TOP / 450
export const FIELD: Field = { left: -1.6, right: 1.6, bottom: -TOP, top: TOP }
export const AMBER = '#ffc14d'
export const RED = '#ff5a46'
const GRAVITY = 9.80665

type Spot = readonly [number, number]
interface Room { left: number; top: number; right: number; bottom: number }

// ---- what is kept from frame to frame ----

export interface Kept {
  hovering: boolean
  rotor: { last: number; changing: number } | null // rpm, and rpm each second
  drift: { north: number; east: number; faster: { north: number; east: number } } | null // m/s over the ground, and m/s²
}
export const fresh = (): Kept => ({ hovering: false, rotor: null, drift: null })

const COMING = 30 * KNOT, GOING = 36 * KNOT // over the ground: the hover's face comes in under one and goes past the other
const JUMP = 40 // m/s², past anything flown: a new place, not a movement
export function watch(k: Kept, f: Flight, rotor: number, seconds: number): void {
  k.hovering = f.groundspeed < (k.hovering ? GOING : COMING)
  const north = f.groundspeed * Math.cos(f.track), east = f.groundspeed * Math.sin(f.track), was = k.drift
  if (seconds <= 0) return
  const ease = (from: number, to: number, time: number) => from + (to - from) * (1 - Math.exp(-seconds / time))
  if (!was || Math.hypot(north - was.north, east - was.east) > JUMP * seconds) k.drift = { north, east, faster: { north: 0, east: 0 } }
  else k.drift = { north, east, faster: { north: ease(was.faster.north, (north - was.north) / seconds, 0.4), east: ease(was.faster.east, (east - was.east) / seconds, 0.4) } }
  k.rotor = { last: rotor, changing: k.rotor ? ease(k.rotor.changing, (rotor - k.rotor.last) / seconds, 0.4) : 0 }
}

// ---- how it flies ----

// ringed is the sink, m/s, at which it comes down into its own wash and at which it is
// through it, going so fast across: null where the wash is left behind. The shares are of
// the speed its wash leaves a hover's disc at, as the flight core has them (world
// games/air/flight/rotor.go, ringed), measured in steady descents at 1,470 to 2,250 kg.
export function ringed(weight: number, density: number, across: number): [number, number] | null {
  const still = Math.sqrt((weight * GRAVITY) / (2 * density * Math.PI * MAIN.radius * MAIN.radius)), carried = across / (1.15 * still)
  return carried >= 1 ? null : [0.5 * still, (0.5 + 1.2 * (1 - Math.pow(carried, 1.5))) * still]
}
// density is the air's, kg/m³, at a pressure altitude and temperature.
const density = (altitude: number, outside: number): number => (101325 * Math.pow(1 - 2.25577e-5 * altitude, 5.25588)) / (287.053 * (outside + 273.15))

const row = (id: string) => SPEEDS.h125.rows.find((r) => r.id === id)!.cells
const speed = (id: string, mass: number, altitude: number): number => { const r = measured(SPEEDS.h125, row(id), mass, altitude); return r && r !== 'vertical' ? r.figure : 0 }

// Glide is how it does without its engine: the speeds that carry it furthest and keep it
// up longest, knots, and through the air how fast it then goes across and down, m/s.
export interface Glide { far: number; slow: number; across: number; down: number }
const RATIO = 4 // m across for each down at the first of them, the rotor held at 410 rpm: 3.95 to 4.29 from the sea to 6,100 m, 1,470 to 1,844 kg (speeds_test.go, sinking)
export function glide(mass: number, altitude: number, outside: number): Glide {
  const far = speed('glide-one', mass, altitude), through = (far * KNOT) / Math.sqrt(density(altitude, outside) / 1.225), down = through / Math.hypot(1, RATIO)
  return { far, slow: speed('descent-off', mass, altitude), across: down * RATIO, down }
}
// reach is the places on level ground it can glide to from a height, m east and south of
// it, by the way it points; the wind carries them all as far as it is up.
export function reach(g: Glide, height: number, wind: { from: number; speed: number }, way: number): { x: number; z: number } {
  const time = Math.max(height, 0) / g.down, x = g.across * Math.sin(way) - wind.speed * Math.sin(wind.from), north = g.across * Math.cos(way) - wind.speed * Math.cos(wind.from)
  return { x: x * time, z: -north * time }
}
// reached is how far that is over the ground along a course: 0 where the wind lets it make no way there.
export function reached(g: Glide, height: number, wind: { from: number; speed: number }, course: number): number {
  const angle = wind.from - course, against = wind.speed * Math.cos(angle), beside = wind.speed * Math.sin(angle)
  if (Math.abs(beside) >= g.across) return 0
  return (Math.max(Math.sqrt(g.across * g.across - beside * beside) - against, 0) * Math.max(height, 0)) / g.down
}

// ---- a frame ----

export interface Sight {
  body: Attitude
  pitch: number
  roll: number
  heading: number // magnetic
  chosen: number | null // the heading selected, magnetic
  path: Vector | null // the way it goes, once it moves
  airspeed: number // m/s
  never: number // knots
  over: number // m/s over the ground
  altitude: number // m, by the pressure set
  height: number | null // m over the ground
  climb: number
  wind: { from: number; speed: number } // off the nose
  first: number // the first limit, 10 the most allowed
  torque: number // %
  rotor: number // rpm
  changing: number // rpm each second
  fuel: { mass: number; low: boolean; time: number | null; range: number | null } // kg, s, m
  hovering: boolean
  drift: { ahead: number; right: number } // m/s
  going: { ahead: number; right: number } // and where that is heading
  ring: [number, number] | null // m/s down
  pedals: number // 0 the left one forward to 1 the right
  next: { name: string; toward: Vector; distance: number; time: number | null } | null
  silent: '' | 'ENGINE OUT' | 'ENGINE IDLE' // why it flies without power
  glide: { far: number; slow: number; reach: number; edge: readonly Vector[] } | null
  time: number
}

const SOON = 2.5 // s ahead that the hover's ring stands
const FLOW = 0.005 // kg/s: with less the engine does not run
// sight is the frame as the game has it: with what the engine display reads, the suite
// where its navigator is lit, and the ground's height under it.
export function sight(k: Kept, f: Flight, r: Reading, suite: Suite | null, idle: boolean, ground: number): Sight {
  const place = here(f), altitude = high(f), eye = theatre.frame.position(place), from = (to: Place): Vector => { const at = theatre.frame.position(to); return { x: at.x - eye.x, y: at.y - eye.y, z: at.z - eye.z } }
  const height = f.radar ?? Math.max(f.position.altitude - Math.max(ground, 0), 0), out = r.gas < 50
  const silent = f.grounded ? '' : out ? 'ENGINE OUT' : idle ? 'ENGINE IDLE' : ''
  const way = silent ? glide(f.weight, altitude, f.outside) : null, c = Math.cos(f.heading), n = Math.sin(f.heading), d = k.drift ?? { north: 0, east: 0, faster: { north: 0, east: 0 } }
  const turnedBy = (north: number, east: number) => ({ ahead: north * c + east * n, right: east * c - north * n })
  const leg = suite && reading(suite), across = Math.sqrt(Math.max(f.true * f.true - f.climb * f.climb, 0)), time = f.fuel.flow > FLOW ? f.fuel.inside / f.fuel.flow : null
  return {
    body: f.body, pitch: f.pitch, roll: f.roll, heading: suite ? magnetic(suite, f.heading) : turned(f.heading - f.variation), chosen: suite?.bugs.heading ?? null, path: f.path,
    airspeed: f.airspeed, never: silent ? gliding(altitude, f.outside) / KNOT : H125.tape.never(altitude, f.outside), over: f.groundspeed, altitude: suite?.altitude ?? f.altitude, height: f.radar, climb: f.climb,
    wind: { from: signed(f.wind.from - f.heading), speed: f.wind.speed }, first: first(r), torque: r.torque, rotor: r.rotor, changing: k.rotor?.changing ?? 0,
    fuel: { mass: f.fuel.inside, low: r.fuel.share < LIMITS.fuel, time, range: time !== null && f.groundspeed > COMING ? time * f.groundspeed : null },
    hovering: k.hovering && !silent, drift: turnedBy(d.north, d.east), going: turnedBy(d.north + d.faster.north * SOON, d.east + d.faster.east * SOON),
    ring: f.grounded ? null : ringed(f.weight, density(altitude, f.outside), across), pedals: pedals(f),
    next: leg ? { name: leg.leg.name.split(' ')[0], toward: from({ ...ahead(place, leg.bearing, leg.distance), altitude: leg.leg.place?.altitude ?? 0 }), distance: leg.distance, time: leg.time } : null,
    silent, time: f.time,
    glide: way && { far: way.far, slow: way.slow, reach: reached(way, height, f.wind, f.heading), edge: Array.from({ length: 49 }, (_, i) => { const at = reach(way, height, f.wind, f.heading + (i - 24) * 3 * D); return { x: at.x, y: -height, z: at.z } }) },
  }
}

// ---- the whole ----

const SPEED = -288, HEIGHT = 190 // the two boxes' left edges
const WIDE = 98, TALL = 18 // a box, and half its height
const CLIMB = 346, LIMIT = -442, TURNS = -366 // the scales' own lines
const FOOTED = 212, FUEL = 262 // the pedals', and the first line of the fuel
// ROOMS are the figures, the scales and what is written with them, which nothing on the world crosses.
export const ROOMS: readonly Room[] = [
  { left: SPEED - 8, top: -26, right: SPEED + WIDE + 8, bottom: 112 }, { left: HEIGHT - 8, top: -26, right: HEIGHT + 122, bottom: 72 },
  { left: CLIMB - 24, top: -114, right: CLIMB + 88, bottom: 114 }, { left: LIMIT - 40, top: -180, right: TURNS + 42, bottom: 166 },
  { left: SPEED - 8, top: FUEL - 14, right: SPEED + 128, bottom: FUEL + 60 },
]
// HOVERING are the same with the pedals', which are drawn in the hover alone.
export const HOVERING: readonly Room[] = [...ROOMS, { left: -156, top: FOOTED - 22, right: 156, bottom: FOOTED + 34 }]
const inside = ([x, y]: Spot, room: Room, clear = 0) => x > room.left - clear && x < room.right + clear && y > room.top - clear && y < room.bottom + clear
const LADDER = 250 // dots from the middle, the furthest a rung stands
const whole = (n: number) => String(Math.round(n))

export function draw(on: Pen, s: Sight, scale = 1): void {
  const line = (...points: Spot[]) => on.path(points.flatMap(([x, y]) => [x * DOT, -y * DOT]))
  const write = (words: string, x: number, y: number, align: 'left' | 'center' | 'right' = 'center', size = 16, turn = 0) => {
    const low = size * 0.06 // a capital's middle lies over its letter's
    on.text(words, (x + low * Math.sin(turn)) * DOT, -(y + low * Math.cos(turn)) * DOT, size * DOT, align, turn)
  }
  const ring = (x: number, y: number, radius: number) => on.ring(x * DOT, -y * DOT, radius * DOT)
  const inked = (colour: string | null, work: () => void) => { if (!colour) return work(); on.ink?.(colour); work(); on.ink?.() }
  const spot = (toward: Vector): Spot | null => { const t = tangents(s.body, toward); return t.ahead ? [t.x / scale / DOT, -t.y / scale / DOT] : null }
  const clearOf = (a: Spot, b: Spot) => outside(a, b, ROOMS).reduce((all, [p, q]) => all + Math.hypot(q[0] - p[0], q[1] - p[1]), 0) > Math.hypot(b[0] - a[0], b[1] - a[1]) - 0.1
  const across = (a: Spot, b: Spot) => { for (const [p, q] of outside(a, b, s.hovering ? HOVERING : ROOMS)) line(p, q) }
  const solid = (...points: Spot[]) => (on.fill ? on.fill(points.flatMap(([x, y]) => [x * DOT, -y * DOT])) : line(...points, points[0]))
  const block = (x: number, from: number, to: number, half: number) => solid([x - half, from], [x + half, from], [x + half, to], [x - half, to])
  // pointer is a filled wedge whose tip stands at x, y and points left or right
  const pointer = (x: number, y: number, way: -1 | 1) => solid([x - 12 * way, y - 7], [x, y], [x - 12 * way, y + 7])
  const hatch = (x: number, y: number, wide: number, tall: number) => line([x, y + tall], [x + wide, y])
  const flash = s.time % 1 < 0.5

  const flown = !s.hovering
  world()
  if (!flown) hover()
  headings()
  limit()
  rotor()
  speeds()
  heights()
  climb()
  wind()
  fuel()
  if (s.silent) inked(AMBER, () => write(s.silent, 0, -322, 'center', 28))

  // ---- laid on the world ----

  function world(): void {
    const c = Math.cos(s.roll), n = Math.sin(s.roll)
    // sky turns a place right of the nose and above it on the level into one on the glass
    const sky = (x: number, y: number): Spot => [x * c - y * n, -(x * n + y * c)]
    const at = (degrees: number) => Math.tan(degrees * D - s.pitch) / scale / DOT
    const gap = flown ? 70 : 100
    if (Math.abs(s.pitch) < 80 * D) for (const side of [-1, 1]) across(sky(side * gap, at(0)), sky(side * 296, at(0)))
    if (!flown) return
    for (let v = Math.ceil((s.pitch / D - 30 * scale) / 10) * 10; v <= s.pitch / D + 30 * scale; v += 10) {
      if (!v || Math.abs(v) > 90) continue
      const y = at(v), tip = y - Math.sign(v) * 9
      if (Math.abs(y) > LADDER) continue
      for (const side of [-1, 1]) {
        if (v > 0) across(sky(side * 82, y), sky(side * 146, y))
        else for (let k = 0; k < 5; k++) across(sky(side * (82 + k * 13), y), sky(side * (90 + k * 13), y))
        across(sky(side * 146, y), sky(side * 146, tip))
        const name = sky(side * 164, y)
        if (!ROOMS.some((room) => inside(name, room, 8))) write(String(Math.abs(v)), ...name, 'center', 14, s.roll)
      }
    }
    // the nose, and the way it goes
    line([-15, 0], [-5, 0])
    line([5, 0], [15, 0])
    line([0, -15], [0, -5])
    const way = s.path && s.over > 15 * KNOT ? spot(s.path) : null
    if (way) {
      const y = clamp(way[1], -260, 300), aside = y > FUEL - 24 ? 133 : 155, x = clamp(way[0], -aside, aside) // its wings short of the figures
      if ((x === way[0] && y === way[1]) || flash) { // it flashes where it is held at the edge, and is not the way
        ring(x, y, 9.5)
        line([x - 27, y], [x - 9.5, y])
        line([x + 9.5, y], [x + 27, y])
        line([x, y - 9.5], [x, y - 19])
      }
    }
    if (s.glide) dashed(s.glide.edge)
    const foot = s.next && spot(s.next.toward)
    if (!s.next || !foot) return
    // the next point is a diamond on a post, so that what stands there shows, and clear of the horizon
    const over = -(foot[0] * n + foot[1] * c) - at(0), rise = Math.max(54, 40 - over), head: Spot = [foot[0] - rise * n, foot[1] - rise * c]
    if (Math.abs(head[0]) > 640 || head[1] < -340 || foot[1] > 420 || ROOMS.some((room) => inside(foot, room, 12) || inside(head, room, 30))) return
    line(foot, head)
    line([head[0], head[1]], [head[0] + 9, head[1] - 9], [head[0], head[1] - 18], [head[0] - 9, head[1] - 9], [head[0], head[1]])
    write(`${far(s.next.distance)} NM${s.next.time === null ? '' : `  ${clock(s.next.time, s.next.time >= 3600)}`}`, head[0], head[1] - 30, 'center', 15)
    write(s.next.name, head[0], head[1] - 48, 'center', 15)
  }
  // dashed is a line on the ground, in dashes of one length wherever it runs, from its
  // middle out each way to where it first meets the figures or the picture's side.
  function dashed(places: readonly Vector[]): void {
    const middle = Math.floor(places.length / 2)
    for (const way of [-1, 1]) {
      let gone = 0, begun = false, last = places.length ? spot(places[middle]) : null
      for (let i = middle + way; i >= 0 && i < places.length; i += way) {
        const at = spot(places[i]), a = last
        last = at
        if (!at || !a) continue
        const long = Math.hypot(at[0] - a[0], at[1] - a[1])
        if ([a, at].some(([x, y]) => Math.abs(x) > -SPEED || Math.abs(y) > 440) || !clearOf(a, at)) {
          if (begun) break
          gone += long
          continue
        }
        begun = true
        for (let t = -(gone % 24); t < long; t += 24) {
          const p = Math.max(t, 0) / (long || 1), q = Math.min(t + 15, long) / (long || 1)
          if (q > p) line([a[0] + (at[0] - a[0]) * p, a[1] + (at[1] - a[1]) * p], [a[0] + (at[0] - a[0]) * q, a[1] + (at[1] - a[1]) * q])
        }
        gone += long
      }
    }
  }

  // ---- in the hover, from above ----

  function hover(): void {
    const round = 76 // dots, its circle: 10 knots over the ground, and past it less for each
    const at = (v: { ahead: number; right: number }): Spot => {
      const knots = Math.hypot(v.ahead, v.right) / KNOT, long = knots <= 10 ? knots * 7.6 : round + (Math.min(knots, 40) - 10) * 3
      return knots < 0.01 ? [0, 0] : [(v.right / KNOT / knots) * long, (-v.ahead / KNOT / knots) * long]
    }
    ring(0, 0, round)
    line([0, -round], [0, -round - 24])
    for (const [x, y] of [[1, 0], [0, 1], [-1, 0]]) line([x * (round - 7), y * (round - 7)], [x * (round + 7), y * (round + 7)])
    ring(0, 0, 5)
    const drift = at(s.drift), going = at(s.going)
    line([0, 0], drift)
    line([1.5, 1.5], [drift[0] + 1.5, drift[1] + 1.5])
    ring(going[0], going[1], 8)
    // the pedals' travel, and where either has little left
    const x = (share: number) => (share - 0.5) * 260
    line([x(0), FOOTED], [x(1), FOOTED])
    for (const share of [0, 0.5, 1]) line([x(share), FOOTED - 7], [x(share), FOOTED + 7])
    inked(AMBER, () => { for (const from of [0, 0.9]) for (let k = 0; k < 4; k++) hatch(x(from) + 2 + k * 6, FOOTED - 6, 5, 12) })
    inked(s.pedals < 0.1 || s.pedals > 0.9 ? AMBER : null, () => solid([x(s.pedals) - 7, FOOTED - 17], [x(s.pedals) + 7, FOOTED - 17], [x(s.pedals), FOOTED - 4]))
    write('L', x(0) - 15, FOOTED, 'center', 16)
    write('R', x(1) + 15, FOOTED, 'center', 16)
    write('PEDAL', 0, FOOTED + 23, 'center', 15)
  }

  // ---- the way it points ----

  function headings(): void {
    const top = -396, wide = 24, each = 8.3, now = s.heading / D
    for (let v = Math.ceil((now - wide) / 5) * 5; v <= now + wide; v += 5) {
      const x = (v - now) * each
      line([x, top], [x, top + (v % 10 ? 6 : 11)])
      if (v % 10 === 0) write(bearing(v * D), x, top - 13, 'center', 16)
    }
    line([-7, top + 25], [0, top + 14], [7, top + 25])
    if (s.chosen === null) return
    const x = clamp(signed(s.chosen - s.heading) / D, -wide, wide) * each
    solid([x, top + 3], [x + 7, top + 14], [x - 7, top + 14])
  }

  // ---- the engine and the rotor ----

  function scaled(low: number, most: number) { return (v: number) => 110 - (260 * (clamp(v, low, most) - low)) / (most - low) }
  function limit(): void {
    const at = scaled(0, 11), x = LIMIT, amber = LIMITS.torque.steady / 10, colour = s.first > 10 ? RED : s.first > amber ? AMBER : null
    line([x - 8, at(0)], [x - 8, at(11)], [x + 8, at(11)], [x + 8, at(0)], [x - 8, at(0)])
    if (s.first > 0.05) inked(colour, () => block(x, at(0) - 2, Math.min(at(s.first), at(0) - 2), 5))
    inked(AMBER, () => line([x - 15, at(amber)], [x + 15, at(amber)]))
    inked(RED, () => { for (const lift of [-0.7, 0.7]) line([x - 18, at(10) + lift], [x + 18, at(10) + lift]) })
    write('LIMIT', x, -167, 'center', 16)
    inked(colour, () => write(decimals(s.first, 1), x, 131, 'center', 22))
    write(`TRQ ${whole(s.torque)}%`, x, 153, 'center', 15)
  }
  function rotor(): void {
    const at = scaled(300, 440), x = TURNS, [low, most] = s.silent ? ROTOR.glide : ROTOR.power
    line([x, at(300)], [x, at(440)])
    block(x, at(low), at(most), 4)
    inked(RED, () => { for (const v of ROTOR.glide) for (const lift of [-0.7, 0.7]) line([x - 11, at(v) + lift], [x + 11, at(v) + lift]) })
    const stopped = s.rotor < ROTOR.turbine[0] && s.torque < 1 && s.height !== null && s.height < 3 // at rest on the ground, where slow is no fault
    const colour = stopped ? null : s.rotor < ROTOR.glide[0] || s.rotor > ROTOR.glide[1] ? RED : s.rotor < low - 0.5 || s.rotor > most + 0.5 ? AMBER : null
    inked(colour, () => {
      const y = at(s.rotor), gone = clamp(-s.changing * 1.5, -40, 40)
      pointer(x + 6, y, -1)
      if (s.silent && Math.abs(gone) > 3) {
        const way = Math.sign(gone)
        line([x + 27, y], [x + 27, y + gone])
        line([x + 22, y + gone - 6 * way], [x + 27, y + gone], [x + 32, y + gone - 6 * way])
      }
      write(whole(s.rotor), x, 131, 'center', 22)
    })
    write('ROTOR', x, -167, 'center', 16)
  }

  // ---- the two boxes ----

  function boxed(x: number, figure: string, name: string, colour: string | null): void {
    line([x, -TALL], [x + WIDE, -TALL], [x + WIDE, TALL], [x, TALL], [x, -TALL])
    if (name) write(name, x + 9, 0, 'left', 16)
    inked(colour, () => write(figure, x + WIDE - 9, 0, 'right', 26))
  }
  function rows(x: number, words: readonly (readonly [string, string | null])[]): void { words.forEach(([each, colour], i) => inked(colour, () => write(each, x, 38 + 21 * i, 'left', 17))) }
  function speeds(): void {
    const knots = s.airspeed / KNOT, shown = knots < 20 ? '---' : whole(knots), past = knots > s.never
    if (!flown) {
      boxed(SPEED, whole(s.over / KNOT), 'GS', null)
      return rows(SPEED, [[`IAS ${shown}`, null]])
    }
    boxed(SPEED, shown, '', past ? RED : null)
    const g = s.glide
    rows(SPEED, [[`GS ${whole(s.over / KNOT)}`, null], [`VNE ${whole(s.never)}`, past ? RED : null], ...(g ? ([[`GLIDE ${g.far}`, null], [`SLOWEST ${g.slow}`, null]] as const) : [])])
    if (g && Math.abs(knots - g.far) <= 5) pointer(SPEED + WIDE + 4, 0, -1) // at the speed that carries it furthest
  }
  function heights(): void {
    const feet = s.altitude / FOOT, over = s.height === null ? null : s.height / FOOT, low = over === null ? '---' : whole(over < 200 ? over : Math.round(over / 10) * 10)
    if (!flown) {
      boxed(HEIGHT, low, 'R', null)
      return rows(HEIGHT, [[`ALT ${whole(feet)}`, null]])
    }
    boxed(HEIGHT, whole(feet / 10) + '0', '', null)
    rows(HEIGHT, [[`R ${low}`, null], ...(s.glide ? ([[`REACH ${decimals(s.glide.reach / MILE, 1)} NM`, null]] as const) : [])])
  }

  // ---- how fast it climbs ----

  function climb(): void {
    const x = CLIMB, at = (rate: number) => -clamp(rate / 1000, -3, 3) * 35, rate = s.climb / MINUTE, ring_ = s.ring && s.ring.map((v) => v / MINUTE)
    line([x, at(3000)], [x, at(-3000)])
    for (let v = -3; v <= 3; v++) line([x, at(v * 1000)], [x + (v ? 9 : 15), at(v * 1000)])
    // from where it would sink into its own wash, to where it would be through it
    if (ring_) inked(AMBER, () => { for (let y = at(-ring_[0]); y < at(-ring_[1]) - 1; y += 6) hatch(x + 2, y, 11, 6) })
    const caught = ring_ && -rate > ring_[0] && -rate < ring_[1]
    inked(caught ? AMBER : null, () => {
      pointer(x - 3, at(rate), 1)
      if (Math.abs(rate) >= 50) write(`${rate < 0 ? '-' : '+'}${Math.round(Math.abs(rate) / 10) * 10}`, x + 21, at(rate), 'left', 17)
    })
  }

  // ---- the wind and the fuel ----

  function wind(): void {
    const knots = s.wind.speed / KNOT, x = 404, y = 222
    if (knots < 1) return
    const dx = -Math.sin(s.wind.from), dy = Math.cos(s.wind.from), r = 23 // the way it blows
    for (const side of [-0.7, 0.7]) line([x - dx * r + dy * side, y - dy * r - dx * side], [x + dx * r + dy * side, y + dy * r - dx * side])
    for (const side of [-1, 1]) line([x + dx * r, y + dy * r], [x + dx * (r - 11) - dy * 6 * side, y + dy * (r - 11) + dx * 6 * side])
    write('WIND', x, y - 40, 'center', 15)
    write(whole(knots), x, y + 42, 'center', 20)
  }
  function fuel(): void {
    const { mass, low, time, range } = s.fuel, words = [`FUEL ${whole(mass)} KG`]
    if (time !== null && !s.silent) {
      const minutes = Math.floor(time / 60)
      words.push(`TIME ${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, '0')}`)
      if (range !== null) words.push(`RANGE ${whole(range / MILE)} NM`)
    }
    inked(low ? AMBER : null, () => words.forEach((each, i) => write(each, SPEED, FUEL + 23 * i, 'left', 18)))
  }
}

// LEGIBLE has it fill the forward view's height (station.ts Symbols).
export const LEGIBLE = { letter: 14 * DOT * 0.7, middle: 0, fills: true } as const
