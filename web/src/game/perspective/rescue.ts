// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Safe Return, the emergency autoland: it picks an airport, flies there, lands
// and stops, telling those aboard and on the radio what it does (190-02955-03
// Rev A, pages 684 to 704). How it weighs one runway against another, and its
// flare, are not published: those are ours.

import { geodesic, type Place } from '../earth'
import type { Airport, Procedure, Transition } from '../garmin/database'
import * as guide from '../garmin/guidance'
import { signed } from '../garmin/path'
import * as plans from '../garmin/plan'
import * as autopilot from './director'
import { clamp, D, FOOT, KNOT, MILE, MINUTE } from './paint'
import * as radios from './radio'
import { type Final, final, hard, here, sense, type Unit, type World } from './unit'
import { counted, place, spelled, strip } from '../garmin/voice'

export type Phase = 'warning' | 'choosing' | 'flying' | 'landing' | 'rolling' | 'stopped' | 'over'
export interface Goal { airport: Airport; procedure: Procedure; transition: Transition | null; runway: Airport['runways'][number]; end: Airport['runways'][number]['ends'][number]; floor: number }
export interface Rescue {
  phase: Phase
  since: number // the unit's time this phase began
  began: number
  goal: Goal | null
  fix: number | null // the key of the final fix
  level: number // the altitude it keeps until it goes down to the approach
  settled: number // s it has been on the path, at its height and speed
  flare: boolean
  called: number // when the radio was last spoken on
  voices: number // how many times the warning has been spoken
  trail: Place[] // where it has been, a point every ten seconds
  marked: number // when the last was laid
}
const WARNING = 10, CHOOSING = 5 // s
const LEAST = { length: 4500 * FOOT, width: 75 * FOOT }
const REACH = 200 * MILE
const CRUISE = 140 * KNOT, APPROACH = 95 * KNOT, FINAL = 80 * KNOT

const say = (u: Unit, words: string): void => { u.sounds.push({ say: words }) }
const enter = (u: Unit, r: Rescue, phase: Phase): void => {
  r.phase = phase
  r.since = u.time
}

// start brings it in: by its switch, or for a pilot who answers nothing.
export function start(u: Unit, why: 'switch' | 'alertness'): void {
  if (u.rescue && u.rescue.phase !== 'over') return
  if (u.flight.grounded) return
  if (!u.director.autopilot || why === 'switch') autopilot.press(u.director, 'LVL', sense(u))
  u.rescue = { phase: 'warning', since: u.time, began: u.time, goal: null, fix: null, level: 0, settled: 0, flare: false, called: -Infinity, voices: 0, trail: [], marked: -Infinity }
}
// cancel is the AP key or the stick's red button: the aircraft is the pilot's again.
export function cancel(u: Unit): void {
  const r = u.rescue
  if (!r || r.phase === 'over') return
  enter(u, r, 'over')
  u.director.autopilot = u.director.damper = false
  u.director.approach = u.director.profile = false
}
export const flying = (u: Unit): boolean => !!u.rescue && u.rescue.phase !== 'over'

// length is how far a transition and its approach run from where the aircraft is, a hold or a procedure turn counted as ten miles.
function length(from: Place, parts: readonly { place?: Place; path: string }[]): number {
  let sum = 0, at = from
  for (const p of parts) {
    if (/^(H|PI)/.test(p.path)) sum += 10 * MILE
    if (!p.place) continue
    sum += geodesic(at, p.place).distance
    at = p.place
  }
  return sum
}
// choose is the best runway in reach: hard, wide and long enough, with a satellite approach that has a path down, by distance and wind.
export function choose(u: Unit, w: World): Goal | null {
  const f = u.flight
  let best: { goal: Goal; score: number } | null = null
  const reach = Math.min(REACH, range(u) * 0.8)
  for (const { record } of w.database?.within(f.place, REACH, ['airport']) ?? []) {
    const airport = record as Airport
    if (airport.private || w.database!.airspaces(airport.place, 1).some((a) => a.class === 'B' && !a.grounded && a.floor <= airport.place.altitude + 1)) continue
    const tower = airport.frequencies.some((x) => x.use === 'TOWER')
    for (const runway of airport.runways) {
      if (!hard(runway.surface) || runway.width < LEAST.width || runway.length < LEAST.length) continue
      for (const end of runway.ends) {
        const procedure = airport.procedures.find((p) => p.kind === 'approach' && p.guidance === 'gps' && p.runway === end.name && p.slope !== null)
        if (!procedure) continue
        const against = f.wind.speed * Math.cos(f.wind.from - end.bearing), aside = Math.abs(f.wind.speed * Math.sin(f.wind.from - end.bearing))
        if (against < -10 * KNOT) continue
        for (const transition of procedure.transitions.length ? procedure.transitions : [null]) {
          const way = length(f.place, [...(transition?.parts ?? []), ...procedure.parts])
          if (way > reach) continue
          const score = way / MILE - (tower ? 15 : 0) - against / KNOT + 0.7 * (aside / KNOT)
          if (!best || score < best.score) best = { goal: { airport, procedure, transition, runway, end, floor: 0 }, score }
        }
      }
    }
  }
  return best?.goal ?? null
}
// range is how far the fuel aboard goes at the present flow.
export const range = (u: Unit): number => {
  const f = u.flight, fuel = f.supplies.fuel[0] + f.supplies.fuel[1]
  return f.engine.flow > 0 ? (fuel / f.engine.flow) * Math.max(f.speed, 60 * KNOT) : fuel > 0 ? REACH : 0
}

// load puts the approach in place of the plan, with a hold at its final fix, and finds the height that clears the ground all the way.
function load(u: Unit, r: Rescue, goal: Goal, w: World): void {
  let plan = plans.load(plans.fresh(), goal.airport, goal.procedure, goal.transition)
  const legs = plan.approach!.legs, i = legs.findIndex((l) => l.role === 'final'), fix = legs[i]
  if (fix?.place) {
    const next = legs[i + 1]?.place ?? goal.end.place
    plan = plans.hold(plan, fix.key, { course: geodesic(fix.place, next).bearing, turn: 'right', time: 60 }) ?? plan
    r.fix = fix.key
  }
  let from = u.flight.place, floor = 0
  for (const l of legs) {
    if (!l.place) continue
    const g = geodesic(from, l.place), steps = Math.ceil(g.distance / (MILE / 2))
    for (let k = 0; k <= steps; k++) {
      const place = { latitude: from.latitude + ((l.place.latitude - from.latitude) * k) / Math.max(1, steps), longitude: from.longitude + (signed(l.place.longitude - from.longitude) * k) / Math.max(1, steps), altitude: 0 }
      floor = Math.max(floor, w.relief?.at(place)?.height ?? 0)
    }
    from = l.place
    if (l === fix) break
  }
  goal.floor = floor + 1000 * FOOT
  r.level = Math.round(u.altitude / FOOT / 100) * 100 * FOOT
  u.navigator.observed = null
  u.away = null
  u.navigator.active = u.navigator.start = null
  guide.adopt(u.navigator, plan)
  const first = u.navigator.legs.find((l) => l.place)
  if (first) guide.direct(u.navigator, first.key, here(u))
  u.source = 'gps'
}
// height is the altitude it wants now: the one it came at, until a three degree path comes down to the final fix's two miles short of it. Never under what clears the ground.
export function height(u: Unit, r: Rescue): number {
  const n = u.navigator, i = n.legs.findIndex((l) => l.key === r.fix)
  const low = Math.max(n.legs[i]?.chosen?.altitude ?? r.goal!.end.place.altitude + 1700 * FOOT, r.goal!.floor)
  if (r.level > low && (guide.remaining(n, here(u), i) ?? 0) < (r.level - low) / Math.tan(3 * D) + 2 * MILE) r.level = low
  return Math.max(low, r.level)
}

const minutes = (seconds: number) => Math.max(1, Math.round(seconds / 60))
// ahead is how far the runway still is along the path: nothing once its start is behind, however far the aircraft rolls on.
function ahead(u: Unit): number | null {
  const n = u.navigator, i = n.legs.findIndex((l) => l.role === 'missed')
  if (i < 0) return null
  return n.active === n.legs[i].key && guide.read(n, here(u))?.from ? 0 : guide.remaining(n, here(u), i)
}
// left is how long there is to go to it.
export function left(u: Unit): number | null {
  const away = ahead(u)
  return away === null ? null : away / Math.max(u.flight.speed, 60 * KNOT)
}
function transmit(u: Unit, r: Rescue): void {
  const g = r.goal
  if (!g || u.time - r.called < 90) return
  r.called = u.time
  const from = geodesic(g.airport.place, u.flight.place), points = ['north', 'northeast', 'east', 'southeast', 'south', 'southwest', 'west', 'northwest']
  const miles = Math.max(1, Math.round(from.distance / MILE)), called = spelled(u.name), runway = strip(g.end.name)
  const where = `${counted(miles)} mile${miles === 1 ? '' : 's'} ${points[Math.round((from.bearing / (2 * Math.PI)) * 8) % 8]} of ${place(g.airport)}`
  const time = left(u)
  if (r.phase === 'stopped') say(u, `${called}, emergency autoland, stopped on runway ${runway}, ${place(g.airport)}`)
  else say(u, `Mayday, mayday, mayday. ${called}, pilot incapacitation, ${where}, landing runway ${runway}${time === null ? '' : ` in ${counted(minutes(time))} minute${minutes(time) === 1 ? '' : 's'}`}`)
}

export function step(u: Unit, w: World, dt: number): void {
  const r = u.rescue
  if (!r) return
  const f = u.flight, d = u.director, age = u.time - r.since
  if (r.phase === 'over') {
    if (age > 60) u.rescue = null
    return
  }
  if (r.phase === 'warning') {
    if (r.voices < 3 && age >= r.voices * 3.3) {
      say(u, 'Emergency autoland activating')
      r.voices++
    }
    if (age >= WARNING) enter(u, r, 'choosing')
    return
  }
  if (r.phase === 'choosing') {
    if (age < CHOOSING) return
    r.goal = choose(u, w)
    if (!r.goal) { // nowhere to go yet: it holds what it has and looks again
      r.since = u.time
      return
    }
    load(u, r, r.goal, w)
    const tower = r.goal.airport.frequencies.find((x) => x.use === 'TOWER') ?? r.goal.airport.frequencies.find((x) => x.use === 'CTAF')
    radios.distress(u.radio, tower ? Math.round(tower.value * 1e6) : null)
    enter(u, r, 'flying')
  }
  const n = u.navigator
  if (!r.trail.length || u.time - r.marked > 10) { r.trail.push({ ...f.place }); r.marked = u.time }
  transmit(u, r)
  const end = final(u)
  const above = end ? u.altitude - end.elevation : Infinity
  if (r.phase === 'flying') {
    d.on = d.autopilot = d.damper = true
    const s = sense(u), leg = n.legs.find((l) => l.key === n.active), i = n.legs.findIndex((l) => l.key === r.fix)
    const waiting = i < 0 || n.legs.findIndex((l) => l.key === n.active) <= i + 1 // the final fix or its hold is still ahead
    if (waiting) {
      const wanted = height(u, r)
      if (!(COURSE.has(d.lateral) || d.waiting) || d.approach) autopilot.press(d, 'NAV', s)
      if (u.chosen.altitude === null || Math.abs(u.chosen.altitude - wanted) > 30 * FOOT) u.chosen = { ...u.chosen, altitude: wanted, near: Infinity }
      const off = wanted - u.altitude
      if (Math.abs(off) > 60 * FOOT) {
        if (off > 0) {
          if (d.vertical !== 'FLC' && d.vertical !== 'ALTS') autopilot.press(d, 'FLC', s)
          if (d.vertical === 'FLC') d.airspeed = 100 * KNOT
        } else if (d.vertical !== 'ALTS') {
          if (d.vertical !== 'VS') autopilot.press(d, 'VS', s)
          d.climb = -clamp(f.speed * Math.tan(3.2 * D), 300 * MINUTE, 1000 * MINUTE)
        }
      } else if (d.vertical !== 'ALT' && d.vertical !== 'ALTS') autopilot.press(d, 'ALT', s)
    }
    if (leg?.path === 'HM') { // it leaves the hold once it is on it, at its height and its speed
      const steady = Math.abs(s.path?.across ?? Infinity) < 0.1 * MILE && Math.abs(u.altitude - height(u, r)) < 100 * FOOT && Math.abs(f.airspeed - APPROACH) < 8 * KNOT
      r.settled = steady ? r.settled + dt : 0
      if (r.settled > 5) { // on its first time round too
        n.suspended = false
        n.released = true
      }
    }
    if (!waiting && !d.approach) autopilot.press(d, 'APR', s)
    if (end && above < 500 * FOOT && !waiting) enter(u, r, 'landing')
  } else if (r.phase === 'landing') {
    if ((f.height ?? above) < 50 * FOOT) r.flare = true
    if (f.grounded) enter(u, r, 'rolling')
  }
  else if (r.phase === 'rolling' && f.speed < 0.3) {
    enter(u, r, 'stopped')
    r.called = -Infinity
    d.on = d.autopilot = d.damper = false
  }
}
const COURSE = new Set<autopilot.Lateral>(['GPS', 'VOR', 'LOC', 'BC', 'VAPP'])

// Command is what Safe Return asks of the controls beyond the flight director's own pitch and bank.
export interface Command { whole: boolean; pitch: number | null; bank: number | null; yaw: number | null; speed: number | null; flap: 0 | 0.5 | 1; brake: number | null; stop: boolean }
const over = (e: Final, place: Place) => { // where the aircraft is by the runway: how far short of its threshold, and right of its middle
  const g = geodesic(e.place, place), a = signed(g.bearing - e.bearing)
  return { along: g.distance * Math.cos(a), across: g.distance * Math.sin(a) }
}
export function command(u: Unit): Command | null {
  const r = u.rescue, f = u.flight
  if (!r || r.phase === 'over' || r.phase === 'warning') return null
  const base: Command = { whole: true, pitch: null, bank: null, yaw: null, speed: CRUISE, flap: 0, brake: 0, stop: false }
  if (r.phase === 'choosing') return base
  const n = u.navigator, i = n.legs.findIndex((l) => l.key === r.fix), away = i < 0 ? 0 : (guide.remaining(n, here(u), i) ?? 0), end = final(u)
  if (r.phase === 'flying') {
    const near = away < 10 * MILE
    if (!near) return base
    const slow = f.airspeed < u.profile.flaps[0] * KNOT * 0.9
    return { ...base, speed: APPROACH, flap: slow ? 0.5 : 0 }
  }
  if (r.phase === 'stopped') return { ...base, speed: null, flap: 0, brake: 1, stop: true, yaw: 0, pitch: 0, bank: 0 }
  if (!end) return base
  const at = over(end, f.place), high = Math.max(0, f.height ?? u.altitude - end.elevation)
  // the course from 500 ft: to the runway's far end, met with the middle some way before it
  const lead = Math.max(400, r.goal!.runway.length * 0.6 - at.along)
  const aim = signed(end.bearing - Math.atan2(at.across, lead) - f.track)
  if (r.phase === 'rolling') {
    const steer = clamp(3 * signed(end.bearing - Math.atan2(at.across, 150) - f.heading) - 1.2 * u.servo.rate.heading, -0.7, 0.7)
    return { ...base, speed: null, flap: 1, pitch: 0, bank: 0, yaw: steer, brake: f.speed > 2 ? 0.6 : 1 }
  }
  const bank = clamp(1.3 * aim, -12 * D, 12 * D) * (high < 15 * FOOT ? 0.5 : 1)
  if (!r.flare) return { ...base, bank, speed: high > 300 * FOOT ? APPROACH - 5 * KNOT : FINAL, flap: 1 }
  // the flare: the sink eases with the height left
  const sink = -clamp(high / 5, 0.35, 2.5)
  const pitch = clamp(f.pitch + (1.6 * (sink - f.climb)) / Math.max(f.true, 25), -8 * D, 10 * D)
  return { ...base, bank, pitch, speed: high > 25 * FOOT ? FINAL - 8 * KNOT : null, flap: 1 }
}

// ---- what those aboard are told ----

export interface Told { banner: string; under: string; lateral: string; side: 'left' | 'right' | null; vertical: string; way: 'up' | 'down' | null; foot: string; remaining: number | null; fuel: number | null }
// told is the words on the flight display and the map while it flies.
export function told(u: Unit): Told | null {
  const r = u.rescue
  if (!r || r.phase === 'over' || r.phase === 'warning') return null
  const g = r.goal, n = u.navigator, f = u.flight, time = left(u), s = g ? guide.read(n, here(u)) : null
  const out: Told = { banner: 'EMERGENCY AUTOLAND ACTIVE', under: 'Selecting Airport', lateral: '', side: null, vertical: '', way: null, foot: 'Selecting Airport', remaining: null, fuel: f.engine.flow > 0 ? (f.supplies.fuel[0] + f.supplies.fuel[1]) / f.engine.flow : null }
  if (!g) return out
  out.remaining = ahead(u)
  const speaking = u.time - r.called < 12
  out.under = r.phase === 'stopped' ? 'LANDED' : speaking ? 'Informing Air Traffic Control' : time === null ? '' : time < 60 ? 'LANDING IN LESS THAN 1 MINUTE' : `LANDING IN ${minutes(time)} MINUTE${minutes(time) === 1 ? '' : 'S'}`
  out.foot = `Enroute to ${g.airport.identifier} – ${g.airport.city || g.airport.name}`
  const turning = Math.abs(f.roll) > 8 * D
  if (r.phase === 'landing') out.lateral = 'Aligning with Runway'
  else if (r.phase === 'rolling') out.lateral = 'Stopping on Runway'
  else if (r.phase === 'flying') {
    if (turning) [out.lateral, out.side] = f.roll > 0 ? ['Turning Right', 'right'] : ['Turning Left', 'left']
    else if (s) {
      const next = n.legs[n.legs.findIndex((l) => l.key === n.active) + 1]?.place, turn = next && s.leg.place ? signed(geodesic(s.leg.place, next).bearing - s.course) : 0, soon = s.time === null ? null : minutes(s.time)
      if (Math.abs(turn) > 10 * D && soon !== null) {
        out.side = turn > 0 ? 'right' : 'left'
        out.lateral = `Turning ${turn > 0 ? 'Right' : 'Left'} in ${soon} Minute${soon === 1 ? '' : 's'}`
      } else out.lateral = 'Flying Straight'
    }
    if (f.climb < -200 * MINUTE) [out.vertical, out.way] = ['Descending', 'down']
    else if (f.climb > 200 * MINUTE) [out.vertical, out.way] = ['Climbing', 'up']
    else out.vertical = 'Maintaining Altitude'
  }
  return out
}
// pictures are the pages shown between the maps, each for eight seconds, as the flight goes on.
export function picture(u: Unit): string | null {
  const r = u.rescue
  if (!r || r.phase === 'warning') return null
  if (r.phase === 'over') return 'SAFE RETURN EMERGENCY AUTOLAND DEACTIVATED. PRESS BUTTON TO REACTIVATE IF NEEDED.'
  const age = u.time - r.began - WARNING, time = left(u)
  if (r.phase === 'stopped') return Math.floor(age / 8) % 2 ? 'DEACTIVATE SYSTEM BY PRESSING RED "A/P DISC" THEN RELEASE BRAKES BY PRESSING THE GREEN "BRAKE RESET" BUTTON' : 'WAIT FOR THE AIRPLANE AND PROPELLER TO COME TO A COMPLETE STOP BEFORE EXITING'
  if (r.phase === 'rolling' || r.phase === 'landing') return null
  const opening = ['SAFE RETURN EMERGENCY AUTOLAND ACTIVATED', 'YOUR AIRPLANE WILL NOW NAVIGATE TO AND LAND AT THE SAFEST NEARBY AIRPORT', 'DO NOT TOUCH CONTROLS', 'AUTOLAND HAS CONTACTED AIR TRAFFIC CONTROL', 'ENSURE SEATBELTS ARE TIGHT. STOW LOOSE ARTICLES']
  if (age < opening.length * 8) return opening[Math.floor(age / 8)]
  if (time !== null && time < 240 && time > 220) return 'APPROACHING DESTINATION AIRPORT'
  return Math.floor(age / 8) % 6 === 5 ? opening[[2, 4][Math.floor(age / 48) % 2]] : null // now and then, between maps
}
