// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// SurfaceWatch: which runway the aircraft is on, or coming to, and a call when it
// takes off from or lands on no runway at all, one too short for it, or another
// than was entered (190-02955-03 Rev A, section 8.3, pages 558 to 564). The fit has
// no taxiway charts, so it tells of runways alone, as the guide says it does then.
// The guide leaves out when each phase begins; those figures are ours.

import { geodesic, type Place } from '../earth'
import type { Airport } from '../garmin/database'
import { signed } from '../garmin/path'
import { D, decimals, FOOT, MILE } from './paint'

export interface Move {
  place: Place
  heading: number
  track: number
  roll: number
  speed: number // over the ground
  climb: number
  height: number | null // m over the ground
  grounded: boolean
  power: number // share of the most
}
// Way is a runway taken from one of its ends, and where the aircraft is by it.
export interface Way {
  airport: string
  name: string
  other: string // its other end's
  bearing: number
  altitude: number // of that end
  length: number // m of pavement
  width: number
  displaced: number // m of it before the threshold
  before: number // m short of the pavement's end, below 0 past it
  aside: number // m from its middle line, right of it positive
}
export interface Entered { airport: string; runway: string }
export interface Asked { // what the pilot has entered, and what the aircraft needs, m
  takeoff: Entered | null
  landing: Entered | null
  destination: string | null
  roll: (w: Way) => number
  stop: (w: Way) => number
}
export interface Call { words: 'TWY TAKEOFF' | 'TWY LANDING' | 'RWY TOO SHORT' | 'CHECK RUNWAY'; spoken: string; level: 'warning' | 'caution' }
export interface Surface {
  phase: 'ground' | 'takeoff' | 'air' | 'final'
  short: boolean | null // too little runway was left as the take-off began, or null till it is lined up
  call: Call | null
  said: string[] // the calls of this phase already spoken
  box: string[] // what the box beside the rose reads, from the top
}
export const nowhere = (): Surface => ({ phase: 'ground', short: null, call: null, said: [], box: [] })

const TWY = (words: 'TWY TAKEOFF' | 'TWY LANDING'): Call => ({ words, spoken: 'Taxiway', level: 'warning' })
const SHORT: Call = { words: 'RWY TOO SHORT', spoken: 'Runway too short', level: 'warning' }
const CHECK: Call = { words: 'CHECK RUNWAY', spoken: 'Check runway', level: 'caution' }

const PUSHED = 0.7 // of full power: the lever is forward for a take-off
const ROLLING = 2.5 // m/s, so that a run-up against the brakes is none
const FAST = 15 // m/s: power put on faster than this goes round again, and needs less runway than a start from rest
const SQUARE = 20 * D // within this of a runway's bearing the aircraft is lined up with it
const FINAL = 2.5 * MILE, HIGH = 1500 * FOOT, SPREAD = 3 * D, ALONG = 15 * D // the last of an approach
const DOWN = 250 * FOOT, NEAR = MILE // where one with no runway ahead is coming down on something else
const AHEAD = 600 // m a runway being taxied to is told of from

// ways is every runway of some airports, each way along it.
export const ways = (airports: readonly Airport[], here: Place): Way[] =>
  airports.flatMap((a) => a.runways.flatMap((r) => r.ends.map((e, i) => {
    const g = geodesic(e.place, here), off = g.bearing - e.bearing
    return { airport: a.identifier, name: e.name, other: r.ends[1 - i].name, bearing: e.bearing, altitude: e.place.altitude, length: r.length, width: r.width, displaced: e.displaced, before: -g.distance * Math.cos(off), aside: g.distance * Math.sin(off) }
  })))

const over = (w: Way): boolean => w.before <= 30 && w.before >= -w.length - 30 && Math.abs(w.aside) <= w.width / 2 + 5
const left = (w: Way): number => Math.max(0, w.length + Math.min(0, w.before))
const both = (w: Way): string => `RWY ${[w.name, w.other].sort().join('/')}`
const feet = (m: number): string => `${Math.max(0, Math.round(m / FOOT / 100) * 100)}FT`
const other = (w: Way, entered: Entered | null): boolean => !!entered && entered.airport === w.airport && entered.runway !== w.name

// reach is how far ahead an aircraft on the ground meets a runway it is taxiing toward, or null.
export function reach(w: Way, heading: number): number | null {
  const off = signed(heading - w.bearing), across = Math.sin(off), away = Math.abs(w.aside) - w.width / 2
  if (away <= 0 || across * w.aside >= 0) return null
  const d = away / Math.abs(across), at = -w.before + d * Math.cos(off)
  return d <= AHEAD && at >= 0 && at <= w.length ? d : null
}

// step is what the watch makes of the aircraft now, after what it made of it last.
export function step(was: Surface, m: Move, all: readonly Way[], asked: Asked): Surface {
  const now: Surface = { phase: 'ground', short: null, call: null, said: [], box: [] }
  if (m.grounded) {
    const under = all.filter(over), on = under.find((w) => Math.abs(signed(m.heading - w.bearing)) < SQUARE) ?? null
    if (m.power > (was.phase === 'takeoff' ? PUSHED - 0.2 : PUSHED) && m.speed > ROLLING) {
      now.phase = 'takeoff'
      now.short = (was.phase === 'takeoff' ? was.short : null) ?? (on ? m.speed < FAST && left(on) < asked.roll(on) : null)
      now.call = !on ? TWY('TWY TAKEOFF') : now.short ? SHORT : other(on, asked.takeoff) ? CHECK : null
    }
    const next = all.map((w) => ({ w, d: reach(w, m.heading) })).filter((x) => x.d !== null).sort((a, b) => a.d! - b.d!)[0]
    now.box = on ? ['ON', `RWY ${on.name}`, `${feet(left(on))} RMNG`] : under.length ? ['CROSSING', both(under[0])] : next ? ['APPROACHING', both(next.w), `${Math.round(next.d! / FOOT / 10) * 10}FT`] : []
  } else {
    now.phase = 'air'
    const low = m.height !== null && m.height < HIGH && m.climb < 2.5
    const lined = all.filter((w) => w.before < FINAL && w.before > -w.length && Math.abs(w.aside) < w.width / 2 + 15 + Math.max(0, w.before) * Math.tan(SPREAD) && Math.abs(signed(m.track - w.bearing)) < ALONG)
    const to = low ? (lined.sort((a, b) => Math.abs(a.aside) - Math.abs(b.aside))[0] ?? null) : null
    if (to) {
      now.phase = 'final'
      const room = to.length - to.displaced
      now.call = room < asked.stop(to) ? SHORT : other(to, asked.landing) ? CHECK : null
      now.box = [to.airport, 'APPROACHING', `RWY ${to.name}`, now.call === SHORT ? `RMNG ${feet(room)}` : to.before > 0 ? `${decimals(to.before / MILE, 1)}NM` : `RMNG ${feet(left(to))}`]
    } else {
      const beside = (w: Way) => Math.hypot(Math.max(0, w.before, -w.before - w.length), w.aside)
      const field = all.filter((w) => beside(w) < NEAR).sort((a, b) => beside(a) - beside(b))[0]
      // coming down beside the runways, wings level, and at a flying speed: under its parachute an aircraft goes with the wind
      if (field && m.height !== null && m.height < DOWN && m.climb < -1 && Math.abs(m.roll) < 10 * D && m.speed > 15) {
        now.phase = 'final'
        now.call = TWY('TWY LANDING')
        now.box = [field.airport, 'APPROACHING TWY']
      } else if (asked.destination && all.some((w) => w.airport === asked.destination)) now.box = ['AIRBORNE TO', asked.destination]
    }
  }
  if (now.phase === was.phase) now.said = was.said
  return now
}
// spoken is the call to say aloud now, once in each phase.
export function spoken(s: Surface): string | null {
  if (!s.call || s.said.includes(s.call.words)) return null
  s.said = [...s.said, s.call.words]
  return s.call.spoken
}
