// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Flying a plan: which leg is active and when the next one is, how far off
// the path the aircraft is and how wide the deviation's scale, the vertical
// path down to the altitudes the plan sets, and times and distances. Leg
// changes, the scales by phase of flight and where sequencing stops are the
// pilot's guides' (190-02955-01 Rev A, pages 90 to 95, 244 and 296; the
// GTN's, 190-02327-03 Rev H); what differs between units is a Unit's.

import { geodesic, type Place } from '../earth'
import { at, finish, into, length, near, signed, turned, type Piece, type State } from './path'
import { ORIGIN, route, type Leg, type Plan } from './plan'
import { radius, trace, type Performance, type Start, type Stretch } from './trace'

const MILE = 1852
const FOOT = 0.3048
const D = Math.PI / 180

export type Phase = 'departure' | 'terminal' | 'enroute' | 'oceanic' | 'approach' | 'missed'
// Unit is what one make of flight deck does differently from another.
export interface Unit {
  leave: number // from the departure airport to where the scale widens to en route
  arrive: number // from the destination to where it narrows to terminal
  bank: number // a planned turn's steepest
  rate: number // and fastest
  descent: number // the path down that is planned where nothing sets one, rad
  width: number | null // the scale's widest, where the pilot has set one
}
export interface Here {
  place: Place // altitude: above sea level, by the altimeter
  track: number // true
  speed: number // over the ground, m/s
  climb: number // m/s, up
  remote: boolean // no airport within 200 NM
}
export interface Navigator {
  unit: Unit
  plan: Plan
  legs: Leg[]
  stretches: Stretch[]
  performance: Performance
  active: number | null // the key of the leg being flown
  start: { key: number; state: State; course?: number; vectors?: boolean; short?: boolean } | null // short: it has been before the fix since
  piece: number // which piece of the active stretch
  suspended: boolean // the next leg waits for the pilot
  observed: number | null // OBS: the course chosen to the active fix, and no leg follows
  released: boolean // a hold is to be left when its fix comes round
  circling: boolean // past a hold's entry, on its circuit
  phase: Phase
  missed: boolean // the pilot has begun the missed approach
  scale: number // full deflection of the deviation, m
}

const performance = (unit: Unit, speed: number): Performance => ({ speed: Math.max(speed, 30), bank: unit.bank, rate: unit.rate, climb: 3 })

export function navigator(unit: Unit, plan: Plan): Navigator {
  const n: Navigator = { unit, plan, legs: [], stretches: [], performance: performance(unit, 80), active: null, start: null, piece: 0, suspended: false, observed: null, released: false, circling: false, phase: 'enroute', missed: false, scale: 2 * MILE }
  adopt(n, plan)
  return n
}

const current = (n: Navigator) => n.legs.findIndex((l) => l.key === n.active)
function retrace(n: Navigator): void {
  const i = n.start ? n.legs.findIndex((l) => l.key === n.start!.key) : -1
  const start: Start | null = n.start && i >= 0 ? { index: i, state: n.start.state, course: n.start.course, vectors: n.start.vectors } : null
  n.stretches = trace(n.legs, n.performance, start, n.plan.origin?.place.altitude ?? 0)
}
// adopt takes an edited plan. The leg being flown goes on if it is still there; where it is gone, the one now in its place is flown.
export function adopt(n: Navigator, plan: Plan): void {
  const before = current(n), was = n.legs
  n.plan = plan
  n.legs = route(plan)
  if (n.active !== null && current(n) < 0) {
    const left = was.slice(before + 1).find((l) => n.legs.some((m) => m.key === l.key))
    n.active = left?.key ?? null
    n.start = null
    settle(n)
  }
  if (n.start && !n.legs.some((l) => l.key === n.start!.key)) n.start = null
  retrace(n)
}
function settle(n: Navigator): void {
  n.piece = 0
  n.suspended = false
  n.observed = null
  n.released = false
  n.circling = false
}

// activate flies the leg of a key along the plan's own path to it.
export function activate(n: Navigator, key: number): boolean {
  const i = n.legs.findIndex((l) => l.key === key)
  if (i < 0) return false
  n.active = key
  n.start = null
  n.missed = n.legs[i].segment === 'missed'
  settle(n)
  retrace(n)
  return true
}
// direct flies straight to a leg's fix from where the aircraft is, on a course if one is chosen.
export function direct(n: Navigator, key: number, here: Here, course?: number): boolean {
  const leg = n.legs.find((l) => l.key === key)
  if (!leg?.place) return false
  n.active = key
  n.start = { key, state: { place: here.place, course: here.track }, course }
  n.missed = leg.segment === 'missed'
  settle(n)
  retrace(n)
  return true
}
// vectors flies the final approach course to its fix, carried back as far as the vectors need.
export function vectors(n: Navigator, here: Here): boolean {
  const i = n.legs.findIndex((l) => l.segment === 'approach' && l.role === 'final')
  const next = n.legs[i + 1]
  const leg = n.legs[i]
  if (i < 0 || !leg.place || !next?.place) return false
  const line = geodesic(leg.place, next.place)
  n.active = leg.key
  n.start = { key: leg.key, state: { place: here.place, course: here.track }, course: line.bearing, vectors: true }
  n.missed = false
  settle(n)
  n.legs = n.legs.map((l) => (l === leg ? { ...l, course: line.bearing } : l))
  retrace(n)
  return true
}
// begin starts a plan from where the aircraft is: on the leg after the origin.
export function begin(n: Navigator): boolean {
  const first = n.legs.find((l) => l.key !== ORIGIN && l.path !== 'IF')
  return !!first && activate(n, first.key)
}

// observe sets a course to the active fix and keeps it active; with none, the plan goes on from there on that course.
export function observe(n: Navigator, course: number | null): boolean {
  const i = current(n)
  if (i < 0 || !n.legs[i].place) return false
  if (course !== null) n.observed = turned(course)
  else if (n.observed !== null) {
    n.start = { key: n.legs[i].key, state: { place: n.legs[i].place!, course: n.observed }, course: n.observed, vectors: true, short: true }
    n.observed = null
    n.piece = 0
    n.legs = n.legs.map((l, k) => (k === i ? { ...l, course: n.start!.course } : l))
    retrace(n)
  }
  return true
}
// resume is the SUSP button: the leg that waited for the pilot is done. A hold is flown round to its fix first.
export function resume(n: Navigator): void {
  if (!n.suspended) return
  const i = current(n)
  n.suspended = false
  if (i >= 0 && n.legs[i].path[0] === 'H') n.released = true
  else if (i >= 0) advance(n, i)
}
// suspend stops sequencing by hand.
export const suspend = (n: Navigator): void => {
  if (n.active !== null) n.suspended = true
}

function advance(n: Navigator, i: number): void {
  const next = n.legs[i + 1]
  if (!next) {
    n.suspended = true
    return
  }
  const missed = next.segment === 'missed'
  n.active = next.key
  n.missed = missed
  settle(n)
}

// pieces is what is being flown now: the active stretch, or its circuit once a hold's entry is done.
const pieces = (n: Navigator, stretch: Stretch) => (n.circling && stretch.round.length ? stretch.round : stretch.pieces)

// step carries the navigator on to where the aircraft now is.
export function step(n: Navigator, here: Here, home: { origin: number; destination: number } = reach(n, here)): void {
  // Turns are laid for the speed being flown, and laid again as it changes, but never while one is being flown.
  const drawn = n.performance.speed, wanted = Math.max(here.speed, 30)
  if (Math.abs(wanted - drawn) > drawn * 0.05) {
    const i = current(n)
    const now = i < 0 ? null : pieces(n, n.stretches[i])[n.piece]
    if (now?.kind !== 'arc' && !(i >= 0 && n.legs[i].path[0] === 'H' && n.piece > 0)) {
      const before = i < 0 ? 0 : n.stretches[i].pieces.length
      n.performance = performance(n.unit, wanted)
      retrace(n)
      if (i >= 0 && n.stretches[i].pieces.length !== before) n.piece = 0
    }
  }
  for (let guard = 0; guard < 8; guard++) {
    const i = current(n)
    if (i < 0) break
    if (n.observed !== null || n.suspended) {
      // a hold or an orbit goes round for as long as it waits
      if (run(n, n.stretches[i], here) && n.observed === null && n.stretches[i].round.length) {
        n.circling = true
        n.piece = 0
      }
      break
    }
    if (!done(n, n.stretches[i], here)) break
    const leg = n.legs[i], next = n.legs[i + 1]
    // The missed approach point, a leg only the pilot ends and the plan's last one wait.
    if (!next || (next.segment === 'missed' && leg.segment !== 'missed') || (n.stretches[i].end === 'manual')) {
      n.suspended = true
      break
    }
    advance(n, i)
  }
  scaling(n, here, home)
}

// run moves on through the pieces of a stretch the aircraft has passed the end of, and answers whether it has passed them all.
function run(n: Navigator, stretch: Stretch, here: Here): boolean {
  const list = pieces(n, stretch)
  while (n.piece < list.length && near(list[n.piece], here.place).along >= length(list[n.piece])) n.piece++
  if (n.piece < list.length) return false
  n.piece = Math.max(0, list.length - 1)
  return true
}
// done is whether a leg has ended, by what ends it.
function done(n: Navigator, stretch: Stretch, here: Here): boolean {
  const leg = stretch.leg
  if (leg.path[0] === 'H') {
    const round = run(n, stretch, here)
    if (leg.path === 'HA' && here.place.altitude >= (leg.limit?.altitude ?? 0) - 15) n.released = true
    if (!round) return false
    // over the fix at the end of the entry or of a circuit
    if (leg.path === 'HF' || n.released) return true
    n.circling = true
    n.piece = 0
    if (leg.path === 'HM') n.suspended = true
    return false
  }
  if (stretch.round.length) {
    // an orbit goes round until the pilot ends it
    if (run(n, stretch, here)) n.piece = 0
    if (!n.released) n.suspended = true
    return n.released
  }
  if (n.start?.vectors && !n.start.short && n.start.key === leg.key) {
    // vectors begun beyond the fix, on the downwind, bring the aircraft back past it before it can be flown over
    const line = stretch.pieces[0]
    n.start.short = near(line, here.place).along < length(line)
    return false
  }
  if (stretch.end === 'altitude') {
    run(n, stretch, here)
    return here.place.altitude >= (leg.limit?.altitude ?? 0)
  }
  return run(n, stretch, here)
}

function reach(n: Navigator, here: Here): { origin: number; destination: number } {
  const far = (p: Place | undefined) => (p ? geodesic(here.place, p).distance : Infinity)
  return { origin: far(n.plan.origin?.place), destination: far(n.plan.destination?.place) }
}

// aligned is whether a leg goes on the way another does, near enough that the narrow scale still holds.
const STRAIGHT = new Set(['CA', 'CD', 'CF', 'CI', 'CR', 'DF', 'FA', 'FC', 'FD', 'FM', 'IF', 'TF'])
const blend = (from: number, to: number, share: number) => from + (to - from) * Math.min(1, Math.max(0, share))

// scaling settles the phase of flight and the width of the deviation's scale.
function scaling(n: Navigator, here: Here, home: { origin: number; destination: number }): void {
  const i = current(n)
  const leg = i < 0 ? null : n.legs[i]
  let phase: Phase, scale: number
  const wide = (distance: number, edge: number) => blend(MILE, 2 * MILE, (distance - edge) / MILE)
  const first = n.legs.findIndex((l) => l.segment === leg?.segment)
  const final = n.legs.findIndex((l) => l.segment === 'approach' && l.role === 'final')
  if (leg?.segment === 'missed') {
    const narrow = i === first && STRAIGHT.has(leg.path) && Math.abs(signed(bearing(n, i) - finalCourse(n))) < 3 * D
    phase = narrow || (n.stretches[i].end === 'altitude' && i === first) ? 'missed' : 'terminal'
    scale = phase === 'missed' ? 0.3 * MILE : MILE
  } else if (leg?.segment === 'approach' && final >= 0 && i >= final && (i > final || ready(n, here, i))) {
    phase = 'approach'
    scale = narrowing(n, here, final, i)
  } else if (leg?.segment === 'departure') {
    const straight = i <= first + 1 && STRAIGHT.has(leg.path)
    phase = straight ? 'departure' : 'terminal'
    scale = straight ? 0.3 * MILE : MILE
  } else if (leg?.segment === 'approach') {
    phase = 'terminal'
    scale = MILE
  } else {
    const out = wide(home.origin, n.unit.leave), back = wide(home.destination, n.unit.arrive - MILE)
    scale = Math.min(out, back)
    phase = scale <= MILE ? 'terminal' : 'enroute'
    if (leg?.segment === 'arrival' && scale > MILE) {
      // an arrival is flown on the terminal scale from its first fix, however far out
      const from = n.legs[first].place
      scale = i > first && from ? Math.min(scale, blend(2 * MILE, MILE, geodesic(from, here.place).distance / MILE)) : scale
      phase = scale <= MILE ? 'terminal' : 'enroute'
    }
    if (here.remote && phase === 'enroute') {
      phase = 'oceanic'
      scale = 4 * MILE
    }
  }
  n.phase = phase
  n.scale = n.unit.width === null ? scale : Math.min(scale, n.unit.width)
}
// ready is whether the approach's scale may begin on the way to its final fix: tracking for it within 45 degrees of the final course.
function ready(n: Navigator, here: Here, i: number): boolean {
  const fix = n.legs[i].place
  if (!fix) return false
  const g = geodesic(here.place, fix), course = finalCourse(n)
  return Math.abs(signed(here.track - course)) < 45 * D && Math.abs(signed(g.bearing - course)) < 45 * D && g.distance < 2 * MILE
}
function finalCourse(n: Navigator): number {
  const i = n.legs.findIndex((l) => l.segment === 'approach' && l.role === 'final')
  const a = n.legs[i]?.place, b = n.legs[i + 1]?.place
  return a && b ? geodesic(a, b).bearing : 0
}
const bearing = (n: Navigator, i: number) => {
  const own = n.stretches[i].own
  return own ? at(own, 0).course : 0
}
export const THRESHOLD = 350 * FOOT // the scale where an approach without its own course width ends
// narrowing is the approach's scale: from a mile, two miles before the final fix, to 0.3 NM at it, or to the angle that comes to 350 ft at the threshold if that is less.
function narrowing(n: Navigator, here: Here, final: number, i: number): number {
  const fix = n.legs[final].place, end = n.legs[final + 1]?.place
  if (!fix || !end) return 0.3 * MILE
  const whole = geodesic(fix, end).distance
  const angle = 2 * D // the guide's "angle set by system" is not published: the FAA's for a lateral path this wide
  const left = geodesic(here.place, end).distance
  const narrow = (distance: number) => Math.min(0.3 * MILE, THRESHOLD + Math.max(0, distance) * Math.tan(angle))
  if (i === final) return blend(narrow(whole), MILE, geodesic(here.place, fix).distance / (2 * MILE))
  return narrow(Math.min(left, whole))
}

export interface Reading {
  leg: Leg
  course: number // the desired track there, true
  across: number // right of it, m
  scale: number
  phase: Phase
  bearing: number // to the active fix
  distance: number // to it, or to where the leg is expected to end
  from: boolean // the fix is behind
  time: number | null // s to it
  heading: boolean // the course is a heading to steer
  suspended: boolean
  observed: boolean
  turn: { course: number; distance: number } | null // the next course and how far off the turn to it begins
}
// read is what the indicators show.
export function read(n: Navigator, here: Here): Reading | null {
  const i = current(n)
  if (i < 0) return null
  const stretch = n.stretches[i], leg = n.legs[i]
  const list = pieces(n, stretch)
  const piece: Piece | undefined = list[Math.min(n.piece, list.length - 1)]
  const on = n.observed !== null && leg.place ? near(into(leg.place, n.observed, MILE), here.place) : piece ? near(piece, here.place) : null
  const end = leg.place && leg.path[0] !== 'F' ? leg.place : piece ? finish(list[list.length - 1]).place : null
  if (!end) return null
  const g = geodesic(here.place, end)
  const course = on?.course ?? g.bearing
  // Past the fix the needle's arrow turns round: by the piece's own length where the path ends there, else by the bearing.
  const from = n.observed !== null ? Math.abs(signed(g.bearing - course)) > Math.PI / 2 : !!piece && !!on && n.piece === list.length - 1 && on.along > length(piece)
  let turn: Reading['turn'] = null
  for (let k = n.piece, away = piece && on ? length(piece) - on.along : 0; piece && n.observed === null && k < list.length; k++) {
    if (k > n.piece) {
      const p = list[k]
      if (p.kind === 'arc') {
        const after = list[k + 1] ? at(list[k + 1], 0).course : k + 1 < list.length ? 0 : (n.stretches[i + 1]?.own && at(n.stretches[i + 1].own!, 0).course) ?? finish(p).course
        turn = { course: after, distance: away }
        break
      }
      away += length(p)
    }
  }
  return { leg, course, across: on?.across ?? 0, scale: n.scale, phase: n.phase, bearing: g.bearing, distance: g.distance, from, time: here.speed > 10 ? g.distance / here.speed : null, heading: stretch.heading, suspended: n.suspended, observed: n.observed !== null, turn }
}

// remaining is how far it is along the path from here to the end of a stretch: what times and the vertical path are reckoned by.
// The active leg is never less than the straight way to its end, which is all there is to go by abeam that end or past it.
export function remaining(n: Navigator, here: Here, to: number): number | null {
  const i = current(n)
  if (i < 0 || to < i) return null
  const list = pieces(n, n.stretches[i])
  let sum = 0
  if (list.length) {
    const p = list[Math.min(n.piece, list.length - 1)]
    sum += length(p) - near(p, here.place).along
    for (let k = n.piece + 1; k < list.length; k++) sum += length(list[k])
  }
  sum = Math.max(sum, read(n, here)?.distance ?? 0)
  for (let k = i + 1; k <= to; k++) for (const p of n.stretches[k].pieces) sum += length(p)
  return sum
}

// Target is an altitude the plan comes down to: where, and on what path.
export interface Target {
  index: number
  leg: Leg
  altitude: number
  angle: number
  distance: number // along the path from the aircraft
}
// Legs whose length over the ground is not known carry no vertical path past them.
const VAGUE = new Set(['HM', 'HA', 'VA', 'VD', 'VI', 'VM', 'VR', 'FM', 'CA', 'FA', 'PI'])
// targets is every altitude still ahead that the plan descends to, up to the final fix, where the approach's own path takes over.
export function targets(n: Navigator, here: Here): Target[] {
  const i = current(n), out: Target[] = []
  if (i < 0) return out
  const behind = read(n, here)?.from ?? false // the active fix, where nothing has gone on from it
  let altitude = here.place.altitude
  for (let k = i; k < n.legs.length; k++) {
    const leg = n.legs[k]
    if (VAGUE.has(leg.path) || leg.segment === 'missed') break
    if (leg.chosen && !(behind && k === i)) {
      const aim = leg.chosen.rule === 'between' ? Math.min(leg.chosen.altitude, Math.max(leg.chosen.floor ?? 0, altitude)) : leg.chosen.altitude
      if (aim < altitude - 1) {
        const distance = remaining(n, here, k) ?? 0
        const before = out.length ? distance - out[out.length - 1].distance : distance
        // the planned path is steepened where it would not fit between two altitudes
        const fits = Math.atan2(altitude - aim, Math.max(before, 1))
        const angle = leg.angle ?? Math.max(n.unit.descent, out.length ? fits : 0)
        out.push({ index: k, leg, altitude: aim, angle, distance })
        altitude = aim
      }
    }
    if (leg.role === 'final') break
  }
  return out
}
export interface Vertical {
  target: Target
  deviation: number // above the path, m
  required: number // the climb rate that comes to the altitude at the fix, m/s: negative down
  descent: number // m to the top of descent, nought once past it
  time: number | null // s to it
  path: number // the climb rate that keeps to the path, m/s
}
// vertical is the path down to the next altitude the plan sets.
export function vertical(n: Navigator, here: Here): Vertical | null {
  const target = targets(n, here)[0]
  if (!target || here.speed < 10) return null
  const over = here.place.altitude - target.altitude
  const slope = Math.tan(target.angle)
  const descent = Math.max(0, target.distance - over / slope)
  return {
    target,
    deviation: over - target.distance * slope,
    required: target.distance > 0 ? (-over * here.speed) / target.distance : 0,
    descent,
    time: descent > 0 ? descent / here.speed : null,
    path: -here.speed * slope,
  }
}

// Glide is the path down a final approach.
export interface Glide {
  deviation: number // above it, m
  scale: number // full deflection, m
  published: boolean // false where the unit reckoned it itself: advisory, and the minimum is still a floor
}
const NARROWEST = 15 // m: the glidepath's scale is an angle, but never less than this
// glide is where the aircraft is against the path that crosses a threshold at a height, on a slope. A quarter of the slope
// is full deflection either way, as on an ILS.
export function glide(threshold: Place, crossing: number, slope: number, here: Place, published: boolean): Glide {
  const distance = geodesic(here, threshold).distance
  const wanted = threshold.altitude + crossing + distance * Math.tan(slope)
  return { deviation: here.altitude - wanted, scale: Math.max(NARROWEST, distance * Math.tan(slope / 4)), published }
}

export interface Trip {
  index: number
  leg: Leg
  distance: number // along the path from the aircraft
  time: number | null
}
// trip is every fix still ahead, with how far and how long to it: the flight plan page's columns.
export function trip(n: Navigator, here: Here): Trip[] {
  const i = current(n)
  if (i < 0) return []
  let sum = remaining(n, here, i) ?? 0
  return n.legs.slice(i).map((leg, k) => {
    if (k) for (const p of n.stretches[i + k].pieces) sum += length(p)
    return { index: i + k, leg, distance: sum, time: here.speed > 10 ? sum / here.speed : null }
  })
}

// intercept is the turn a pilot or an autopilot steers to come onto the path: the course to fly now, by how far off it is.
// A line is closed on at up to 45 degrees, eased by the turn's own size, and an arc is led by its curve.
export function steer(n: Navigator, here: Here): { course: number; curve: number } | null {
  const r = read(n, here)
  if (!r) return null
  const i = current(n), list = pieces(n, n.stretches[i]), piece = n.observed === null ? list[Math.min(n.piece, list.length - 1)] : undefined
  const size = radius(n.performance)
  const close = Math.acos(Math.max(Math.SQRT1_2, 1 - Math.abs(r.across) / (2 * size)))
  return { course: turned(r.course - Math.sign(r.across) * close), curve: piece?.kind === 'arc' ? Math.sign(piece.sweep) / piece.radius : 0 }
}
