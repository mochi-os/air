// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a navigation radio hears: the stations in reach on a frequency, and how
// far off their courses it is. Frequencies are whole hertz; angles are true and
// distances metres.
import { geodesic, type Place } from '../earth'
import type { Airport, Beacon, Database } from './database'
import { clamp, D, FOOT, MILE } from './draw'
import { signed, turned } from './path'

// Heard is a station received. Across is how far off the course chosen the aircraft is, right of it positive.
export interface Heard {
  kind: 'VOR' | 'LOC'
  identifier: string
  place: Place
  course: number | null // a localiser's own, true
  radial: number // from the station to the aircraft, true
  distance: number
  ranging: boolean
  variation: number
  slope: { deviation: number } | null // of a glideslope: share of full scale, above it positive
}
const CONE = 50 * D // above this a VOR says nothing of direction
// horizon is how far a station near the ground is heard from a height: 1.23 nautical miles for each root foot.
export const horizon = (height: number): number => 1.23 * Math.sqrt(Math.max(height, 0) / FOOT) * MILE
const BEAM = { side: 35 * D, near: 10 * D, reach: 18 * MILE, close: 10 * MILE }
const SLOPE = { side: 8 * D, reach: 10 * MILE, half: 0.7 * D }

function beacon(b: Beacon, here: Place, distance: number, bearing: number): Heard | null {
  const height = here.altitude - b.place.altitude
  if (distance > Math.min(130 * MILE, horizon(height) + 2 * MILE)) return null
  if (Math.atan2(height, Math.max(distance, 1)) > CONE) return null
  return { kind: 'VOR', identifier: b.identifier, place: b.place, course: null, radial: turned(bearing), distance: Math.hypot(distance, height), ranging: b.ranging, variation: b.variation, slope: null }
}
// beam is a runway's localiser and glideslope, their transmitters stood by the runway itself.
function beam(airport: Airport, name: string, here: Place): Heard | null {
  for (const runway of airport.runways) {
    const i = runway.ends.findIndex((e) => e.name === name)
    if (i < 0) continue
    const end = runway.ends[i], far = runway.ends[1 - i].place
    const g = geodesic(far, here), off = signed(g.bearing - (end.bearing + Math.PI))
    if (g.distance > (Math.abs(off) < BEAM.near ? BEAM.reach : BEAM.close) || Math.abs(off) > BEAM.side) return null
    const t = geodesic(end.place, here), along = t.distance * Math.cos(signed(t.bearing - end.bearing - Math.PI))
    const angle = end.slope ?? 3 * D, foot = (end.crossing ?? 50 * FOOT) / Math.tan(angle)
    const up = Math.atan2(here.altitude - end.place.altitude, along + foot)
    const slope = along + foot > 0 && along < SLOPE.reach && Math.abs(off) < SLOPE.side && Math.abs(up - angle) < angle * 0.75 ? { deviation: clamp((up - angle) / SLOPE.half, -1, 1) } : null
    return { kind: 'LOC', identifier: `${airport.identifier} ${name}`, place: far, course: end.bearing, radial: turned(g.bearing), distance: g.distance, ranging: false, variation: airport.variation, slope }
  }
  return null
}
// receive is what comes in on a frequency: the nearest station in reach that uses it.
export function receive(frequency: number, database: Database | null, here: Place): Heard | null {
  if (!database) return null
  const same = (megahertz: number) => Math.abs(Math.round(megahertz * 1e6) - frequency) < 1000
  let best: Heard | null = null
  const offer = (h: Heard | null) => { if (h && (!best || h.distance < best.distance)) best = h }
  for (const { record } of database.within(here, 130 * MILE, ['vor', 'dme'])) {
    const b = record as Beacon
    if (!same(b.frequency)) continue
    const g = geodesic(b.place, here)
    offer(beacon(b, here, g.distance, g.bearing))
  }
  for (const { record } of database.within(here, 25 * MILE, ['airport']))
    for (const f of (record as Airport).frequencies) if (f.use === 'ILS' && same(f.value)) offer(beam(record as Airport, f.name, here))
  return best
}
export const FULL = { VOR: 10 * D, LOC: 2.5 * D } // full deflection
// deviation is how far off a course the needle stands, as a share of full scale: right of it positive, and whether the station lies behind.
export function deviation(h: Heard, course: number): { across: number; angle: number; from: boolean } {
  const wanted = h.course ?? course
  const inbound = turned(h.radial + Math.PI)
  const off = signed(inbound - wanted) // toward the station: left of its inbound course the bearing to it is greater
  const from = Math.abs(off) > Math.PI / 2
  const angle = from ? signed(h.radial - wanted) : -off
  return { across: clamp(angle / FULL[h.kind], -1.25, 1.25), angle, from: h.kind === 'LOC' ? false : from }
}
// markers are heard over the final approach: the outer about 4 nautical miles out, the middle about 3,500 ft.
export function marker(h: Heard | null, airport: Airport | null, here: Place, sensitive: boolean): 'O' | 'M' | 'I' | null {
  if (!h || h.kind !== 'LOC' || !airport) return null
  const end = airport.runways.flatMap((r) => r.ends).find((e) => `${airport.identifier} ${e.name}` === h.identifier)
  if (!end) return null
  const g = geodesic(end.place, here), off = signed(g.bearing - end.bearing - Math.PI)
  if (Math.abs(off) > Math.PI / 2) return null
  const along = g.distance * Math.cos(off), aside = Math.abs(g.distance * Math.sin(off)), wide = (here.altitude - end.place.altitude) * (sensitive ? 0.7 : 0.35)
  if (aside > 600) return null
  if (Math.abs(along - 4 * MILE) < wide) return 'O'
  if (Math.abs(along - 3500 * FOOT) < wide) return 'M'
  return Math.abs(along - 1000 * FOOT) < wide ? 'I' : null
}
