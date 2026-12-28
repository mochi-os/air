// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The flight director and autopilot of the Perspective Touch+: which modes are
// active and armed, what each key and knob does to them, and the pitch and bank
// they ask for. Modes, references, limits and what changes them by itself are
// the pilot's guide's (190-02955-03 Rev A, pages 535 to 572); how fast each
// closes on its reference is in no guide, and is set here to be steady in the
// game's own flight model. Design: claude/plans/air-sr22.md.

import { signed } from '../garmin/path'

const D = Math.PI / 180
const FOOT = 0.3048
const KNOT = 1852 / 3600
const MINUTE = FOOT / 60 // ft/min
const GRAVITY = 9.80665

export type Lateral = 'ROL' | 'HDG' | 'GPS' | 'VOR' | 'LOC' | 'BC' | 'VAPP' | 'TO' | 'GA' | 'LVL'
export type Vertical = 'PIT' | 'ALT' | 'ALTS' | 'ALTV' | 'VS' | 'FLC' | 'PATH' | 'GP' | 'GS' | 'TO' | 'GA' | 'LVL'
export type Source = 'GPS' | 'VOR' | 'LOC' | 'BC'
export type Key = 'AP' | 'FD' | 'HDG' | 'NAV' | 'APR' | 'LVL' | 'ALT' | 'VS' | 'FLC' | 'VNV'

// Sense is what the director is told each step. Every bearing is measured from the same north.
export interface Sense {
  grounded: boolean
  stalling: boolean // the stall warning sounds
  pitch: number
  roll: number
  heading: number
  track: number
  airspeed: number
  quickening: number // m/s², of the airspeed
  true: number
  speed: number // over the ground
  altitude: number // as the altimeter reads
  climb: number
  chosen: { heading: number; altitude: number | null }
  source: Source
  path: { course: number; across: number; curve: number; scale: number } | null // the navigation source's: right of it positive, null without a signal
  glide: { kind: 'GP' | 'GS'; deviation: number; climb: number } | null // the approach's path down, once it may be captured
  descent: { altitude: number; deviation: number; climb: number } | null // the plan's path down, while nothing holds it off
  protect: { slow: number; fast: number } // the airspeeds it guards
  change: readonly [number, number] // the airspeeds flight level change takes
}
export interface Director {
  on: boolean
  autopilot: boolean
  damper: boolean
  lateral: Lateral
  waiting: 'GPS' | 'VOR' | 'LOC' | 'BC' | 'VAPP' | null // the lateral mode armed
  vertical: Vertical
  approach: boolean // the APR key's: the path down is armed with the course
  profile: boolean // the VNV key's
  roll: number // each mode's reference
  pitch: number
  altitude: number
  climb: number
  airspeed: number
  sweep: number // how far round the heading has still to turn, the way the knob was
  heading: number // at the last step
  capture: number // the climb rate an altitude's capture began with
  hold: { time: number; far: boolean } | null // V PATH left by hand: when, and whether it has been far enough off to be taken again
  slope: number // the climb angle now asked for
  leaning: number // what holding it has added to the pitch
  command: { pitch: number; bank: number }
  changed: { lateral: number; vertical: number } // when each mode last changed by itself
  lost: { lateral: Lateral | null; vertical: Vertical | null; time: number } // a mode whose signal went
  guard: 'slow' | 'fast' | null // the speed it is protecting
  notice: { what: 'autopilot' | 'damper' | 'both'; automatic: boolean; time: number } | null // the autopilot has gone
  time: number
}
export const fresh = (): Director => ({
  on: false, autopilot: false, damper: false,
  lateral: 'ROL', waiting: null, vertical: 'PIT', approach: false, profile: false,
  roll: 0, pitch: 0, altitude: 0, climb: 0, airspeed: 0, sweep: 0, heading: 0, capture: 0, hold: null,
  slope: 0, leaning: 0, command: { pitch: 0, bank: 0 },
  changed: { lateral: -Infinity, vertical: -Infinity }, lost: { lateral: null, vertical: null, time: -Infinity },
  guard: null, notice: null, time: 0,
})

const STEEPEST: Record<Lateral, number> = { ROL: 25, HDG: 25, GPS: 30, VOR: 25, LOC: 25, BC: 25, VAPP: 25, TO: 0, GA: 0, LVL: 0 } // degrees, table 7-2
const UP = 20 * D, DOWN = -15 * D
const RISE = 7 * D // take-off and go-around
const RATE = 3 * D // the fastest turn asked for
const LEVEL = 6 * D // a bank under this is levelled
const BAND = 50 * FOOT // where an altitude's capture becomes its hold
const EASE = 8 // s, how an altitude is closed on
const clamp = (x: number, least: number, most: number) => Math.min(most, Math.max(least, x))
const round = (x: number, by: number) => Math.round(x / by) * by

// Those that end by capturing the altitude chosen.
const TOWARD = new Set<Vertical>(['PIT', 'VS', 'FLC', 'TO', 'GA', 'PATH'])
const COURSE = new Set<Lateral>(['GPS', 'VOR', 'LOC', 'BC', 'VAPP'])

function lateral(d: Director, mode: Lateral, s: Sense, itself = false): void {
  d.lateral = mode
  if (itself) d.changed.lateral = d.time
  else d.changed.lateral = -Infinity
  if (mode === 'ROL') d.roll = itself || Math.abs(s.roll) < LEVEL ? 0 : clamp(s.roll, -25 * D, 25 * D)
  if (mode === 'HDG') d.sweep = signed(s.chosen.heading - s.heading)
}
function vertical(d: Director, mode: Vertical, s: Sense, itself = false): void {
  if (!SLOPED.has(d.vertical) || !d.on) {
    d.slope = Math.asin(clamp(s.climb / Math.max(s.true, 20), -0.5, 0.5))
    d.leaning = (d.on ? d.command.pitch : s.pitch) - d.slope
  }
  d.vertical = mode
  d.changed.vertical = itself ? d.time : -Infinity
  if (mode === 'PIT') d.pitch = clamp(s.pitch, DOWN, UP)
  if (mode === 'ALT' && !itself) d.altitude = round(s.altitude, 10 * FOOT)
  if (mode === 'VS') d.climb = clamp(round(s.climb, 100 * MINUTE), -3000 * MINUTE, 1500 * MINUTE)
  if (mode === 'FLC') d.airspeed = clamp(round(s.airspeed, KNOT), ...s.change)
}
const SLOPED = new Set<Vertical>(['ALT', 'ALTS', 'ALTV', 'VS', 'FLC', 'PATH', 'GP', 'GS', 'LVL'])

// start turns the director on in its default modes, or in one asked for.
function start(d: Director, s: Sense): void {
  if (d.on) return
  lateral(d, 'ROL', s)
  vertical(d, 'PIT', s)
  d.command = { pitch: s.pitch, bank: s.roll }
  d.waiting = null
  d.approach = d.profile = false
  d.hold = null
  d.on = true
}
// captured is whether a course is near enough to be turned onto: within the scale, or as far off as the turn takes.
function captured(s: Sense): boolean {
  if (!s.path) return false
  const across = Math.abs(s.path.across)
  const angle = Math.min(Math.PI / 2, Math.abs(signed(s.path.course - s.track)))
  const turn = (s.speed * s.speed) / (GRAVITY * Math.tan(20 * D))
  const closing = s.path.across * signed(s.path.course - s.track) > 0
  return across < s.path.scale * 0.5 || (closing && across < Math.max(turn * (1 - Math.cos(angle)), s.speed * 2))
}
const wanted = (d: Director, s: Sense): Director['waiting'] => (s.source === 'VOR' && d.approach ? 'VAPP' : s.source)

// press is one of the controller's keys. It answers whether the key did anything.
export function press(d: Director, key: Key, s: Sense): boolean {
  switch (key) {
    case 'FD':
      if (d.autopilot) return false
      if (d.on) d.on = false
      else start(d, s)
      return true
    case 'AP':
      if (d.autopilot) {
        d.autopilot = false
        d.notice = { what: 'autopilot', automatic: false, time: d.time }
        return true
      }
      if (s.grounded || s.stalling || Math.abs(s.roll) > 60 * D || Math.abs(s.pitch) > 30 * D) return false
      start(d, s)
      d.autopilot = d.damper = true
      d.notice = null
      return true
    case 'LVL':
      if (!d.autopilot && (s.grounded || s.stalling)) return false
      start(d, s)
      lateral(d, 'LVL', s)
      vertical(d, 'LVL', s)
      d.waiting = null
      d.approach = d.profile = false
      d.autopilot = d.damper = true
      d.notice = null
      return true
    case 'HDG': {
      const was = d.on && d.lateral === 'HDG'
      start(d, s)
      lateral(d, was ? 'ROL' : 'HDG', s)
      return true
    }
    case 'NAV':
    case 'APR': {
      const approach = key === 'APR'
      if (approach && s.source === 'BC') return false
      const flying = d.on && (COURSE.has(d.lateral) || d.waiting !== null)
      if (flying && d.approach === approach) { // off again
        d.waiting = null
        d.approach = false
        if (COURSE.has(d.lateral)) lateral(d, 'ROL', s)
        if (d.vertical === 'GP' || d.vertical === 'GS') vertical(d, 'PIT', s)
        return true
      }
      if (!s.path) return false
      start(d, s)
      d.approach = approach
      if (!approach && (d.vertical === 'GP' || d.vertical === 'GS')) vertical(d, 'PIT', s)
      const mode = wanted(d, s)!
      if (COURSE.has(d.lateral) && !(d.lateral === 'GPS' && mode !== 'GPS')) d.lateral = mode
      else if (captured(s)) lateral(d, mode, s)
      else d.waiting = mode
      return true
    }
    case 'ALT':
    case 'VS':
    case 'FLC': {
      const was = d.on && d.vertical === key
      start(d, s)
      if (d.vertical === 'ALTS' && key !== 'ALT') return false // while an altitude is being captured, that is what it does
      if (d.vertical === 'PATH' && !was) d.hold = { time: d.time, far: false }
      vertical(d, was ? 'PIT' : key, s)
      return true
    }
    case 'VNV':
      if (!d.on && !s.descent) return false
      start(d, s)
      d.profile = !d.profile
      d.hold = null
      if (!d.profile && (d.vertical === 'PATH' || d.vertical === 'ALTV')) vertical(d, 'PIT', s)
      return true
  }
}
// wheel is the UP/DN wheel, a click at a time: up is nose up, so a slower speed.
export function wheel(d: Director, clicks: number, s: Sense): void {
  if (!d.on) return
  switch (d.vertical) {
    case 'PIT': d.pitch = clamp(d.pitch + clicks * 0.5 * D, DOWN, UP); break
    case 'VS': d.climb = clamp(d.climb + clicks * 100 * MINUTE, -3000 * MINUTE, 1500 * MINUTE); break
    case 'FLC': d.airspeed = clamp(d.airspeed - clicks * KNOT, ...s.change); break
    case 'ALT': d.altitude += clicks * 10 * FOOT; break
    case 'GA': case 'TO': vertical(d, 'PIT', s); break
    default:
  }
}
// swing is the heading knob: the turn goes the way the knob went, past half a circle too, and only past 330 degrees the other way about.
export function swing(d: Director, by: number): void {
  d.sweep += by
  if (Math.abs(d.sweep) > 330 * D) d.sweep -= Math.sign(d.sweep) * 2 * Math.PI
}
// choose is the altitude knob: one turned while its altitude is being captured gives the capture up.
export function choose(d: Director, s: Sense): void {
  if (d.on && d.vertical === 'ALTS') vertical(d, 'PIT', s)
}
// switched is a change of navigation source by hand: a course being followed is let go, wings level.
export function switched(d: Director, s: Sense): void {
  if (!d.on) return
  if (COURSE.has(d.lateral)) lateral(d, 'ROL', s, true)
  if (d.vertical === 'GP' || d.vertical === 'GS') vertical(d, 'PIT', s, true)
  d.waiting = null
}
// around is the button on the power lever: the take-off attitude on the ground, the go-around in the air.
export function around(d: Director, s: Sense): void {
  const mode = s.grounded ? 'TO' : 'GA'
  if (s.grounded && d.autopilot) disconnect(d)
  start(d, s)
  lateral(d, mode, s)
  vertical(d, mode, s)
  d.waiting = null
  d.approach = d.profile = false
}
// disconnect is the button on the stick, which takes the yaw damper too and stills the warning; automatic is the unit letting go by itself.
export function disconnect(d: Director, automatic = false): void {
  if (!d.autopilot && !d.damper) {
    d.notice = null
    return
  }
  const both = d.damper && !automatic
  d.notice = { what: d.autopilot ? (both ? 'both' : 'autopilot') : 'damper', automatic, time: d.time }
  d.autopilot = false
  if (!automatic) d.damper = false
}

// critical is whether the vertical mode is one that keeps the height for as long as it can, down to the stall warning.
export const critical = (d: Director): boolean => d.vertical === 'ALT' || d.vertical === 'GS' || d.vertical === 'GP' || d.vertical === 'TO' || d.vertical === 'GA'

// goal is the altitude a climb or descent ends at: the plan's target where the profile is followed and it comes first.
export function goal(d: Director, s: Sense): { mode: 'ALTS' | 'ALTV'; altitude: number } | null {
  const target = d.profile && s.descent ? s.descent.altitude : null
  if (target !== null && (s.chosen.altitude === null || target > s.chosen.altitude)) return { mode: 'ALTV', altitude: target }
  return s.chosen.altitude === null ? null : { mode: 'ALTS', altitude: s.chosen.altitude }
}
// armed is what waits its turn beside the active vertical mode, as the status box lists it.
export function armed(d: Director, s: Sense): Vertical[] {
  if (!d.on) return []
  const out: Vertical[] = [], to = goal(d, s)
  if (d.vertical === 'ALTS' || d.vertical === 'ALTV') out.push('ALT')
  else if (TOWARD.has(d.vertical) && to && (d.vertical !== 'TO' && d.vertical !== 'GA' || to.altitude - s.altitude > 400 * FOOT)) out.push(to.mode)
  if (d.profile && s.descent && d.vertical !== 'PATH' && d.vertical !== 'GP' && d.vertical !== 'GS') out.push('PATH')
  if (d.approach && d.vertical !== 'GP' && d.vertical !== 'GS' && (d.lateral === 'GPS' || d.lateral === 'LOC' || d.waiting === 'GPS' || d.waiting === 'LOC')) out.push(s.source === 'LOC' ? 'GS' : 'GP')
  return out
}

// step moves the modes on and works out the pitch and bank to fly.
export function step(d: Director, s: Sense, dt: number): void {
  d.time += dt
  const turned = signed(s.heading - d.heading)
  d.heading = s.heading
  d.sweep -= turned
  if (d.notice && !d.notice.automatic && d.time - d.notice.time > 5) d.notice = null
  if (!d.on) return

  // the course
  if (d.waiting && s.path && d.waiting !== wanted(d, s)) d.waiting = wanted(d, s)
  if (COURSE.has(d.lateral) && !s.path) {
    d.lost = { ...d.lost, lateral: d.lateral, time: d.time }
    lateral(d, 'ROL', s, true)
  } else if (d.lateral === 'GPS' && s.source !== 'GPS' && d.waiting === null) d.waiting = wanted(d, s) // the localizer takes over once it is come to
  if (d.waiting && captured(s)) {
    lateral(d, d.waiting, s, true)
    d.waiting = null
  }

  // the altitude, and the paths down
  const to = goal(d, s)
  if ((d.vertical === 'GP' || d.vertical === 'GS') && !s.glide) {
    d.lost = { ...d.lost, vertical: d.vertical, time: d.time }
    vertical(d, 'PIT', s, true)
  }
  if (d.vertical === 'PATH' && !s.descent) vertical(d, 'PIT', s, true)
  if (d.approach && s.glide && d.vertical !== 'GP' && d.vertical !== 'GS' && COURSE.has(d.lateral) && Math.abs(s.glide.deviation) < Math.max(10, 3 * Math.abs(s.climb - s.glide.climb))) {
    vertical(d, s.glide.kind, s, true)
  } else if (d.profile && s.descent && !['PATH', 'GP', 'GS'].includes(d.vertical)) {
    const off = Math.abs(s.descent.deviation)
    if (d.hold && off > 250 * FOOT) d.hold.far = true
    const free = !d.hold || (d.time - d.hold.time > 10 && d.hold.far && off < 200 * FOOT)
    // the path comes down to an aircraft flying level under it, so it is joined a little before they meet
    if (free && off < Math.max(10, 3 * Math.abs(s.climb - s.descent.climb)) && s.altitude > s.descent.altitude + BAND) {
      vertical(d, 'PATH', s, true)
      d.hold = null
    }
  }
  if ((TOWARD.has(d.vertical) && to) || d.vertical === 'ALTS' || d.vertical === 'ALTV') {
    const altitude = d.vertical === 'ALTS' || d.vertical === 'ALTV' ? d.altitude : to!.altitude
    const off = altitude - s.altitude
    if (d.vertical === 'ALTS' || d.vertical === 'ALTV') {
      if (Math.abs(off) < BAND) vertical(d, 'ALT', s, true)
    } else if (off * s.climb > 0 && Math.abs(off) < Math.abs(s.climb) * EASE + BAND) {
      d.altitude = altitude
      d.capture = Math.max(Math.abs(s.climb), 100 * MINUTE)
      vertical(d, to!.mode, s, true)
    }
  }

  // the bank
  const steepest = Math.min(STEEPEST[d.lateral] * D, Math.atan((RATE * s.true) / GRAVITY))
  const gain = 1.2
  let bank = 0
  if (d.lateral === 'ROL') bank = d.roll
  else if (d.lateral === 'HDG') bank = gain * d.sweep
  else if (COURSE.has(d.lateral) && s.path) {
    const { across, course, curve } = s.path
    const speed = Math.max(s.speed, 20)
    const size = (speed * speed) / (GRAVITY * Math.tan(20 * D))
    const close = Math.min(Math.PI / 4, Math.abs(across) / (speed * ((2.5 * speed) / (gain * GRAVITY))), Math.acos(Math.max(Math.SQRT1_2, 1 - Math.abs(across) / (2 * size))) || 0)
    const track = course - Math.sign(across) * close
    bank = Math.atan((speed * speed * curve) / GRAVITY) + gain * signed(track - s.track)
  }
  bank = clamp(bank, -steepest, steepest)
  d.command.bank += clamp(bank - d.command.bank, -5 * D * dt, 5 * D * dt)

  // the pitch
  const speed = Math.max(s.true, 20)
  const angle = Math.asin(clamp(s.climb / speed, -0.5, 0.5))
  let pitch = d.pitch
  if (d.vertical === 'TO' || d.vertical === 'GA') pitch = RISE
  let slope: number | null = null
  const toward = (climb: number) => Math.asin(clamp(climb / speed, -0.3, 0.3))
  const close = (altitude: number, most: number) => toward(clamp((altitude - s.altitude) / EASE, -most, most))
  if (d.vertical === 'ALT') slope = close(d.altitude, 500 * MINUTE)
  else if (d.vertical === 'ALTS' || d.vertical === 'ALTV') slope = close(d.altitude, d.capture)
  else if (d.vertical === 'VS') slope = toward(d.climb)
  else if (d.vertical === 'LVL') slope = 0
  else if (d.vertical === 'PATH' && s.descent) slope = toward(clamp(s.descent.climb - s.descent.deviation / 10, s.descent.climb - 500 * MINUTE, 0))
  else if ((d.vertical === 'GP' || d.vertical === 'GS') && s.glide) slope = toward(s.glide.climb - s.glide.deviation / 6)
  const keep = (airspeed: number) => { // the climb angle that brings the speed to one wanted and keeps it there
    const quickening = clamp((airspeed - s.airspeed) / 6, -0.6, 0.6)
    return d.slope + ((s.quickening - quickening) / GRAVITY / 2.5) * dt
  }
  if (d.vertical === 'FLC') {
    slope = keep(d.airspeed)
    // it never leaves the altitude it is meant for: short of power it flies level, and waits
    if (s.chosen.altitude !== null) slope = s.chosen.altitude > s.altitude ? Math.max(0, slope) : Math.min(0, slope)
  }

  // the speeds it guards
  const holding = critical(d)
  const slow = holding ? s.stalling : s.airspeed < s.protect.slow
  if (d.autopilot && !s.grounded && d.guard === null && slow) d.guard = 'slow'
  else if (!holding && d.guard === null && s.airspeed + 5 * Math.max(0, s.quickening) > s.protect.fast) d.guard = 'fast' // before it is come to: a dive takes time to end
  const bound = d.guard === 'slow' ? s.protect.slow + 2 * KNOT : s.protect.fast - 5 * KNOT
  if (d.guard) {
    if (!SLOPED.has(d.vertical) && slope === null) d.slope = angle
    const safe = keep(bound)
    const asked = slope ?? pitch - d.leaning
    if (d.guard === 'slow' ? s.airspeed > bound && asked <= safe : s.airspeed < bound && asked >= safe) d.guard = null
    else slope = d.guard === 'slow' ? Math.min(safe, asked) : Math.max(safe, asked)
    if (d.guard === 'slow' && holding) d.command.bank += clamp(-d.command.bank, -5 * D * dt, 5 * D * dt)
  }
  if (slope !== null) {
    const quick = (((d.guard ? 0.25 : 0.12) * GRAVITY) / speed) * dt // no more than an eighth of a g is asked for, and a quarter to save a speed
    d.slope += clamp(slope - d.slope, -quick, quick)
    const off = d.slope - angle
    d.leaning = clamp(d.leaning + 0.35 * off * dt, -20 * D, 20 * D)
    pitch = d.slope + d.leaning + 0.5 * off
  } else {
    d.slope = angle
    d.leaning = d.command.pitch - angle
  }
  pitch = clamp(pitch, DOWN, UP)
  d.command.pitch += clamp(pitch - d.command.pitch, -3 * D * dt, 3 * D * dt)
}

// held is whether the modes stand by, shown as armed, while the autopilot sees to the speed.
export const held = (d: Director, s: Sense): { lateral: boolean; vertical: boolean } => ({ lateral: d.guard === 'slow' && s.stalling, vertical: d.guard === 'slow' })
