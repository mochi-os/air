// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// What the HUD view adds at the screen's edge, beside its throttle gauge, to the
// head-up display in its middle, which is each aircraft's own: how fast the
// flight path turns in a hard turn, for every aircraft, and what the aircraft's
// display leaves out. The 2 key shows and hides it (views.ts).
import { airframe } from './airframes'

const DEGREES = 180 / Math.PI

export type Part = 'alpha' | 'climb' | 'peak' | 'autopilot' | 'autothrottle' | 'fuel' | 'throttle'

// SHOWN is what each aircraft's own display already shows, so that the edge need
// not. One that is not here shows none of it. A mark for a height or a heading
// being held is not one for the autopilot, which can hold neither. The H125 counts as
// showing the angle of attack: a helicopter is not flown by it. It has no throttle to
// show either, and its power limit takes the gauge's place.
const SHOWN: Record<string, readonly Part[]> = {
  f16c52: ['peak'],
  f16c52plus: ['peak'],
  f22: ['alpha', 'climb', 'autothrottle'],
  f35a: ['alpha', 'climb', 'peak'],
  f35b: ['alpha', 'climb', 'peak'],
  f35c: ['alpha', 'climb', 'peak'],
  h125: ['alpha', 'climb', 'fuel', 'throttle'],
  j15t: ['alpha', 'climb', 'autopilot', 'autothrottle'],
  j20: ['alpha', 'climb', 'autopilot', 'autothrottle'],
  j35: ['alpha', 'climb', 'autopilot', 'autothrottle'],
  rafale: ['alpha', 'autothrottle'],
  sr22: ['climb', 'autopilot'],
  sr22t: ['climb', 'autopilot'],
  su57: ['alpha', 'climb'],
}

// lacks reports whether an aircraft's own display leaves a part out.
export function lacks(kind: string, part: Part): boolean {
  return !SHOWN[kind]?.includes(part)
}

// Turning is how fast a jet's flight path turns, in degrees a second: the angle
// between its directions at two moments, eased over a quarter of a second so that
// the figure can be read. A gap, a step back in time or a jump, as a new life or a
// replay's makes, starts it again. It is hard from 8 degrees a second or 4 g, past
// what a circuit or a turn on course takes, until a second has gone by under 6 and 3.
const EASE = 0.25 // s
const GAP = 0.5 // s
const JUMP = 200 // degrees a second, past any aircraft's
const HARD = { rate: 8, load: 4 },
  EASY = { rate: 6, load: 3 },
  LINGER = 1 // degrees a second, g; s

export class Turning {
  rate = 0
  hard = false
  private at = Number.NEGATIVE_INFINITY
  private last = Number.NEGATIVE_INFINITY // when it was last more than easy
  private x = 0
  private y = 0
  private z = 0

  // step takes the direction flown, a unit vector, and the load, g, at a time in seconds.
  step(
    way: { x: number; y: number; z: number },
    load: number,
    time: number
  ): number {
    const passed = time - this.at
    if (passed === 0) return this.rate
    const cross = Math.hypot(
      this.y * way.z - this.z * way.y,
      this.z * way.x - this.x * way.z,
      this.x * way.y - this.y * way.x
    )
    const turned =
      (Math.atan2(cross, this.x * way.x + this.y * way.y + this.z * way.z) *
        DEGREES) /
      passed
    if (passed < 0 || passed > GAP) {
      this.rate = 0
      this.hard = false
      this.last = Number.NEGATIVE_INFINITY
    } else if (turned < JUMP)
      this.rate += (turned - this.rate) * (1 - Math.exp(-passed / EASE))
    const pull = Math.abs(load)
    if (this.rate >= EASY.rate || pull >= EASY.load) this.last = time
    this.hard =
      this.rate >= HARD.rate ||
      pull >= HARD.load ||
      (this.hard && time - this.last < LINGER)
    this.at = time
    this.x = way.x
    this.y = way.y
    this.z = way.z
    return this.rate
  }
}

export interface Flown {
  turn: number | null // degrees a second, null but in a hard turn
  alpha: number // degrees
  climb: number // m/s
  peak: number // g: the most since it was last cleared
}

// figures are the four lines beside the gauge, an empty one left blank: the turn is
// always the last, so that it comes and goes in one place. own is the aircraft whose
// own display stands in the middle, null while that is the F/A-18C's, which has the
// rest. A climb reads in feet a minute, or metres a second where the aircraft's
// distances are in kilometres; the most g shows from 4, as on the F/A-18C's.
export function figures(flown: Flown, own: string | null): string[] {
  const fixed = (value: number) => (Math.round(value * 10) / 10 || 0).toFixed(1) // i18n-format-ok: canvas HUD glyph, fixed-format like the real instrument
  const lines: string[] = []
  if (own !== null && lacks(own, 'alpha')) lines.push(`α ${fixed(flown.alpha)}`)
  if (own !== null && lacks(own, 'climb'))
    lines.push(
      `VS ${airframe(own).units.distance === 'km' ? Math.round(flown.climb) || 0 : Math.round((flown.climb * 60) / 0.3048 / 10) * 10 || 0}`
    )
  if (own !== null && lacks(own, 'peak') && flown.peak >= 4)
    lines.push(`MAX G ${fixed(flown.peak)}`)
  while (lines.length < 3) lines.push('')
  return [...lines, flown.turn === null ? '' : `${fixed(flown.turn)}°/s`]
}
