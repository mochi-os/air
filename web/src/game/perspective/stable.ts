// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Stabilized Approach: what a copilot would call when an approach is not settled
// low down (190-02955-03 Rev A, section 8.15, pages 654 to 658). One call stands at
// a time, the gravest, and goes when its cause does. The wind's two calls need a
// satellite weather subscription, which the fit does not have.

import { D, FOOT, MILE } from './paint'

export interface Approach {
  instrument: boolean // not a visual one
  before: number // m short of the runway's end, below 0 past it
  aside: number // m from its middle line
  length: number // m, the runway's
  width: number
  height: number | null // m over the ground
  altimeter: number // m over the field as it reads, set right for the air's temperature
  satellite: number // m over the field as GPS has it
  path: number | null // the needle, 1 full scale, which is two dots
  glide: { kind: 'GP' | 'GS'; deviation: number } | null
  flap: number // 1 full down
}
export interface Quiet { all: boolean; flaps: boolean; glide: boolean; wind: boolean } // what the pilot has held off
export interface Call { words: string; spoken: string; level: 'warning' | 'caution' }

const FAR = 5.5 * MILE, SPREAD = 3 * D
const OFF = 1.5 / 2 // of full scale: a dot and a half

// inside is whether the aircraft stands over the runway or the wedge before it.
export const inside = (a: Approach): boolean =>
  a.before <= FAR && a.before >= -a.length && Math.abs(a.aside) <= a.width / 2 + Math.max(0, a.before) * Math.tan(SPREAD)

export function unsettled(a: Approach, q: Quiet): Call | null {
  if (q.all || a.height === null || !inside(a) || a.height < 200 * FOOT || a.height > (a.instrument ? 900 : 600) * FOOT) return null
  if (a.instrument) {
    if (Math.abs(a.altimeter - a.satellite) > 150 * FOOT) return { words: 'BARO', spoken: 'Baro', level: 'warning' }
    if (a.glide && !q.glide && Math.abs(a.glide.deviation) > OFF) return a.glide.kind === 'GP' ? { words: 'GLIDEPATH', spoken: 'Glidepath', level: 'warning' } : { words: 'GLIDESLOPE', spoken: 'Glideslope', level: 'warning' }
    if (a.path !== null && Math.abs(a.path) > OFF) return { words: 'COURSE', spoken: 'Course', level: 'warning' }
  }
  return a.flap < 0.9 && !q.flaps ? { words: 'FLAPS', spoken: 'Flaps', level: 'caution' } : null
}
