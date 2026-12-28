// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The path over the ground that a flight plan's legs make: each leg's own
// line or arc, the turns that begin ahead of a fix, and the turns that regain
// a course after one flown over. The map draws it and the guidance follows it.
// A leg that ends at an altitude is drawn as long as the climb is expected to
// take; the guidance ends it by the altitude itself.

import { geodesic, type Place } from '../earth'
import { at, begin, between, clip, corner, curve, finish, into, join, length, near, out, signed, straight, turned, type Arc, type Piece, type Side, type State } from './path'
import type { Leg } from './plan'

const GRAVITY = 9.80665
const MILE = 1852
const NEAR = 5 // m: two places are one

export interface Performance {
  speed: number // over the ground, m/s
  bank: number // the most a turn is planned at
  rate: number // the fastest a turn is planned at, rad/s
  climb: number // m/s
}
// radius is a turn's at a speed: by the bank, or by the rate where that is gentler.
export const radius = (p: Performance) => {
  const speed = Math.max(p.speed, 15)
  return Math.max((speed * speed) / (GRAVITY * Math.tan(p.bank)), speed / p.rate)
}

export type End = 'fix' | 'altitude' | 'distance' | 'range' | 'radial' | 'course' | 'hold' | 'manual'
export interface Stretch {
  leg: Leg
  pieces: Piece[]
  own: Piece | null // the leg's own line or arc, whole: what the course pointer shows and the deviation is from
  end: End
  heading: boolean // flown by heading, so the ground path is only where still air would take it
  entry: 'direct' | 'parallel' | 'teardrop' | null
  round: Piece[] // a hold's circuit or an orbit's, flown until it is ended
  altitude: number // expected at its end
}

// OPEN is how far a leg that only the pilot ends is drawn.
export const OPEN = 10 * MILE
const MINUTE = 60
const HIGH = 14000 * 0.3048 // above it a hold's leg is a minute and a half

// sector is how a hold is entered, by the course flown to its fix (the FAA's three sectors: 70, 110 and 180 degrees).
export function sector(course: number, inbound: number, turn: Side): 'direct' | 'parallel' | 'teardrop' {
  const off = ((turn === 'left' ? -1 : 1) * signed(course - inbound - Math.PI) * 180) / Math.PI
  return off > -70 && off <= 0 ? 'teardrop' : off > 0 && off <= 110 ? 'parallel' : 'direct'
}

// meet is how far along a line something first happens: value crosses nought between nothing and most, looked for in steps.
function meet(line: Piece, most: number, value: (place: Place, course: number) => number): number | null {
  const steps = 60
  let low = 0, from = value(begin(line).place, begin(line).course)
  for (let k = 1; k <= steps; k++) {
    let high = (most * k) / steps
    const state = at(line, high), to = value(state.place, state.course)
    if (from !== to && from <= 0 !== to <= 0 && Math.abs(from - to) < Math.PI * 1e7) {
      const sign = from <= 0
      for (let i = 0; i < 40; i++) {
        const middle = (low + high) / 2, m = at(line, middle)
        if (value(m.place, m.course) <= 0 === sign) low = middle
        else high = middle
      }
      return (low + high) / 2
    }
    low = high
    from = to
  }
  return null
}

// circuit is a hold's racetrack from its fix back to it.
function circuit(fix: Place, inbound: number, turn: Side, run: number, r: number): Piece[] {
  const half = (turn === 'left' ? -1 : 1) * Math.PI
  const first = curve({ place: fix, course: inbound }, half, r)
  const away = out(finish(first).place, finish(first).course, run)
  const second = curve(finish(away), half, r)
  return [first, away, second, between(finish(second).place, fix)]
}

// enter is the way into a hold from a course over its fix, as far as the fix again.
function enter(from: State, fix: Place, inbound: number, turn: Side, run: number, r: number): { entry: Stretch['entry']; pieces: Piece[] } {
  const entry = sector(from.course, inbound, turn), side = turn === 'left' ? -1 : 1
  const outbound = inbound + Math.PI
  const home = into(fix, inbound, 1e5)
  // a run out too short to come back onto the inbound course before the fix is made longer
  for (let long = run; ; long += Math.max(run / 2, r)) {
    const pieces: Piece[] = []
    if (entry === 'direct') pieces.push(curve(from, side * turned(side * (outbound - from.course)), r))
    else {
      const toward = entry === 'teardrop' ? outbound - (side * Math.PI) / 6 : outbound
      const sweep = signed(toward - from.course)
      if (Math.abs(sweep) > 0.001) pieces.push(curve(from, sweep, r))
    }
    const state = pieces.length ? finish(pieces[0]) : from
    const away = out(state.place, state.course, long)
    const back = join(finish(away), home, r, entry === 'parallel' ? (turn === 'left' ? 'right' : 'left') : turn)
    if (back.along < 0 || long > 20 * r + run) return { entry, pieces: [...pieces, away, ...back.pieces, { ...home, start: Math.min(back.along, 0) }] }
  }
}

export interface Start {
  index: number // the leg it is on its way to
  state: State // where it was when that began
  course?: number // the course to it, where one was chosen; else straight there
  vectors?: boolean // vectors to final: the leg's own course carried back as far as need be
}

// trace is the path of a whole plan. The legs before a start are traced as planned, and the one it names from where it began.
export function trace(legs: readonly Leg[], performance: Performance, start: Start | null = null, altitude = 0): Stretch[] {
  const r = radius(performance)
  const result: Stretch[] = []
  let state: State | null = null // where the path has got to
  let fix: Place | null = null // the last fix it ended at, if it is there
  let over = false // that fix is flown over
  let height = altitude

  legs.forEach((leg, i) => {
    const previous = result[i - 1]
    const pieces: Piece[] = []
    let own: Piece | null = null, heading = false, entry: Stretch['entry'] = null, round: Piece[] = []
    let end = 'fix' as End
    const from = start?.index === i ? start : null
    if (from) {
      state = from.state
      fix = null
      over = true
    }
    const target = leg.place ?? null
    const last: Place | null = fix
    const there = () => state as State
    const heads = (toward: number): State => ({ place: there().place, course: Number.isNaN(there().course) ? toward : there().course })

    // lead cuts the corner at the fix between the path so far and a piece that leaves it, or answers false where the fix is flown over.
    const lead = (piece: Piece): Piece | false => {
      const tail = previous?.pieces[previous.pieces.length - 1]
      if (over || !fix || !tail || geodesic(begin(piece).place, fix).distance > NEAR) return false
      const c = corner(tail, piece, r, length(tail) * 0.999, length(piece) * 0.999)
      if (!c) return false
      const half = c.arc.sweep / 2
      previous.pieces[previous.pieces.length - 1] = clip(tail, 0, c.before)
      previous.pieces.push({ ...c.arc, sweep: half })
      pieces.push({ ...c.arc, start: turned(c.arc.start + half), sweep: half })
      return clip(piece, c.after, 0)
    }
    // onto takes the path to a line and along it to its end.
    const onto = (line: Piece & { kind: 'line' }) => {
      own = line
      if (!state) {
        pieces.push(line)
        return
      }
      const cut = lead(line)
      if (cut) {
        pieces.push(cut)
        return
      }
      const now = heads(near(line, state.place).course)
      const joined = join(now, line, r, leg.turn ?? null)
      if (joined.along <= line.end) pieces.push(...joined.pieces, { ...line, start: joined.along })
      else pieces.push(...straight(now, finish(line).place, r, leg.turn ?? null)) // no room to settle on the course: straight to its end
    }
    // away is a course or heading flown from wherever the path has got to, or from the leg's own fix.
    const away = (long: number): Piece & { kind: 'line' } => {
      const course = leg.course ?? 0
      if (target) {
        const line = out(target, course, long)
        onto(line)
        return line
      }
      const now = heads(course), sweep = signed(course - now.course)
      const side = leg.turn === 'left' && sweep > 0 ? sweep - 2 * Math.PI : leg.turn === 'right' && sweep < 0 ? sweep + 2 * Math.PI : sweep
      let place = now.place
      if (Math.abs(side) > 0.001) {
        const arc = curve(now, side, r)
        pieces.push(arc)
        place = finish(arc).place
      }
      const line = out(place, course, long)
      own = line
      pieces.push(line)
      return line
    }
    // stop ends the last piece, the line just laid, where it should.
    const stop = (line: Piece & { kind: 'line' }, s: number) => {
      const tail = pieces[pieces.length - 1]
      if (tail.kind === 'line') pieces[pieces.length - 1] = { ...tail, end: Math.max(tail.start + 1, line.start + s) }
      own = { ...line, end: line.start + s }
    }

    if (from && target && leg.path !== 'IF') {
      // on its way to this leg's fix from somewhere other than the leg before
      if (from.vectors) {
        const line = into(target, leg.course ?? near(between(last ?? from.state.place, target), target).course, 60 * MILE)
        own = line
        pieces.push(line)
      } else if (from.course !== undefined) onto(into(target, from.course, Math.max(geodesic(from.state.place, target).distance, 1)))
      else {
        own = between(from.state.place, target)
        pieces.push(...straight(from.state, target, r))
      }
      if (leg.path[0] === 'H') hold(target)
    } else
      switch (leg.path) {
        case 'IF':
          if (state && target && geodesic(state.place, target).distance > NEAR) onto(between(last ?? there().place, target)) // a gap in the plan is flown as a track
          break
        case 'TF':
          if (last && target) onto(between(last, target))
          else if (state && target) onto(between(there().place, target))
          break
        case 'DF':
          if (state && target) {
            const run = straight(heads(geodesic(there().place, target).bearing), target, r, leg.turn ?? null)
            pieces.push(...run)
            own = run[run.length - 1] ?? null
          }
          break
        case 'CF':
          if (target) onto(into(target, leg.course ?? 0, Math.max(leg.distance ?? 0, state ? geodesic(there().place, target).distance * 1.5 : 0, 1)))
          break
        case 'RF':
        case 'AF': {
          if (!leg.centre || !target) break
          const side = leg.turn === 'left' ? -1 : 1
          const size = leg.radius ?? leg.distance ?? geodesic(leg.centre, target).distance
          const first = last ? geodesic(leg.centre, last).bearing : (leg.radial ?? 0)
          const sweep = turned(side * (geodesic(leg.centre, target).bearing - first))
          const whole = !!last && geodesic(last, target).distance < NEAR // from a fix back to itself is once round
          const arc: Arc = { kind: 'arc', centre: leg.centre, radius: size, start: first, sweep: side * (whole ? 2 * Math.PI : sweep) }
          own = arc
          if (whole) round = [arc]
          pieces.push(lead(arc) || arc)
          break
        }
        case 'FA':
        case 'CA':
        case 'VA': {
          end = 'altitude'
          const up = Math.max(0, (leg.limit?.altitude ?? height) - height)
          away(Math.max(MILE / 2, (up / Math.max(performance.climb, 0.5)) * Math.max(performance.speed, 15)))
          break
        }
        case 'FC':
          end = 'distance'
          away(leg.distance ?? MILE)
          break
        case 'FD':
        case 'CD':
        case 'VD': {
          end = 'range'
          const line = away(100 * MILE), centre = leg.centre
          stop(line, (centre && meet(line, 100 * MILE, (p) => geodesic(centre, p).distance - (leg.distance ?? 0))) ?? OPEN)
          break
        }
        case 'CR':
        case 'VR': {
          end = 'radial'
          const line = away(100 * MILE), centre = leg.centre
          stop(line, (centre && meet(line, 100 * MILE, (p) => { const off = signed(geodesic(centre, p).bearing - (leg.radial ?? 0)); return Math.abs(off) > Math.PI / 2 ? Math.PI * 1e8 * Math.sign(off) : off })) ?? OPEN)
          break
        }
        case 'CI':
        case 'VI': {
          end = 'course'
          const line = away(100 * MILE), next = legs[i + 1]
          const other = next && aim(next)
          const s = other ? meet(line, 100 * MILE, (p) => near(other, p).across) : null
          stop(line, s ?? OPEN)
          if (s !== null) {
            const tail = finish(pieces[pieces.length - 1])
            state = tail
          }
          break
        }
        case 'FM':
        case 'VM':
          end = 'manual'
          away(OPEN)
          break
        case 'PI': {
          if (!target) break
          end = 'course'
          // out from the fix, 45 degrees off for a minute, and round the other way until it meets the course back in
          const minute = Math.max(performance.speed, 15) * MINUTE, side = leg.turn === 'left' ? -1 : 1
          const most = (leg.distance ?? OPEN) * 0.9 - minute * Math.SQRT1_2 - 2 * r
          onto(out(target, leg.course ?? 0, Math.max(MILE, Math.min(2 * minute, most))))
          const barb = curve(finish(pieces[pieces.length - 1]), (side * Math.PI) / 4, r)
          const run = out(finish(barb).place, finish(barb).course, minute)
          pieces.push(barb, run, curve(finish(run), -side * Math.PI, r))
          break
        }
        case 'HA':
        case 'HF':
        case 'HM':
          if (target) hold(target)
          break
      }

    function hold(target: Place) {
      end = leg.path === 'HA' ? 'altitude' : leg.path === 'HF' ? 'fix' : 'hold'
      const inbound = leg.course ?? 0, turn = leg.turn ?? 'right'
      const run = leg.distance ?? (leg.time ?? (height > HIGH ? 1.5 * MINUTE : MINUTE)) * Math.max(performance.speed, 15)
      // to its fix first, if the path is not there
      if (state && geodesic(state.place, target).distance > NEAR && !pieces.length) pieces.push(...straight(heads(geodesic(state.place, target).bearing), target, r))
      const arriving = pieces.length ? finish(pieces[pieces.length - 1]) : heads(inbound)
      const way = enter({ place: target, course: arriving.course }, target, inbound, turn, run, r)
      entry = way.entry
      pieces.push(...way.pieces)
      round = circuit(target, inbound, turn, run, r)
      own = into(target, inbound, run)
    }

    if (leg.path[0] === 'V') heading = true
    if (pieces.length) state = finish(pieces[pieces.length - 1])
    else if (target) state = { place: target, course: NaN }
    // a fix is the end of the path only where the leg ends at one, and what follows a corner is cut from here on
    fix = target && end === 'fix' ? target : end === 'hold' || leg.path === 'HA' ? target : end === 'course' && state ? there().place : null
    over = !!leg.overfly || leg.path[0] === 'H' || (end !== 'fix' && end !== 'course') || leg.path === 'PI'
    if (leg.limit && leg.limit.rule !== 'below') height = Math.max(end === 'altitude' ? leg.limit.altitude : 0, leg.limit.rule === 'above' ? Math.max(height, leg.limit.altitude) : leg.limit.altitude)
    result.push({ leg, pieces, own, end, heading, entry, round, altitude: height })
  })
  return result
}

// aim is the line or arc a leg settles on, before anything is known of how it is reached: what a leg that ends by meeting it looks for.
export function aim(leg: Leg): Piece | null {
  if ((leg.path === 'CF' || leg.path === 'HF' || leg.path === 'HM' || leg.path === 'HA') && leg.place && leg.course !== undefined) return into(leg.place, leg.course, 100 * MILE)
  if ((leg.path === 'FA' || leg.path === 'FC' || leg.path === 'FD' || leg.path === 'FM') && leg.place && leg.course !== undefined) return out(leg.place, leg.course, 100 * MILE)
  if ((leg.path === 'AF' || leg.path === 'RF') && leg.centre && leg.place) {
    const side = leg.turn === 'left' ? -1 : 1, first = leg.radial ?? geodesic(leg.centre, leg.place).bearing - side
    return { kind: 'arc', centre: leg.centre, radius: leg.radius ?? leg.distance ?? geodesic(leg.centre, leg.place).distance, start: first, sweep: side * turned(side * (geodesic(leg.centre, leg.place).bearing - first)) }
  }
  return null
}
