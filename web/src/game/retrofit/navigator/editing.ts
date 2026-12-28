// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Every change to the flight plan goes through here, since the plan on the page is not
// always the one being flown: a direct-to a waypoint that is not in it is flown in its
// place (3-131), and a parallel track is flown beside it (3-113).

import { destination, geodesic, type Place } from '../../earth'
import type { Waypoint } from '../../garmin/database'
import { activate, adopt, begin, direct as straight } from '../../garmin/guidance'
import { length, near, signed } from '../../garmin/path'
import { amend, arrive, depart, DESTINATION, fresh, hold, type Hold, insert, type Leg, offset, ORIGIN, type Pattern, type Plan, point, remove, route, scatter } from '../../garmin/plan'
import { here } from '../suite'
import { type Desk, entry, type Holding, listed, record, remember, type Searching, type Spot } from './state'

export const MOST = 99 // legs in a plan (3-79)
// planned is the plan as the pilot has it on the page.
export const planned = (d: Desk): Plan => d.u.aside ?? d.u.under ?? d.s.navigator.plan
export const empty = (p: Plan): boolean => !p.origin && !p.destination && !p.enroute.length && !p.departure && !p.arrival && !p.approach

// flanks says on which sides of a waypoint a point can be put along the way: beside the airports too, where no procedure stands there (3-115).
export function flanks(plan: Plan, key: number): { before: boolean; after: boolean } {
  const all = route(plan), k = all.findIndex((l) => l.key === key), own = plan.enroute.some((l) => l.key === key), straight = (a: Leg | undefined, b: Leg | undefined): boolean => !!a?.place && !!b?.place && b.path === 'TF'
  return { before: (own || (key === DESTINATION && !plan.arrival)) && straight(all[k - 1], all[k]), after: (own || key === ORIGIN) && straight(all[k], all[k + 1]) }
}
// apart puts that point in, so far before the waypoint, or after it where positive; nothing where the leg is no longer than that.
export function apart(plan: Plan, key: number, distance: number, name: string): Plan | null {
  if (plan.enroute.some((l) => l.key === key)) return offset(plan, key, distance, name)
  const all = route(plan), k = all.findIndex((l) => l.key === key), back = distance < 0
  if (!distance || !flanks(plan, key)[back ? 'before' : 'after']) return null
  const from = all[k].place!, way = geodesic(from, all[back ? k - 1 : k + 1].place!)
  return Math.abs(distance) < way.distance ? point(plan, name, destination(from, way.bearing, Math.abs(distance)), back ? null : (plan.enroute[0]?.key ?? null)) : null
}

// revise puts a changed plan where the old one was. A leg being flown that has been given another key by the change goes on being flown.
export function revise(d: Desk, plan: Plan): void {
  const { u } = d, n = d.s.navigator, was = n.legs.find((l) => l.key === n.active) ?? null, start = n.start
  if (plan.destination?.identifier !== planned(d).destination?.identifier) { u.landing = null; u.cold = null }
  if (u.aside) { u.aside = plan; return }
  if (u.track) { u.under = plan; adopt(n, beside(plan, u.track)) } else adopt(n, plan)
  if (n.active === null && was) {
    const same = n.legs.find((l) => l.place && was.place && l.name === was.name && geodesic(l.place, was.place).distance < 500), into = plan.approach?.legs.find((l) => l.place)
    if (same) { n.active = same.key; n.start = start && { ...start, key: same.key }; adopt(n, n.plan) } else if (into) straight(n, into.key, here(d.s))
  }
  if (n.active === null && route(plan).length > 1) begin(n)
  bind(d)
}
// bind has the legs flown carry what the plan itself has no place for: the altitude set at the destination, and none at all while vertical navigation is off (3-88).
export function bind(d: Desk): void {
  const { u, s } = d, n = s.navigator, on = u.settings.vertical.on
  if (!n.legs.some((l) => (l.key === DESTINATION && l.chosen !== u.landing) || (!on && l.chosen))) return
  n.legs = n.legs.map((l) => (!on && l.chosen ? { ...l, chosen: null } : l.key === DESTINATION && on ? { ...l, chosen: u.landing } : l))
}
// replace starts another plan in place of the one there.
export function replace(d: Desk, plan: Plan): void {
  const { u } = d, n = d.s.navigator
  Object.assign(u, { aside: null, track: null, under: null, direct: null, expected: null, landing: null, cold: null })
  n.active = null
  n.start = null
  adopt(n, plan)
  if (route(plan).length > 1) begin(n)
}
export const clear = (d: Desk): void => replace(d, fresh())
// fly activates a leg: back on the plan itself where a direct-to had it laid aside.
export function fly(d: Desk, key: number): void {
  const { u } = d, n = d.s.navigator
  if (u.aside) { const plan = u.aside; u.aside = null; n.active = null; n.start = null; adopt(n, plan) }
  u.direct = null
  activate(n, key)
}

// ---- waypoints ----

// demote makes a plan's end a waypoint like any other, so that something can go beyond it.
export function demote(plan: Plan, end: 'origin' | 'destination'): Plan {
  const field = plan[end]
  if (!field) return plan
  return end === 'origin' ? insert(depart(plan, null), field, plan.enroute[0]?.key ?? null) : insert(arrive(plan, null), field)
}
// after is what a waypoint put in after a leg goes before: another leg, the end of the way there (DESTINATION), or nothing.
export function after(plan: Plan, key: number): number | null {
  const all = route(plan), next = all[all.findIndex((l) => l.key === key) + 1]
  return !next ? null : plan.enroute.some((l) => l.key === next.key) ? next.key : DESTINATION
}
// put adds a waypoint to a plan before a leg, or with none at its very end. The first airport of a plan is its origin, and one put last its destination.
export function put(d: Desk, plan: Plan, p: Spot, before: number | null = null): Plan {
  const r = record(d, p), field = r && (r.kind === 'airport' || r.kind === 'heliport') ? r : null
  if (field && empty(plan)) return depart(plan, field)
  if (before === ORIGIN && plan.origin) {
    const rest = demote(plan, 'origin')
    return field ? depart(rest, field) : one(rest, r, p, rest.enroute[0].key)
  }
  if (before === null && !plan.approach && !plan.arrival) {
    const rest = demote(plan, 'destination')
    return field ? arrive(rest, field) : one(rest, r, p, null)
  }
  return one(plan, r, p, before === DESTINATION ? null : before)
}
function one(plan: Plan, r: Waypoint | null, p: Spot, before: number | null): Plan {
  if (r && p.kind !== 'user') return insert(plan, r, before)
  return listed(p) ? insert(plan, { kind: 'fix', identifier: p.name, region: p.region, name: p.title, place: p.place }, before) : point(plan, p.name || 'MAPWPT', p.place, before) // where its square is still on its way, its place is known already
}
// loading asks for a waypoint's own record, which an airport's procedures and runways need, and does a thing with it at once if it is here.
export function loading(d: Desk, p: Spot, done: () => void): void {
  if (!listed(p) || record(d, p)) { done(); return }
  void d.w.database?.record(entry(p)).then(done, done)
}
export function add(d: Desk, p: Spot, before: number | null = null): boolean {
  if (route(planned(d)).length >= MOST) return false
  remember(d.u, p)
  revise(d, put(d, planned(d), p, before))
  return true
}
export const drop = (d: Desk, key: number): void => revise(d, remove(planned(d), key))
export const change = (d: Desk, key: number, how: Partial<Leg>): void => revise(d, amend(planned(d), key, how))

// ---- direct-to ----

export interface Aim { key?: number | null; course?: number | null; hold?: Holding | null; search?: Searching | null }
// headed flies straight to a waypoint, on a course if one is given: to the plan's own leg where it has one, or off the plan. A search there goes at the end of the way (3-138).
export function headed(d: Desk, p: Spot, how: Aim = {}): void {
  const { u, s } = d, n = s.navigator, own = planned(d), course = how.course ?? undefined
  let plan = own, leg = how.key != null ? route(plan).find((l) => l.key === how.key) : route(plan).find((l) => l.name === p.name && l.place && l.path[0] !== 'H' && geodesic(l.place, p.place).distance < 500)
  remember(u, p)
  u.track = null
  u.under = null
  u.expected = how.hold?.expected ?? null
  if (!leg && how.search && !empty(plan)) { plan = put(d, plan, p, DESTINATION); leg = plan.enroute[plan.enroute.length - 1] }
  if (leg) {
    const extra = furnished(d, plan, leg, how)
    if (u.aside || n.plan !== extra.plan) { u.aside = null; adopt(n, extra.plan) }
    straight(n, extra.key, here(s), course)
    u.direct = { key: extra.key, course: how.course ?? null }
    bind(d)
    return
  }
  u.aside = u.aside ?? (empty(own) ? null : own)
  const alone = put(d, fresh(), p), whole = alone.origin ? arrive(fresh(), alone.origin) : alone, extra = furnished(d, whole, route(whole)[0], how)
  n.active = null
  n.start = null
  adopt(n, extra.plan)
  straight(n, extra.key, here(s), course)
  u.direct = { key: extra.key, course: how.course ?? null }
}
// furnished is a plan with a hold or a search at the leg flown to. Nothing may follow a destination, so that one becomes a waypoint first.
function furnished(d: Desk, plan: Plan, leg: Leg, how: Aim): { plan: Plan; key: number } {
  if (!how.hold && !how.search) return { plan, key: leg.key }
  const open = leg.key === DESTINATION ? demote(plan, 'destination') : plan, key = leg.key === DESTINATION ? open.enroute[open.enroute.length - 1].key : leg.key
  const held = how.hold ? (hold(open, key, inbound(how.hold)) ?? open) : open
  return { plan: how.search && leg.place ? searched(d, held, how.search, { name: leg.name, place: leg.place }, after(held, key)) : held, key }
}
// inbound is a hold's course to its fix, whichever way the pilot gave it.
const inbound = (h: Holding): Hold => ({ course: h.inbound ? h.course : h.course + Math.PI, turn: h.turn, ...(h.timed ? { time: h.time } : { distance: h.distance }) })
// undirect takes a direct-to away: the plan it left is flown again, on the leg nearest the aircraft (3-135).
export function undirect(d: Desk): void {
  const { u, s } = d, n = s.navigator, plan = planned(d)
  u.direct = null
  u.aside = null
  if (route(plan).length < 2) { replace(d, fresh()); return }
  replace(d, plan)
  const away = n.stretches.map((t, i) => (i && t.pieces.length && n.legs[i].segment !== 'missed' ? Math.min(...t.pieces.map((o) => { const g = near(o, s.flight.place); return Math.abs(g.across) + Math.max(0, -g.along, g.along - length(o)) })) : Infinity)), best = away.indexOf(Math.min(...away))
  if (best > 0 && away[best] < Infinity) activate(n, n.legs[best].key)
}

// ---- holds and searches ----

export function holding(plan: Plan, key: number, h: Holding): Plan | null {
  const open = key === DESTINATION ? demote(plan, 'destination') : plan
  return hold(open, key === DESTINATION ? open.enroute[open.enroute.length - 1].key : key, inbound(h))
}
export const KINDS: Record<Pattern['kind'], string> = { parallel: 'Parallel Track', sector: 'Sector Search', square: 'Expanding Square', orbit: 'Orbit', ladder: 'Creeping Ladder' }
export const pattern = (o: Searching, start: Place): Pattern => ({ kind: o.kind, start, track: o.track, turn: o.turn, length: o.length, spacing: o.spacing, count: o.count })
// searched puts a search in after a waypoint. Its points are numbered on from those already there: SAR01, SAR02 (3-121).
export function searched(d: Desk, plan: Plan, o: Searching, from: { name: string; place: Place }, before: number | null): Plan {
  const title = `${KINDS[o.kind]} – ${from.name}`, taken = new Set(plan.enroute.map((l) => l.pattern))
  let name = title
  for (let k = 2; taken.has(name); k++) name = `${title} ${k}`
  d.u.searches[name] = o
  const open = before === null ? demote(plan, 'destination') : plan
  let count = open.enroute.filter((l) => l.pattern).length
  const all = scatter(open, pattern(o, from.place), name, before === DESTINATION ? null : before)
  return { ...all, enroute: all.enroute.map((l) => (l.pattern === name ? { ...l, name: `SAR${String(++count).padStart(2, '0')}` } : l)) }
}

// ---- a parallel track ----

// beside is a plan with its enroute legs moved to one side. Each corner is moved along the line that halves it, so that the tracks keep their distance.
export function beside(plan: Plan, how: { distance: number; side: 'left' | 'right' }): Plan {
  const legs = route(plan), way = how.side === 'right' ? 1 : -1, moved = new Map<number, Place>()
  for (const l of plan.enroute) {
    const i = legs.findIndex((o) => o.key === l.key), before = legs[i - 1]?.place, after = legs[i + 1]?.place
    if (!l.place || l.path !== 'TF') continue
    const into = before && geodesic(before, l.place).distance > 1 ? geodesic(before, l.place).arrival : null, out = after && geodesic(l.place, after).distance > 1 ? geodesic(l.place, after).bearing : null
    if (into === null && out === null) continue
    const turn = into !== null && out !== null ? signed(out - into) : 0, course = into === null ? out! : into + turn / 2, share = Math.max(0.35, Math.cos(turn / 2))
    moved.set(l.key, { ...destination(l.place, course + (way * Math.PI) / 2, how.distance / share), altitude: l.place.altitude })
  }
  return { ...plan, enroute: plan.enroute.map((l) => (moved.has(l.key) ? { ...l, name: `${l.name}-p`, place: moved.get(l.key) } : l)) }
}
// parallel starts one, changes it, or ends it with none. It answers why it cannot be flown, or nothing (3-114).
export function parallel(d: Desk, how: { distance: number; side: 'left' | 'right' } | null): string {
  const { u, s } = d, n = s.navigator, plan = planned(d)
  if (!how) { u.track = null; u.under = null; adopt(n, plan); return '' }
  const active = n.legs.find((l) => l.key === n.active)
  if (n.start || u.aside || !active) return 'Parallel Track Unavailable\nActive leg does not support parallel track.'
  if (active.segment !== 'enroute' || !['TF'].includes(active.path)) return 'Parallel Track Unavailable\nActive leg type does not support parallel track.'
  const sharp = plan.enroute.some((l, i) => { const legs = route(plan), k = legs.findIndex((o) => o.key === l.key), a = legs[k - 1]?.place, b = legs[k + 1]?.place; return i >= 0 && a && b && l.place && Math.abs(signed(geodesic(l.place, b).bearing - geodesic(a, l.place).arrival)) > (120 * Math.PI) / 180 })
  if (sharp) return 'Parallel Track Unavailable\nInvalid route geometry.'
  u.under = plan
  u.track = how
  adopt(n, beside(plan, how))
  return ''
}
