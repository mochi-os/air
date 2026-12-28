// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Creating a user waypoint and changing one (3-66 to 3-71): its name and comment, where it
// is by position, by a radial and distance or by two radials, and whether it is an airport.

import { destination, geodesic, type Place } from '../../earth'
import { box, D, INK, MILE } from '../paint'
import { key, type Widget, words, zone } from '../touch'
import * as units from '../units'
import { pick } from './finder'
import { choose, confirm, PAGE, quit, setting, type Sheet, toggle } from './frame'
import { position } from './grid'
import { picture } from './icons'
import { coordinates, letters } from './keypad'
import { amount, keyed } from './measures'
import { bearing, degrees } from './patterns'
import { ask, type Desk, leave, type Making, open, type Own, owned, type Page, record, remember, type Spot, spot, top, type Unit } from './state'
import { MANY, portrait } from './waypoints'

const WAYS = { both: 'Radial/Radial', radial: 'Radial/Distance', place: 'LAT/LON' }
// free is the next name of a kind that none has yet: USR000 and on, or A000 for an airport (3-67).
export function free(u: Unit, letters: string): string {
  for (let n = 0; n < 1000; n++) { const name = `${letters}${String(n).padStart(3, '0')}`; if (!u.own.some((o) => o.name === name)) return name }
  return ''
}
type Vector = [number, number, number]
const vector = (p: Place): Vector => [Math.cos(p.latitude) * Math.cos(p.longitude), Math.cos(p.latitude) * Math.sin(p.longitude), Math.sin(p.latitude)]
const across = (a: Vector, b: Vector): Vector => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
// crossing is where two radials meet, ahead along both.
export function crossing(a: Place, radial: number, b: Place, other: number): Place | null {
  const line = (p: Place, way: number): Vector => across(vector(p), vector(destination(p, way, 100 * MILE)))
  const v = across(line(a, radial), line(b, other)), size = Math.hypot(...v)
  if (size < 1e-7) return null
  for (const way of [1, -1]) {
    const at = { latitude: Math.asin((way * v[2]) / size), longitude: Math.atan2(way * v[1], way * v[0]), altitude: 0 }, off = (p: Place, r: number): number => { const g = geodesic(p, at); return Math.cos(g.bearing - r) }
    if (off(a, radial) > 0.9 && off(b, other) > 0.9 && geodesic(a, at).distance < 1000 * MILE) return at
  }
  return null
}
export const placed = (m: Making): Place | null => (m.way === 'place' ? m.place : !m.first ? null : m.way === 'radial' ? destination(m.first.place, m.radial, m.distance) : m.second ? crossing(m.first.place, m.radial, m.second.place, m.cross) : null)
// north is what a station's radials are reckoned from: its own setting, or the variation here where it has none.
const north = (d: Desk, p: Spot | null): number => { const r = p ? record(d, p) : null; return r && 'ranging' in r ? r.variation : d.s.variation }
const three = (d: Desk, p: Spot | null, radial: number): string => String(Math.round((((radial - north(d, p)) / D) % 360 + 360) % 360) || 360).padStart(3, '0')
// worded is the comment the unit writes where the pilot gives none (3-69).
export function worded(d: Desk, m: Making): string {
  const p = placed(m), deep = (angle: number): number => Math.trunc(Math.abs(angle) / D + 1e-9)
  if (m.way === 'both' && m.first && m.second) return `${m.first.name}${three(d, m.first, m.radial)} / ${m.second.name}${three(d, m.second, m.cross)}`
  if (m.way === 'radial' && m.first) return `${m.first.name}${three(d, m.first, m.radial)} / ${Math.round(m.distance / MILE)}`
  return p ? `${p.latitude < 0 ? 'S' : 'N'}${deep(p.latitude)} ${p.longitude < 0 ? 'W' : 'E'}${deep(p.longitude)}` : ''
}
function begun(d: Desk, p: Page): Making {
  const { u, s } = d, old = u.own.find((o) => o.name === p.about.name), at = p.about.spot?.place ?? s.flight.place
  return old ? { name: old.name, words: old.words, way: 'place', place: old.place, first: null, radial: 0, distance: 0, second: null, cross: 0, temporary: old.temporary, field: old.field, old: old.name }
    : { name: free(u, 'USR'), words: null, way: 'place', place: { ...at }, first: null, radial: 0, distance: 10 * MILE, second: null, cross: 0, temporary: false, field: null, old: null }
}
export function create(d: Desk, p: Page): Sheet {
  const { u } = d
  if (!u.making || p.about.source !== 'begun') { u.making = begun(d, p); p.about = { ...p.about, source: 'begun' } }
  const m = u.making, set = u.settings, at = placed(m), shut = quit(d), title = m.old === null ? 'Create User Waypoint' : 'Edit User Waypoint', reference = (which: 'first' | 'second'): Sheet => pick(d, { title: 'Reference Waypoint', leave: shut, done: (o) => { m[which] = o; shut() } })
  const angle = (which: 'radial' | 'cross', from: Spot | null): Sheet => bearing(d, 'Radial', (v) => { m[which] = v - units.north(d.s.variation, set.units) + north(d, from) }, shut)
  const save = (): void => {
    if (!at) { p.ask = 'nowhere'; return }
    if (m.old === null && u.own.length >= MANY) { p.ask = 'full'; return }
    const made: Own = { name: m.name, words: m.words ?? worded(d, m), place: { ...at, altitude: m.field ? m.place.altitude : 0 }, temporary: m.temporary, field: m.field }
    u.own = m.old === null ? [...u.own, made] : u.own.map((o) => (o.name === m.old ? made : o))
    if (m.old !== null) u.recent = u.recent.filter((o) => o.kind !== 'user' || o.name !== m.old)
    remember(u, owned(made))
    u.making = null
    u.chart.pointer = null
    leave(d)
    const under = top(u)
    if (under.name === 'waypoint') under.about = { kind: 'user', spot: owned(made) }
    else open(d, 'waypoint', { kind: 'user', spot: owned(made) })
  }
  switch (p.ask) {
    case 'name': return { ...letters(d, { title: 'User Identifier', most: 6, done: (text) => { if (!text) u.typed.wrong = 'Enter an identifier.'; else if (u.own.some((o) => o.name === text && o.name !== m.old)) u.typed.wrong = 'That identifier is already in use.'; else { m.name = text; shut() } } }), back: shut }
    case 'words': return { ...letters(d, { title: 'Comment', most: 25, words: true, done: (text) => { m.words = text || null; shut() } }), back: shut }
    case 'place': return coordinates(d, { title: 'Latitude/Longitude', shut, done: (latitude, longitude) => { m.place = { ...m.place, latitude, longitude } } })
    case 'first': case 'second': return reference(p.ask)
    case 'radial': return angle('radial', m.first)
    case 'cross': return angle('cross', m.second)
    case 'distance': return amount(d, 'distance', { title: 'Distance', places: 1, most: 4, top: 999 * MILE, shut, done: (v) => { m.distance = v } })
    case 'elevation': return amount(d, 'altitude', { title: 'Elevation', most: 5, least: -500, top: 9000, negative: true, shut, done: (v) => { m.place = { ...m.place, altitude: v } } })
    case 'draw': {
      const area = { x: PAGE.x, y: 44, w: PAGE.w, h: PAGE.h - 44 }, view = portrait(d, { ...spot({ kind: 'fix', identifier: m.name, region: '', name: '', place: at ?? d.s.flight.place }), kind: 'user' }, area, 170), here = u.charts.info.middle
      return {
        title: `Graphical Edit – ${m.name}`, sign: 'user', picture: view.picture, zoom: view.zoom, back: shut, widgets: [view.hand, zone(area.x + area.w / 2 - 14, area.y + area.h / 2 - 14, 28, 28, { paint: (c) => picture(c, 'user', 14, 14, 24) }), zone(area.x + area.w / 2 - 70, area.y + area.h / 2 - 46, 140, 28, { paint: (c) => { box(c, 0, 0, 140, 28, 4, 'rgba(0,0,0,0.75)'); c.fillStyle = INK.white } }), words(area.x + area.w / 2, area.y + area.h / 2 - 32, m.name, 21, { align: 'center' }), key(PAGE.x + PAGE.w / 2 - 110, PAGE.h - 76, 220, 70, 'Done', () => { if (here) { m.way = 'place'; m.place = { ...here, altitude: m.place.altitude } } shut() }, { size: 27 })],
      }
    }
  }
  const x = PAGE.x + 6, gap = 8, wide = (PAGE.w - 12 - 3 * gap) / 4, column = (n: number): number => x + n * (wide + gap), y = (row: number): number => 50 + row * 94, high = 86, lines = at ? position(at, set.form) : ['_ __°__.__\'', '____°__.__\'']
  const from = (o: Spot | null, which: 'first' | 'second', row: number): Widget => setting(column(1), y(row), wide, high, `Reference${m.way === 'both' ? (which === 'first' ? ' 1' : ' 2') : ''}`, o?.name ?? '______', () => ask(d, which)), radial = (o: Spot | null, which: 'radial' | 'cross', row: number): Widget => setting(column(2), y(row), wide, high, `Radial${m.way === 'both' ? (which === 'radial' ? ' 1' : ' 2') : ''}`, o ? `${three(d, o, m[which])}°` : '___°', o ? () => ask(d, which, degrees(d, m[which] - north(d, o) + units.north(d.s.variation, set.units))) : null)
  return {
    title, sign: 'create', over: p.ask === 'way' ? choose(d, 'Position', (['both', 'radial', 'place'] as const).map((k) => [WAYS[k], k] as const), m.way, (k) => { if (k === 'place' && at) m.place = { ...at, altitude: m.place.altitude }; m.way = k }) : p.ask === 'nowhere' ? confirm(d, 'The position is not complete.', null) : p.ask === 'full' ? confirm(d, 'Unable to create user waypoint\nMaximum number reached', null) : null,
    widgets: [
      setting(column(0), y(0), wide, high, 'User Identifier', m.name, () => ask(d, 'name', m.name)), setting(column(1), y(0), wide * 2 + gap, high, 'Comment', m.words ?? worded(d, m), () => ask(d, 'words', m.words ?? '')), toggle(column(3), y(0), wide, high, 'Airport', !!m.field, () => { const named = m.name === free(u, m.field ? 'A' : 'USR'); m.field = m.field ? null : { length: 0, surface: 'hard', bearing: 0 }; if (named && m.old === null) m.name = free(u, m.field ? 'A' : 'USR') }),
      setting(column(0), y(1), wide, high, 'Position', WAYS[m.way], () => ask(d, 'way')),
      ...(m.way === 'place' ? [setting(column(1), y(1), wide * 2 + gap, high, 'Latitude/Longitude', lines.join('  '), () => ask(d, 'place'))] : [from(m.first, 'first', 1), radial(m.first, 'radial', 1), ...(m.way === 'radial' ? [setting(column(3), y(1), wide, high, 'Distance', units.distance(m.distance, set.units), () => ask(d, 'distance', keyed(d, 'distance', m.distance, 1)))] : [from(m.second, 'second', 2), radial(m.second, 'cross', 2)])]),
      setting(column(0), y(3), wide, high, 'Elevation', units.altitude(m.field ? m.place.altitude : null, set.units), m.field ? () => ask(d, 'elevation', keyed(d, 'altitude', m.place.altitude)) : null), toggle(column(1), y(3), wide, high, 'Temporary', m.temporary, () => { m.temporary = !m.temporary }), key(column(2), y(3), wide, high, 'Graphical Edit', () => { u.charts.info.middle = at ? { ...at } : null; ask(d, 'draw') }, { size: 23 }), key(column(3), y(3), wide, high, m.old === null ? 'Create' : 'Save', save, { size: 27 }),
      words(PAGE.x + 16, 455, 'Position:', 19, { ink: INK.label }), words(PAGE.x + 110, 455, lines.join('  '), 24),
    ],
  }
}
