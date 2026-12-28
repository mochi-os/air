// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// How the airspaces about the aircraft lie to it (2-96, 8-3): inside, near, or to be
// entered soon on the way it is going, as the alerts and the Nearest Airspace list have it.

import type { Place } from '../../earth'
import { type Airspace, inside } from '../../garmin/database'
import { INK, MILE } from '../paint'
import { sort } from './mapping'
import type { Desk } from './state'

const ROUND = 6371008, SOON = 600, NEAR = 2 * MILE
export interface Lying { space: Airspace; inside: boolean; edge: number; time: number | null; words: string } // edge: m to its boundary; time: s until the present way crosses it
type Point = [number, number]
const flat = (from: Place, ring: readonly Place[]): Point[] => ring.map((p) => { const east = p.longitude - from.longitude; return [Math.atan2(Math.sin(east), Math.cos(east)) * Math.cos(from.latitude) * ROUND, (p.latitude - from.latitude) * ROUND] })
const sides = (all: readonly Point[]): [Point, Point][] => all.map((a, i) => [a, all[(i + 1) % all.length]])
// edge is how far the nearest of its sides is, whichever side of it the place lies.
export const edge = (from: Place, ring: readonly Place[]): number => Math.min(...sides(flat(from, ring)).map(([a, b]) => {
  const x = b[0] - a[0], y = b[1] - a[1], long = x * x + y * y, share = long ? Math.max(0, Math.min(1, -(a[0] * x + a[1] * y) / long)) : 0
  return Math.hypot(a[0] + share * x, a[1] + share * y)
}))
// crossing is how far along a track the boundary is first met.
function crossing(from: Place, track: number, ring: readonly Place[]): number | null {
  const e = Math.sin(track), n = Math.cos(track), met = sides(flat(from, ring)).flatMap(([a, b]) => {
    const x = b[0] - a[0], y = b[1] - a[1], cut = e * y - n * x
    if (Math.abs(cut) < 1e-9) return []
    const along = (a[0] * y - a[1] * x) / cut, share = (a[0] * n - a[1] * e) / cut
    return along >= 0 && share >= 0 && share <= 1 ? [along] : []
  })
  return met.length ? Math.min(...met) : null
}
export function lying(d: Desk, a: Airspace): Lying {
  const { s, u } = d, f = s.flight, ground = a.grounded ? (d.w.relief?.at(f.place)?.height ?? 0) : 0, spare = u.settings.buffer, level = (altitude: number, slack: number): boolean => altitude >= a.floor + (a.floor > 0 ? ground : 0) - slack && altitude <= a.ceiling + slack
  const over = inside(f.place, a.ring), far = edge(f.place, a.ring), along = over ? 0 : f.speed > 15 ? crossing(f.place, f.track, a.ring) : null, time = along === null ? null : along / Math.max(1, f.speed), soon = time !== null && time < SOON && level(s.altitude + f.climb * time, spare), now = over && level(s.altitude, 0), near = far < NEAR && level(s.altitude, spare)
  return { space: a, inside: now, edge: over ? 0 : far, time, words: now ? 'Inside airspace.' : soon && near ? 'Airspace within 2 NM and entry in less than 10 minutes.' : soon ? 'Airspace entry in less than 10 minutes.' : near ? 'Within 2 NM of airspace.' : '' }
}
// watched is whether the pilot has asked to be told of its kind; of prohibited ones he always is.
export const watched = (d: Desk, a: Airspace): boolean => { const kind = sort(a); return kind === 'prohibited' || d.u.settings.alerts[kind] }
export const KINDS: Record<string, string> = { b: 'Class B/TMA/AWY', c: 'Class C/CTA', d: 'Class A/D', restricted: 'Restricted', prohibited: 'Prohibited', military: 'MOA (Military)', other: 'Other' }
export const tint = (words: string): string => (words.startsWith('Inside') ? INK.amber : words ? INK.yellow : INK.white)
