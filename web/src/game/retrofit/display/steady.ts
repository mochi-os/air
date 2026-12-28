// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The stabilized approach alerts: low on an instrument approach, what is out of its
// limits is written by the compass and spoken, the most pressing alone.
// The guide leaves the limits and the two zones to who fits the unit: those here are a guess.
// (190-01717-10 Rev U, 4-45 to 4-50.)

import { apart } from '../../garmin/database'
import { FOOT, KNOT, MILE, MINUTE } from '../paint'
import { final, needle, say, slope, type Suite } from '../suite'
import type { Unit } from './state'

const reference = (s: Suite) => s.profile.speeds.find((v) => v.label === 'REF' || v.label === 'AP')
// Each in the order of its weight (4-50). A helicopter has neither flaps nor wheels to put down.
export const STABLE: { name: string; tag: (s: Suite) => string; words: (s: Suite) => string; able: (s: Suite) => boolean; bad: (s: Suite, over: number) => boolean }[] = [
  { name: 'Gear', tag: () => 'GEAR', words: () => 'Gear', able: () => false, bad: () => false },
  { name: 'Flaps', tag: () => 'FLAPS', words: () => 'Flaps', able: () => false, bad: () => false },
  { name: 'Speed', tag: () => 'SPEED', words: () => 'Speed', able: (s) => !!reference(s), bad: (s) => { const v = reference(s); return !!v && Math.abs(s.flight.airspeed / KNOT - v.speed) > 15 } },
  { name: 'BARO', tag: () => 'BARO', words: () => 'Baro', able: () => true, bad: (s) => Math.abs(s.altitude - s.flight.place.altitude) > 200 * FOOT },
  { name: 'GP/GS', tag: (s) => (s.source === 'gps' ? 'GLIDEPATH' : 'GLIDESLOPE'), words: (s) => (s.source === 'gps' ? 'Glidepath' : 'Glideslope'), able: () => true, bad: (s) => Math.abs(slope(s)?.deviation ?? 0) > 0.75 },
  { name: 'Course', tag: () => 'COURSE', words: () => 'Course', able: () => true, bad: (s) => Math.abs(needle(s).across ?? 0) > 0.75 },
  { name: 'Sink Rate', tag: () => 'SINK RATE', words: () => 'Sink Rate', able: () => true, bad: (s) => s.flight.climb < -1000 * MINUTE },
  { name: 'Crosswind', tag: () => 'XWIND', words: () => 'Crosswind', able: () => true, bad: (s) => { const e = final(s.navigator.plan); return !!e && Math.abs(Math.sin(s.flight.wind.from - e.bearing)) * s.flight.wind.speed > 25 * KNOT } },
  { name: 'Tailwind', tag: () => 'TWIND', words: () => 'Tailwind', able: () => true, bad: (s) => { const e = final(s.navigator.plan); return !!e && -Math.cos(s.flight.wind.from - e.bearing) * s.flight.wind.speed > 10 * KNOT } },
]
export function steady(u: Unit, s: Suite): void {
  const e = s.navigator.plan.approach ? final(s.navigator.plan) : null, f = s.flight, over = e ? f.place.altitude - e.place.altitude : Infinity
  if (!e || f.grounded || f.climb > -100 * MINUTE || over > 1000 * FOOT || over < 200 * FOOT || apart(f.place, e.place) > 4 * MILE) { u.unstable = ''; return }
  const worst = STABLE.find((n) => n.able(s) && !u.setup.approach[n.name] && n.bad(s, over)), tag = worst?.tag(s) ?? ''
  if (worst && tag !== u.unstable) say(s, over > 500 * FOOT ? worst.words(s) : `${worst.words(s)}, ${worst.words(s)}`)
  u.unstable = tag
}
