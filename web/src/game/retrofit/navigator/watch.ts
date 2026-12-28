// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the unit does while nobody touches it: it keeps its clocks, follows the approach
// from one source to the other, asks what it has to ask, and tells the pilot what he
// ought to know (8-2 to 8-22). Of those messages it raises the ones that can come true here.

import { geodesic } from '../../earth'
import { read, resume, targets, vertical } from '../../garmin/guidance'
import type { Leg } from '../../garmin/plan'
import { signed } from '../../garmin/path'
import { follow } from '../chart'
import { D, FOOT, MILE } from '../paint'
import { here, messages, read as acknowledge, ring, say, tell } from '../suite'
import { arriving, reckoned } from './crossings'
import { descent } from './descent'
import { bind } from './editing'
import { total } from './fields'
import { ONCE } from './messages'
import { localiser } from './procedures'
import { lying, watched } from './spaces'
import { type Desk, type Notice, top } from './state'
import { signal } from './signal'
import { drawn } from './terrain'

const IDLE = 30 // s the knob stays with the NAV radio (2-63)
const MINUTE = 60 // s
// since is how long something has held, or null where it does not.
function since(d: Desk, name: string, so: boolean): number | null {
  if (!so) { delete d.u.known[name]; return null }
  return d.s.time - (d.u.known[name] ??= d.s.time)
}
// begun is whether it has just come to hold.
function begun(d: Desk, name: string, so: boolean): boolean {
  const was = d.u.known[name] !== undefined
  since(d, name, so)
  return so && !was
}
const standing = (d: Desk, name: string, so: boolean, title: string, words = ''): void => tell(d.s, 'navigator', name, so, title, words)
// raise tells of something that happens but once: again if it does again.
function raise(d: Desk, name: string, title: string, words: string): void {
  standing(d, ONCE + name, false, title)
  standing(d, ONCE + name, true, title, words)
}
const once = (d: Desk, name: string, so: boolean, title: string, words: string): void => { if (begun(d, name, so)) raise(d, name, title, words) }
export const announce = (d: Desk, o: Notice): void => raise(d, `notice ${o.name}`, 'SCHEDULED MESSAGE', o.words)

export function watch(d: Desk, seconds: number): void {
  const { u, s } = d
  if (u.knob.mode === 'nav' && s.time - u.knob.turned > IDLE) u.knob.mode = u.settings.knob
  if (top(u).name === 'messages') since(d, 'reading', true)
  else if (u.known.reading !== undefined) { since(d, 'reading', false); acknowledge(s, 'navigator'); for (const m of messages(s, 'navigator')) if (m.name.startsWith(ONCE)) standing(d, m.name, false, m.title) }
  clocks(d, seconds)
  bind(d)
  if (u.settings.vertical.arrive) arriving(d)
  reckoned(d)
  follow(u.chart, s)
  drawn(d)
  captured(d)
  missed(d)
  if (s.time - u.time < 1) return
  u.time = s.time
  route(d)
  approach(d)
  descending(d)
  airspaces(d)
  unit(d)
}

// ---- the clocks ----

function clocks(d: Desk, seconds: number): void {
  const { u, s } = d, f = s.flight, t = u.trip, now = f.time
  if (!f.grounded && (t.departed === null || t.landed !== null)) { t.run += t.landed === null ? 0 : t.landed - (t.departed ?? t.landed); t.departed = now; t.landed = null }
  if (f.grounded && t.departed !== null) t.landed ??= now
  if (!u.fuel.sensors) u.fuel.mass = Math.max(0, u.fuel.mass - f.fuel.flow * seconds)
  if (begun(d, 'timer', !u.watch.up && u.watch.since !== null && total(u.watch, s.time) <= 0)) { raise(d, 'timer', 'TIMER', 'Timer has expired.'); ring(s, 'timer') }
  for (const o of u.notices) {
    if (o.done || now < o.at) continue
    announce(d, o)
    if (o.kind === 'periodic') o.at += o.period * (1 + Math.floor((now - o.at) / o.period))
    else o.done = true
  }
}

// ---- the way flown ----

const active = (d: Desk): Leg | null => d.s.navigator.legs.find((l) => l.key === d.s.navigator.active) ?? null
// captured puts the needle over to the localiser on the way in to the final fix (3-160), once for an approach: the pilot may put it back.
function captured(d: Desk): void {
  const { u, s } = d, n = s.navigator, o = n.plan.approach, leg = active(d), way = o ? `${o.airport} ${o.name}` : '', i = n.legs.findIndex((l) => l.segment === 'approach' && l.role === 'final'), fix = n.legs[i]?.place, end = n.legs[i + 1]?.place
  if (u.settled.approach !== way) u.settled = { source: '', approach: way }
  if (!u.settings.capture || !o || s.source !== 'gps' || u.settled.source || !guided(o.guidance) || leg?.segment !== 'approach' || !fix || !end || n.legs.indexOf(leg) > i || s.heard.nav1?.kind !== 'LOC') return
  const course = geodesic(fix, end).bearing, to = geodesic(s.flight.place, fix), off = signed(to.bearing - course), along = to.distance * Math.cos(off)
  if (Math.abs(to.distance * Math.sin(off)) > 1.2 * MILE || along < 2 * MILE || along > 15 * MILE || Math.abs(signed(s.flight.track - course)) > 90 * D) return
  s.source = 'nav1'
  u.settled.source = 'nav1'
}
const guided = (how: string): boolean => how === 'ils' || how === 'localiser'
// missed goes on past the missed approach point where the pilot has asked for it already, and asks him where he has not (3-153).
function missed(d: Desk): void {
  const { u, s } = d, n = s.navigator, i = n.legs.findIndex((l) => l.key === n.active), at = n.suspended && n.legs[i]?.segment === 'approach' && n.legs[i + 1]?.segment === 'missed'
  if (at && u.missing) { u.missing = false; resume(n); return }
  if (begun(d, 'point', at) && !s.flight.grounded) u.prompt = 'missed'
  if (!at && u.prompt === 'missed') u.prompt = ''
}
function route(d: Desk): void {
  const { u, s } = d, n = s.navigator, f = s.flight, plan = n.plan, r = read(n, here(s)), leg = active(d), goal = plan.destination, turn = r?.turn
  const last = [...(plan.arrival?.legs ?? [])].reverse().find((l) => l.place), bare = !!plan.arrival && !plan.arrival.runway && !plan.approach && !f.grounded && !!last?.place && ['enroute', 'arrival'].includes(leg?.segment ?? '') && geodesic(f.place, last.place).distance < 15 * MILE
  standing(d, 'runway', bare, 'SELECT ARRIVAL RUNWAY', 'Select appropriate runway for arrival procedure.')
  if (begun(d, 'bare', bare)) u.prompt = 'runway'
  else if (!bare && u.prompt === 'runway') u.prompt = ''
  standing(d, 'turn', !!r && !!turn && leg?.path[0] !== 'H' && Math.abs(signed(turn.course - r.course)) > 120 * D && f.speed > 10 && turn.distance / f.speed < MINUTE, 'STEEP TURN', 'Steep turn. Aircraft may overshoot course during turn.')
  once(d, 'arrival', u.settings.arrival.on && !!goal && !f.grounded && geodesic(f.place, goal.place).distance < u.settings.arrival.distance, 'WAYPOINT', `Arriving at ${goal?.identifier ?? ''}.`)
  standing(d, 'clearance', u.expected !== null && leg?.path[0] === 'H' && f.time > u.expected, 'HOLD EFC EXPIRED', 'Current hold EFC time expired.')
}
function approach(d: Desk): void {
  const { u, s } = d, n = s.navigator, o = n.plan.approach, leg = active(d), field = n.plan.destination, i = n.legs.findIndex((l) => l.segment === 'approach' && l.role === 'final'), on = !!o && leg?.segment === 'approach', fix = n.legs[i]?.place, at = leg ? n.legs.indexOf(leg) : -1
  const near = on && (at > i || (at === i && !!fix && geodesic(s.flight.place, fix).distance < 2 * MILE)), wanted = o && field && guided(o.guidance) ? localiser(field, o.runway) : null, got = signal(d)
  standing(d, 'source', near && (guided(o!.guidance) ? s.source === 'gps' : o!.guidance === 'gps' && s.source !== 'gps'), 'CDI SOURCE', 'Select appropriate CDI source for approach.')
  standing(d, 'frequency', on && wanted !== null && s.radio.tuned.nav1.active !== wanted, 'SELECT FREQUENCY', 'Select appropriate NAV frequency for approach.')
  standing(d, 'north', !!o && u.settings.units.angle !== 'magnetic', 'MAGNETIC NORTH APPROACH', 'Verify NAV angles are referenced to Magnetic north.')
  standing(d, 'visual', o?.guidance === 'visual' && !!u.direct && leg?.segment === 'approach' && at > i && n.start !== null, 'VISUAL APPROACH NOT ACTIVE', 'Approach guidance not available when direct-to runway.')
  standing(d, 'level', near && !!o?.vertical && got.position && !got.doubtful && !got.vertical, 'APPROACH DOWNGRADE', 'GPS approach downgraded. Use LNAV minima.')
  standing(d, 'abort', near && !guided(o!.guidance) && (!got.position || got.doubtful), 'ABORT APPROACH', 'GPS approach is no longer available.')
  if (u.cold !== null) since(d, 'cold', true)
  else if (u.known.cold !== undefined) { since(d, 'cold', false); if (o) raise(d, 'warm', 'TEMP COMP DISABLED', 'Temperature Compensation has been disabled.') }
}

// ---- the way down ----

function descending(d: Desk): void {
  const { u, s } = d, n = s.navigator, f = s.flight, how = u.settings.vertical.on && !f.grounded && n.phase !== 'approach', v = how ? vertical(n, here(s)) : null, time = v && f.speed > 1 ? v.target.distance / f.speed : Infinity
  const start = !!v && v.time !== null && v.time <= MINUTE, down = !!v && v.descent === 0, i = n.legs.findIndex((l) => l.key === n.active), final = n.legs.findIndex((l) => l.role === 'final'), r = how ? read(n, here(s)) : null
  if (begun(d, 'top', start)) say(s, 'Vertical track') // 3-87
  standing(d, 'top', start, 'TOD', 'in 1 minute.')
  standing(d, 'foot', down && time <= MINUTE && Math.abs(v!.deviation) < 300 * FOOT, 'BOD', 'in 1 minute.')
  const ahead = how && i >= 0 ? n.legs.slice(i, final < 0 ? undefined : final + 1).filter((l) => l.chosen && l.segment !== 'missed') : [], over = !!v && s.altitude + f.climb * time > v.target.altitude + 250 * FOOT
  standing(d, 'high', down && time < 2 * MINUTE && over && v!.target.leg.chosen?.rule !== 'above', 'VNAV', 'Unable to reach vertical waypoint.')
  const wide = ahead.length > 0 && !!r && Math.abs(r.across) > 10 * MILE, askew = ahead.length > 0 && !!r && !wide && f.speed > 10 && Math.abs(signed(f.track - r.course)) > 70 * D
  standing(d, 'guidance', wide || askew || (!!ahead.length && ahead.every((l) => l.chosen!.altitude < s.altitude - 1) && !targets(n, here(s)).length), 'VNAV', `Unavailable. ${wide ? 'Excessive cross track error.' : askew ? 'Excessive track angle error.' : 'Upcoming flight plan leg not supported.'}`)
  if (!u.descent.on) return
  const c = descent(d), fall = c.altitude !== null && c.altitude < s.altitude
  if (c.time !== null && c.time > 1.5 * MINUTE) u.descent.told = false
  if (fall && c.time !== null && c.time <= MINUTE && !u.descent.told) { u.descent.told = true; raise(d, 'calculator', 'VCALC', 'Approaching top of descent.') }
  once(d, 'level', c.altitude !== null && Math.abs(f.climb) > 1 && Math.sign(f.climb) === Math.sign(c.altitude - s.altitude) && Math.abs(c.altitude - s.altitude) < 300 * FOOT, 'VCALC', 'Arriving at VCALC target altitude.')
}

// ---- what lies about ----

// airspaces tells of those the pilot has asked to be told of, each way of lying to one a message of its own, told afresh as another joins it (8-3).
function airspaces(d: Desk): void {
  const { u, s } = d, f = s.flight, all = f.grounded ? [] : (d.w.database?.airspaces(f.place, Math.max(5 * MILE, f.speed * 600)) ?? []).filter((a) => watched(d, a)).map((a) => lying(d, a)).filter((o) => o.words), told = all.map((o) => ({ name: o.space.identifier, state: o.words }))
  const kinds = new Set([...u.spaces, ...told].map((o) => o.state))
  for (const state of kinds) {
    const now = told.filter((o) => o.state === state)
    if (now.some((o) => !u.spaces.some((x) => x.name === o.name && x.state === state))) standing(d, state, false, '')
    standing(d, state, now.length > 0, 'AIRSPACE ALERT', state)
  }
  u.spaces = told
}
function unit(d: Desk): void {
  const { u, s, w } = d, f = s.flight, set = u.settings, got = signal(d), idle = since(d, 'idle', !s.receiving && !f.grounded)
  standing(d, 'demo', !!u.demo, 'DEMO MODE', 'Demo mode is active. Do not use for navigation.')
  standing(d, 'relief', !w.relief, 'DATABASE', 'Terrain database is not installed, is corrupt, or is not valid for this system.')
  standing(d, 'obstacles', !w.database, 'DATABASE', 'Terrain or Obstacle database not available.')
  standing(d, 'ground', (since(d, 'blank', !!w.relief && !w.relief.at(f.place)) ?? 0) > 20, 'DATABASE', 'Terrain display unavailable for current location.')
  standing(d, 'satellites', Object.values(set.satellites).some((on) => !on), 'SBAS', 'One or more SBAS providers are disabled.')
  standing(d, 'position', !got.position, 'GPS NAVIGATION LOST', 'Insufficient satellites. Use other navigation source.')
  standing(d, 'doubtful', got.position && got.doubtful, 'LOSS OF INTEGRITY (LOI)', 'Verify GPS position with other navigation equipment.')
  standing(d, 'variation', Math.abs(f.place.latitude) > 73 * D, 'MAGNETIC VARIATION', 'Aircraft in area with large mag var. Verify all course angles.')
  standing(d, 'angle', set.units.angle !== 'magnetic', 'NAV ANGLE', set.units.angle === 'true' ? 'NAV angles are referenced to True north (T).' : 'NAV angles are referenced to a user set value (U).')
  standing(d, 'traffic', idle !== null && idle > MINUTE, 'TRAFFIC', 'Traffic device has been in standby for more than 60 seconds.')
}
