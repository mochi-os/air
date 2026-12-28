// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The second radio's searches for a frequency (190-02766-02 Rev C, 3-16 and 4-7): what
// each category lists, and whose a frequency is.

import type { Airport, Beacon, Database } from '../../garmin/database'
import type { Band } from '../channel'
import { MILE } from '../paint'
import { lookup, type Station, type Suite, type World } from '../suite'
import type { Item, Unit } from './state'

export const CATEGORIES: Record<Band, readonly string[]> = { com: ['Recent', 'User', 'Database', 'Nearest APT', 'Nearest ARTCC', 'Nearest FSS', 'Nearest WX'], nav: ['Recent', 'User', 'Database', 'Nearest VOR', 'Nearest LOC'] }
export const MOST = 20 // of any category, within 200 NM
const REACH = 200 * MILE
const SHORT: Record<string, string> = { TOWER: 'TWR', GROUND: 'GND', CLEARANCE: 'CLR', APPROACH: 'APP', DEPARTURE: 'DEP', CENTER: 'CTR', RADIO: 'RDO' }
export const brief = (use: string): string => use.replace(/[A-Z]+/g, (x) => SHORT[x] ?? x)
const hertz = (megahertz: number) => Math.round(megahertz * 1e6)
const KINDS: Record<string, RegExp> = { 'Nearest ARTCC': /CENTER|ARTCC/, 'Nearest FSS': /FSS|RADIO/, 'Nearest WX': /ATIS|AWOS|ASOS|WEATHER|WX/ }

const speaks = (a: Airport): Station[] => a.frequencies.filter((f) => f.use !== 'ILS' && f.value >= 118 && f.value < 137).map((f) => ({ band: 'com', frequency: hertz(f.value), name: f.use }))
const lands = (a: Airport): Station[] => a.frequencies.filter((f) => f.use === 'ILS' && f.value >= 108 && f.value < 118).map((f) => ({ band: 'nav', frequency: hertz(f.value), name: `ILS ${f.name}` }))
// stations is every frequency a waypoint has of a band.
export function stations(record: Airport | Beacon | { kind: 'fix' }, band: Band): Station[] {
  if (record.kind === 'airport' || record.kind === 'heliport') return band === 'com' ? speaks(record) : lands(record)
  if (record.kind === 'vor' || record.kind === 'dme') return band === 'nav' ? [{ band, frequency: hertz(record.frequency), name: 'VOR' }] : []
  return []
}
// list is what a category holds, or why it holds nothing.
export function list(s: Suite, w: World, band: Band, category: string): { error: string | null; items: Item[] } {
  const own = (x: Station): Item => ({ title: x.name, words: '', distance: null, bearing: null, stations: [x] })
  if (category === 'Recent') return { error: null, items: s.radio.recent.filter((x) => x.band === band).slice(0, MOST).map((x) => { const at = whose(s, w, band, x.frequency); return own({ ...x, name: x.name || (at ? `${at.name} ${brief(at.use)}`.trim() : '') }) }) }
  if (category === 'User') return { error: null, items: s.radio.own.filter((x) => x.band === band).slice(0, MOST).map(own) }
  if (!w.database) return { error: 'No database\npresent', items: [] }
  if (category === 'Database') return { error: null, items: [] }
  const items: Item[] = [], here = s.flight.place
  if (category === 'Nearest VOR') for (const x of w.database.nearest(here, ['vor'], MOST, REACH)) items.push({ title: x.record.identifier, words: x.record.name, distance: x.distance, bearing: x.bearing, stations: stations(x.record, 'nav') })
  else
    for (const x of w.database.nearest(here, ['airport', 'heliport'], 200, REACH)) {
      const a = x.record as Airport, all = category === 'Nearest LOC' ? lands(a) : speaks(a).filter((f) => !KINDS[category] || KINDS[category].test(f.name))
      const at = { title: a.identifier, words: a.name, distance: x.distance, bearing: x.bearing }
      if (category === 'Nearest APT') { if (all.length) items.push({ ...at, stations: all }) } else for (const one of all) items.push({ ...at, words: one.name, stations: [one] })
      if (items.length >= MOST) break
    }
  return { error: null, items: items.slice(0, MOST) }
}
// looked is a category's list, made afresh every two seconds.
export function looked(u: Unit, s: Suite, w: World, band: Band): Unit['found'] {
  const name = `${band} ${CATEGORIES[band][u.searched[band]]}`
  if (u.found.name !== name || s.time - u.found.time > 2 || s.time < u.found.time) u.found = { name, time: s.time, ...list(s, w, band, CATEGORIES[band][u.searched[band]]) }
  return u.found
}
// identified is the waypoint an identifier names that has a frequency of the band, the nearest where there are several.
export function identified(database: Database, s: Suite, band: Band, identifier: string): Item | null {
  for (const entry of database.named(identifier, s.flight.place)) {
    const record = database.waypoint(entry), all = record ? stations(record, band) : []
    if (record && all.length) return { title: record.identifier, words: record.name, distance: null, bearing: null, stations: all }
  }
  return null
}
// whose is the facility a frequency is, nearest to the aircraft: from the database by where it is, then from the pilot's own names (3-21). It needs no reception.
export function whose(s: Suite, w: World, band: Band, frequency: number): { name: string; use: string } | null {
  if (band === 'com') return lookup(s, w, 'com', frequency)
  for (const x of w.database?.within(s.flight.place, REACH, ['vor', 'dme', 'airport']) ?? []) {
    const one = stations(x.record as Airport | Beacon, 'nav').find((f) => f.frequency === frequency)
    if (one) return { name: x.record.identifier, use: one.name.split(' ')[0] }
  }
  return s.radio.own.some((x) => x.band === 'nav' && x.frequency === frequency) ? { name: 'FARM', use: 'VOR' } : null // the pilot's own go by this (4-4)
}
