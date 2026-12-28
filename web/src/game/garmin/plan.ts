// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A flight plan: where it begins and ends, the procedures loaded into it and
// the legs between. A plan is a value: every edit answers a new one, so that a
// unit may hold as many as it likes (an active and a standby, a stored list)
// and compare or cancel. Each leg keeps its key through every edit, which is
// how whoever is flying the plan finds the leg again.

import { geodesic, type Place } from '../earth'
import { ahead, at, between, length, turned, type Side } from './path'
import type { Airport, Airway, Limit, Part, Procedure, Transition, Waypoint } from './database'

export type Segment = 'departure' | 'enroute' | 'arrival' | 'approach' | 'missed'
export interface Leg extends Part {
  key: number
  segment: Segment
  region: string
  kind: Waypoint['kind'] | 'runway' | 'point' // what its end is
  airway: string // the airway it was loaded along
  pattern: string // the search pattern it belongs to
  chosen: Limit | null // the altitude it is to be flown to: its published one where the unit takes that, or the pilot's
  angle: number | null // the path down to it the pilot has set
}
export interface Loaded {
  airport: string
  kind: Procedure['kind']
  name: string
  runway: string
  transition: string
  guidance: Procedure['guidance']
  slope: number | null
  crossing: number | null
  vertical: boolean
  minimum: number | null
  legs: Leg[]
  missed: Leg[]
}
export interface Plan {
  name: string
  origin: Airport | null
  destination: Airport | null
  departure: Loaded | null
  enroute: Leg[]
  arrival: Loaded | null
  approach: Loaded | null
  next: number // the key the next leg takes; 0 and 1 are the origin's and the destination's
}
export const ORIGIN = 0
export const DESTINATION = 1

export const fresh = (name = ''): Plan => ({ name, origin: null, destination: null, departure: null, enroute: [], arrival: null, approach: null, next: 2 })

function made(part: Part, key: number, segment: Segment, more: Partial<Leg> = {}): Leg {
  return { ...part, key, segment, region: '', kind: part.place ? 'fix' : 'point', airway: '', pattern: '', chosen: null, angle: null, ...more }
}
const toward = (w: Waypoint): Part => ({ path: 'TF', name: w.identifier, place: w.place })
const field = (airport: Airport, key: number): Leg => made(toward(airport), key, 'enroute', { region: airport.region, kind: airport.kind })

// route is every leg in the order it is flown. The origin and the destination are waypoints of it only while no departure
// or approach stands in their place.
export function route(plan: Plan): Leg[] {
  const out: Leg[] = []
  if (plan.departure) out.push(...plan.departure.legs)
  else if (plan.origin) out.push(field(plan.origin, ORIGIN))
  out.push(...plan.enroute)
  if (plan.arrival) out.push(...plan.arrival.legs)
  if (plan.approach) out.push(...plan.approach.legs, ...plan.approach.missed)
  else if (plan.destination) out.push(field(plan.destination, DESTINATION))
  return out
}
export const find = (plan: Plan, key: number): Leg | null => route(plan).find((l) => l.key === key) ?? null

export const depart = (plan: Plan, airport: Airport | null): Plan => ({ ...plan, origin: airport, departure: plan.departure && plan.departure.airport === airport?.identifier ? plan.departure : null })
export const arrive = (plan: Plan, airport: Airport | null): Plan => {
  const same = (l: Loaded | null) => (l && l.airport === airport?.identifier ? l : null)
  return { ...plan, destination: airport, arrival: same(plan.arrival), approach: same(plan.approach) }
}

// placed puts legs among the enroute ones, before the leg of a key, or last.
function placed(plan: Plan, legs: Leg[], before: number | null): Plan {
  const at = before === null ? -1 : plan.enroute.findIndex((l) => l.key === before)
  const enroute = [...plan.enroute]
  enroute.splice(at < 0 ? enroute.length : at, 0, ...legs)
  return { ...plan, enroute, next: Math.max(plan.next, ...legs.map((l) => l.key + 1)) }
}
export const insert = (plan: Plan, waypoint: Waypoint, before: number | null = null): Plan => placed(plan, [made(toward(waypoint), plan.next, 'enroute', { region: waypoint.region, kind: waypoint.kind })], before)
// point puts in a place that is no record of the database: one read off the map, or entered by its coordinates.
export const point = (plan: Plan, name: string, place: Place, before: number | null = null): Plan => placed(plan, [made({ path: 'TF', name, place }, plan.next, 'enroute', { kind: 'point' })], before)

// head puts in a heading to fly until the pilot goes on to the next leg.
export const head = (plan: Plan, course: number, before: number | null = null): Plan => placed(plan, [made({ path: 'VM', name: '', course: turned(course) }, plan.next, 'enroute')], before)

// amend changes the leg of a key wherever it stands.
export function amend(plan: Plan, key: number, change: Partial<Leg>): Plan {
  const list = (legs: Leg[]) => (legs.some((l) => l.key === key) ? legs.map((l) => (l.key === key ? { ...l, ...change } : l)) : legs)
  const loaded = (l: Loaded | null) => l && { ...l, legs: list(l.legs), missed: list(l.missed) }
  return { ...plan, enroute: list(plan.enroute), departure: loaded(plan.departure), arrival: loaded(plan.arrival), approach: loaded(plan.approach) }
}
// remove takes a leg out. The origin and destination go by depart and arrive.
export function remove(plan: Plan, key: number): Plan {
  if (key === ORIGIN) return depart(plan, null)
  if (key === DESTINATION) return arrive(plan, null)
  const list = (legs: Leg[]) => legs.filter((l) => l.key !== key)
  const loaded = (l: Loaded | null) => l && { ...l, legs: list(l.legs), missed: list(l.missed) }
  return { ...plan, enroute: list(plan.enroute), departure: loaded(plan.departure), arrival: loaded(plan.arrival), approach: loaded(plan.approach) }
}
// invert is the plan flown the other way. Procedures belong to one direction and are dropped, as is what hangs on it: holds and chosen altitudes.
export function invert(plan: Plan): Plan {
  const enroute = plan.enroute.filter((l) => l.path === 'TF').map((l) => ({ ...l, chosen: null, angle: null }))
  // the airway a leg was loaded along is the one that led to it: turned round, it leads to the one before
  const airways = enroute.map((l) => l.airway)
  enroute.reverse()
  enroute.forEach((l, i) => (l.airway = i === 0 ? '' : airways[enroute.length - i]))
  return { ...plan, origin: plan.destination, destination: plan.origin, departure: null, arrival: null, approach: null, enroute }
}

// along is an airway's fixes from one to another, either way, without the first, which the plan already holds.
export function along(airway: Airway, from: string, to: string): Airway['fixes'] | null {
  const a = airway.fixes.findIndex((f) => f.identifier === from), b = airway.fixes.findIndex((f) => f.identifier === to)
  if (a < 0 || b < 0 || a === b) return null
  return a < b ? airway.fixes.slice(a + 1, b + 1) : airway.fixes.slice(b, a).reverse()
}
// follow loads an airway from a leg already in the plan to its exit, after that leg.
export function follow(plan: Plan, key: number, airway: Airway, to: string): Plan | null {
  const i = plan.enroute.findIndex((l) => l.key === key)
  const fixes = i < 0 ? null : along(airway, plan.enroute[i].name, to)
  if (!fixes) return null
  const legs = fixes.map((f, k) => made({ path: 'TF', name: f.identifier, place: f.place }, plan.next + k, 'enroute', { region: f.region, airway: airway.name }))
  return placed(plan, legs, plan.enroute[i + 1]?.key ?? null)
}

const same = (a: Part, b: Part) => a.name === b.name && !!a.place && !!b.place && geodesic(a.place, b.place).distance < 100
// joined is two runs of parts as one: where the second opens with the fix the first ends at, that fix stands once.
function joined(a: Part[], b: Part[]): Part[] {
  if (!a.length || !b.length || b[0].path !== 'IF' || !same(a[a.length - 1], b[0])) return [...a, ...b]
  const last = { ...a[a.length - 1] }
  last.limit ??= b[0].limit
  last.role ??= b[0].role
  return [...a.slice(0, -1), last, ...b.slice(1)]
}
// load puts a procedure into the plan in place of any of its kind there, by the transition named, and makes its airport the
// plan's origin or destination. An arrival gives up an end the approach begins with.
export function load(plan: Plan, airport: Airport, procedure: Procedure, transition: Transition | null = null, runway = procedure.runway): Plan {
  const parts = procedure.kind === 'departure' ? joined(procedure.parts, transition?.parts ?? []) : joined(transition?.parts ?? [], procedure.parts)
  let key = plan.next
  const segment = procedure.kind
  const list = (from: Part[], kind: Segment) => from.map((p) => made(p, key++, kind, { region: airport.region, kind: /^RW\d/.test(p.name) ? 'runway' : p.place ? 'fix' : 'point', chosen: p.limit && p.limit.rule !== 'below' && kind !== 'departure' && kind !== 'missed' ? p.limit : null }))
  const legs = list(parts, segment), missed = list(procedure.missed, 'missed')
  const loaded: Loaded = { airport: airport.identifier, kind: procedure.kind, name: procedure.name, runway, transition: transition?.name ?? '', guidance: procedure.guidance, slope: procedure.slope, crossing: procedure.crossing, vertical: procedure.vertical, minimum: procedure.minimum, legs, missed }
  const out = procedure.kind === 'departure' ? depart(plan, airport) : arrive(plan, airport)
  return { ...out, [procedure.kind]: loaded, next: key }
}
export const unload = (plan: Plan, kind: Procedure['kind']): Plan => ({ ...plan, [kind]: null })

export interface Hold {
  course: number // inbound, true
  turn: Side
  time?: number
  distance?: number
}
// hold puts one at a leg's fix, after the leg, or changes the one already there.
export function hold(plan: Plan, key: number, how: Hold): Plan | null {
  const legs = route(plan), i = legs.findIndex((l) => l.key === key), leg = legs[i]
  if (!leg?.place) return null
  const shape = { course: turned(how.course), turn: how.turn, time: how.time, distance: how.distance }
  const there = leg.path === 'HM' ? leg : legs[i + 1]?.path === 'HM' && same(legs[i + 1], leg) ? legs[i + 1] : null
  if (there) return amend(plan, there.key, shape)
  const added = made({ path: 'HM', name: leg.name, place: leg.place, ...shape }, plan.next, leg.segment, { region: leg.region, kind: leg.kind })
  const list = (from: Leg[]) => from.flatMap((l) => (l.key === key ? [l, added] : [l]))
  const loaded = (l: Loaded | null) => l && { ...l, legs: list(l.legs), missed: list(l.missed) }
  if (key === ORIGIN) return { ...plan, enroute: [added, ...plan.enroute], next: plan.next + 1 }
  if (key === DESTINATION) return null // nothing may follow the destination: a hold there is one at a waypoint put in before it
  return { ...plan, enroute: list(plan.enroute), departure: loaded(plan.departure), arrival: loaded(plan.arrival), approach: loaded(plan.approach), next: plan.next + 1 }
}

// offset puts a waypoint on the plan a distance before a leg's fix, or after it where positive, on the legs either side. A
// distance that runs past the next fix is refused, since the point would not lie on the leg named.
export function offset(plan: Plan, key: number, distance: number, name: string): Plan | null {
  const i = plan.enroute.findIndex((l) => l.key === key)
  const legs = route(plan), k = legs.findIndex((l) => l.key === key)
  const here = legs[k], other = legs[distance < 0 ? k - 1 : k + 1]
  if (i < 0 || !here.place || !other?.place || (distance < 0 ? here : other).path !== 'TF') return null
  const line = between(here.place, other.place)
  if (Math.abs(distance) >= length(line) || distance === 0) return null
  return point(plan, name, at(line, Math.abs(distance)).place, distance < 0 ? key : (plan.enroute[i + 1]?.key ?? null))
}

// Pattern is a search flown as a run of legs: the H125's unit lists these five (GTN guide, pages 293 to 295).
export interface Pattern {
  kind: 'parallel' | 'ladder' | 'square' | 'sector' | 'orbit'
  start: Place // the first point, or the middle for a sector and an orbit
  track: number // the first leg's
  turn: Side // the first turn's
  length: number // a leg's, a sector's radius or an orbit's
  spacing: number // between tracks
  count: number // legs, or for a sector its times round
}
// search is a pattern's parts. The unit names their ends as it lists them.
export function search(p: Pattern): Part[] {
  const right = p.turn === 'right' ? 1 : -1, quarter = (right * Math.PI) / 2
  const parts: Part[] = [{ path: 'TF', name: '', place: p.start }]
  let place = p.start, course = p.track
  // each run keeps its course by the grid at the start, so that tracks stay parallel though meridians close in
  const run = (angle: number, distance: number) => {
    const grid = geodesic(p.start, place)
    const slew = grid.distance < 1 ? 0 : grid.arrival - grid.bearing
    place = ahead(place, angle + slew, distance)
    parts.push({ path: 'TF', name: '', place })
  }
  if (p.kind === 'parallel' || p.kind === 'ladder') {
    // both sweep to and fro; a parallel track's long legs lie along its track, a ladder's rungs across it
    const along = p.kind === 'parallel' ? p.track : p.track + quarter
    const over = p.kind === 'parallel' ? p.track + quarter : p.track
    for (let k = 0; k < p.count; k++) {
      if (k) run(over, p.spacing)
      run(k % 2 ? along + Math.PI : along, p.length)
    }
  } else if (p.kind === 'square') {
    for (let k = 0; k < p.count; k++, course += quarter) run(course, p.spacing * (Math.floor(k / 2) + 1))
  } else if (p.kind === 'sector') {
    // three triangles that meet at the middle, each side a radius long, every turn 120 degrees the same way
    const third = (right * 2 * Math.PI) / 3
    for (let round = 0; round < p.count; round++, course += right * (Math.PI / 6)) // a second time round goes between the first's tracks
      for (let k = 0; k < 3; k++) {
        run(course, p.length)
        run(course + third, p.length)
        place = p.start
        parts.push({ path: 'TF', name: '', place })
        course += 2 * third
      }
  } else {
    const edge = ahead(p.start, p.track - quarter, p.length)
    parts[0].place = edge
    parts.push({ path: 'RF', name: '', place: edge, centre: p.start, radius: p.length, turn: p.turn, overfly: true })
  }
  return parts
}
// scatter puts a search into the plan as one named group.
export function scatter(plan: Plan, pattern: Pattern, name: string, before: number | null = null): Plan {
  return placed(plan, search(pattern).map((part, k) => made({ ...part, name: `${name}${k + 1}` }, plan.next + k, 'enroute', { kind: 'point', pattern: name })), before)
}
export const gather = (plan: Plan, name: string): Plan => ({ ...plan, enroute: plan.enroute.filter((l) => l.pattern !== name) })
