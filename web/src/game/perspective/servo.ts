// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Perspective Touch+'s hands on the aircraft: what the autopilot does with
// the stick, rudder and trim, the levers and brakes as well while Safe Return
// flies, and the nudge the envelope protection gives a pilot's own stick
// (190-02955-03 Rev A, pages 679 to 683). The gains are in no guide or manual:
// they are ours, set by flying the game's own flight model.

import { signed } from '../garmin/path'
import { clamp, D, FOOT, KNOT } from './paint'
import { command } from './rescue'
import type { Unit } from './unit'

// Hands are shares of each control's whole travel: pitch nose up, roll and yaw right. A null is left to the pilot.
export interface Hands {
  pitch: number
  roll: number
  yaw: number
  whole: boolean // they fly the aircraft; otherwise they only add to the pilot's own
  lever: number | null
  flap: 0 | 0.5 | 1 | null
  brake: number | null
  ice: 'normal' | null
  stop: boolean // the engine is shut down
  trim: -1 | 0 | 1 // how the pitch trim's motor is run, 1 nose up
}
export interface Servo {
  hands: Hands
  trim: { pitch: number; yaw: number; lever: number } // what holds the aircraft where it is asked to be; pitch with what the trim holds of it
  strain: number // s the stick has been held off where the trim would rest it
  last: { pitch: number; roll: number; heading: number } | null
  rate: { pitch: number; roll: number; heading: number }
  held: boolean // the stick's red button is held down, which stills the protection
  roll: boolean // each protection is at work
  pitch: 'high' | 'low' | 'stall' | 'fast' | null
  spent: number[] // of each of the last 120 s, the share it worked for
}
const LOOSE: Hands = { pitch: 0, roll: 0, yaw: 0, whole: false, lever: null, flap: null, brake: null, ice: null, stop: false, trim: 0 }
export const rest = (): Servo => ({ hands: { ...LOOSE }, trim: { pitch: 0, yaw: 0, lever: 0.6 }, strain: 0, last: null, rate: { pitch: 0, roll: 0, heading: 0 }, held: false, roll: false, pitch: null, spent: [] })

// The autopilot holds the elevator where it wants it and has the trim's motor take
// the load off its servo, so that letting go leaves the aircraft in trim (guide,
// Pitch axis and trim). The motor starts at START of the stick's travel and runs
// until STOP is left. A servo that is still loaded after OVERLOADED s is told of.
const START = 0.006, STOP = 0.001, HEAVY = 0.1, OVERLOADED = 10 // ours: the guide gives none

const NUDGE = 0.35 // the most of a control the protection adds
const WINDOW = 120, LIMIT = 24 // s: at work this long in that, it brings the autopilot in
// lean is how hard it pushes: from nought where it lets go to all of it.
const lean = (x: number, from: number, to: number) => clamp((x - from) / (to - from), 0, 1)

// protect is the nudge for a flight flown by hand: roll past 45 degrees until 30, pitch past 16 up or 17 down, the stall and the most speed.
function protect(u: Unit, s: Servo, dt: number): { pitch: number; roll: number } {
  const f = u.flight, high = f.height === null || f.height > 200 * FOOT
  if (f.grounded || !high || s.held || u.director.autopilot || u.rescue) {
    s.roll = false
    s.pitch = null
    return { pitch: 0, roll: 0 }
  }
  const roll = f.roll / D, pitch = f.pitch / D, never = u.profile.limits(f.pressure).never * KNOT
  s.roll = Math.abs(roll) < 75 && Math.abs(roll) > (s.roll ? 30 : 45)
  if (f.stalling) s.pitch = 'stall'
  else if (f.airspeed > never) s.pitch = 'fast'
  else if (s.pitch === 'stall' || s.pitch === 'fast') s.pitch = null
  else if (Math.abs(pitch) > 50) s.pitch = null
  else if (pitch > (s.pitch === 'high' ? 11 : 16)) s.pitch = 'high' // where it lets go again is not given: ours
  else if (pitch < (s.pitch === 'low' ? -12 : -17)) s.pitch = 'low'
  else s.pitch = null
  const push = { high: -lean(pitch, 11, 25), low: lean(-pitch, 12, 22), stall: -0.6, fast: 0.6 }
  if (!s.spent.length || Math.floor(u.time) !== Math.floor(u.time - dt)) s.spent = [...s.spent, 0].slice(-WINDOW)
  if (s.roll || s.pitch) s.spent[s.spent.length - 1] += dt
  return { pitch: s.pitch ? NUDGE * push[s.pitch] : 0, roll: s.roll ? -Math.sign(roll) * NUDGE * lean(Math.abs(roll), 25, 60) : 0 }
}
export const overworked = (s: Servo): boolean => s.spent.reduce((a, b) => a + b, 0) > LIMIT

// mistrimmed is which way the servo has long been holding the elevator, a trim that does not answer: 1 nose up.
export const mistrimmed = (s: Servo, f: { trim: number }): -1 | 0 | 1 => (s.strain < OVERLOADED ? 0 : s.trim.pitch > f.trim ? 1 : -1)

// step works the controls toward what is asked. Slower air moves the aircraft less for as much stick, so it is given more.
export function step(u: Unit, dt: number): void {
  const s = u.servo, f = u.flight, d = u.director
  if (dt <= 0) return
  const now = { pitch: f.pitch, roll: f.roll, heading: f.heading }, share = Math.min(1, dt / 0.05)
  if (s.last)
    for (const k of ['pitch', 'roll', 'heading'] as const) s.rate[k] += (clamp(signed(now[k] - s.last[k]) / dt, -2, 2) - s.rate[k]) * share
  s.last = now
  const nudge = protect(u, s, dt), asked = command(u)
  if (!d.autopilot && !asked?.whole) {
    s.trim.pitch = f.trim
    s.trim.yaw = 0
    s.strain = 0
    s.hands = { ...LOOSE, ...nudge }
    return
  }
  const thin = clamp((130 * KNOT) / Math.max(f.airspeed, 40 * KNOT), 0.6, 2) ** 2
  const pitch = asked?.pitch ?? d.command.pitch, bank = asked?.bank ?? d.command.bank
  const roll = clamp(1.6 * signed(bank - f.roll), -12 * D, 12 * D)
  const rise = clamp(1.4 * (pitch - f.pitch), -5 * D, 5 * D)
  s.trim.pitch = clamp(s.trim.pitch + 0.9 * (rise - s.rate.pitch) * thin * dt, f.trim - 0.7, f.trim + 0.7)
  const load = f.grounded ? 0 : s.trim.pitch - f.trim // what the servo holds for the trim
  s.strain = Math.abs(load) > HEAVY ? s.strain + dt : 0
  if (!f.grounded) s.trim.yaw = clamp(s.trim.yaw + 0.8 * f.slip * dt, -0.6, 0.6) // toward the ball
  const hands: Hands = {
    ...LOOSE, whole: true,
    roll: clamp((0.9 * roll + 0.35 * (roll - s.rate.roll)) * Math.sqrt(thin), -0.6, 0.6),
    pitch: clamp(s.trim.pitch - f.trim + 1.1 * (rise - s.rate.pitch) * thin, -0.8, 0.8),
    trim: Math.abs(load) > (s.hands.trim ? STOP : START) ? (load > 0 ? 1 : -1) : 0,
    yaw: d.damper || asked ? clamp(s.trim.yaw, -0.6, 0.6) : 0,
  }
  if (asked) {
    if (asked.speed !== null) {
      const off = asked.speed - f.airspeed
      s.trim.lever = clamp(s.trim.lever + 0.012 * (off - 3 * f.quickening) * dt, 0, 1)
      hands.lever = clamp(s.trim.lever + 0.05 * (off - 3 * f.quickening), 0, 1)
    } else hands.lever = 0
    hands.flap = asked.flap
    hands.brake = asked.brake
    hands.ice = f.outside < 5 ? 'normal' : null
    hands.stop = asked.stop
    if (asked.yaw !== null) hands.yaw = asked.yaw
    if (f.grounded) hands.pitch = asked.pitch !== null && f.speed > 40 * KNOT ? clamp(1.1 * (asked.pitch - f.pitch) * thin, -0.3, 0.3) : 0
  }
  s.hands = hands
}
