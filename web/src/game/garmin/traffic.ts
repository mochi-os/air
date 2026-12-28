// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Other aircraft, as a traffic system sees them: those whose transponder
// answers, how each lies from this one, and which are close enough or closing
// fast enough to be warned of. The thresholds are each unit's own (190-02955-03
// Rev A, tables 6-21 and 6-29; the GTN's, 190-02327-03 Rev H).

import { geodesic, type Place } from '../earth'
import { signed, turned } from './path'

const MILE = 1852
const FOOT = 0.3048

export interface Own {
  place: Place
  track: number
  heading: number
  speed: number
  climb: number
}
export interface Other {
  identifier: string
  place: Place
  altitude: boolean // whether its transponder reports its height
  track: number | null // null where only its replies are heard
  speed: number
  climb: number
  category?: string // what kind of aircraft it says it is: 'Light', 'Heavy', 'Rotor'
}
// Rule is one level of sensitivity: a threat is one that comes within the time and the height, or is inside the range and the height already.
export interface Rule {
  time: number // s to coming together
  height: number // m apart
  range: number // m
  silent: { time: number; range: number } | null // for one that reports no height
}
export interface Scan {
  rule: Rule
  near: { range: number; height: number } // one that is no threat but close: 6 NM and 1,200 ft on both units
  reach: { range: number; height: number } // the furthest heard
  most: number // shown at once
}
export type Level = 'advisory' | 'near' | 'other'
export interface Contact {
  identifier: string
  level: Level
  place: Place
  distance: number
  bearing: number // true
  relative: number // from the nose, right positive
  height: number | null // above this aircraft, or null where it does not say
  trend: -1 | 0 | 1 // climbing or descending faster than 500 ft/min
  track: number | null
  speed: number
  category?: string
}
const TREND = (500 * FOOT) / 60
const HOLD = 8 // s an advisory stands once given

// Watch is when each advisory was last due.
export type Watch = Map<string, number>

// threat is whether an aircraft is one to warn of.
export function threat(own: Own, other: Other, rule: Rule): boolean {
  const g = geodesic(own.place, other.place)
  const component = (speed: number, track: number) => speed * Math.cos(track - g.bearing)
  // how fast the two close along the line between them
  const closing = component(own.speed, own.track) - (other.track === null ? 0 : component(other.speed, other.track))
  const time = closing > 0 ? g.distance / closing : Infinity
  if (!other.altitude) return !!rule.silent && (time < rule.silent.time || g.distance < rule.silent.range)
  const apart = other.place.altitude - own.place.altitude, gap = Math.abs(apart)
  const meeting = (own.climb - other.climb) * Math.sign(apart || 1)
  const vertical = meeting > 0 ? gap / meeting : Infinity
  return (time < rule.time && (vertical < rule.time || gap < rule.height)) || (g.distance < rule.range && gap < rule.height)
}

// scan is every aircraft heard, the greatest threat first.
export function scan(state: Watch, own: Own, others: readonly Other[], how: Scan, now: number): Contact[] {
  const out: Contact[] = []
  const heard = new Set<string>()
  for (const other of others) {
    const g = geodesic(own.place, other.place)
    const height = other.place.altitude - own.place.altitude
    if (g.distance > how.reach.range || (other.altitude && Math.abs(height) > how.reach.height)) continue
    heard.add(other.identifier)
    if (threat(own, other, how.rule)) state.set(other.identifier, now)
    const last = state.get(other.identifier)
    const level: Level = last !== undefined && now - last < HOLD ? 'advisory' : g.distance <= how.near.range && (!other.altitude || Math.abs(height) <= how.near.height) ? 'near' : 'other'
    out.push({
      identifier: other.identifier,
      level,
      place: other.place,
      distance: g.distance,
      bearing: g.bearing,
      relative: signed(g.bearing - own.heading),
      height: other.altitude ? height : null,
      trend: !other.altitude || Math.abs(other.climb) < TREND ? 0 : other.climb > 0 ? 1 : -1,
      track: other.track,
      speed: other.speed,
      category: other.category,
    })
  }
  for (const key of state.keys()) if (!heard.has(key)) state.delete(key)
  const rank = { advisory: 0, near: 1, other: 2 }
  return out.sort((a, b) => rank[a.level] - rank[b.level] || a.distance - b.distance).slice(0, how.most)
}

// Sighting is what is said of a new advisory: which way by the clock, whether above or below, and how many miles.
export interface Sighting {
  clock: number // 1 to 12
  height: 'high' | 'low' | 'same' | null
  miles: number // whole ones, 0 for under one, 11 for over ten
}
export function sighting(contact: Contact): Sighting {
  const hour = Math.round(turned(contact.relative) / (Math.PI / 6)) % 12
  const miles = contact.distance / MILE
  return { clock: hour === 0 ? 12 : hour, height: contact.height === null ? null : Math.abs(contact.height) <= 200 * FOOT ? 'same' : contact.height > 0 ? 'high' : 'low', miles: miles < 1 ? 0 : miles > 10 ? 11 : Math.round(miles) }
}
