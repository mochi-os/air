// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Choosing a waypoint (3-62 to 3-65): by its letters, with the rest filled in and
// FastFind's guess beside them, or from the lists behind the Find key - those looked at
// lately, the nearest, the flight plan's, the pilot's own, and a search of the names of
// fields and cities.

import { geodesic, type Place } from '../../earth'
import { FAR, type Kind, KINDS } from '../../garmin/database'
import { route } from '../../garmin/plan'
import { INK, write } from '../paint'
import { key, type Layout, type Widget, words } from '../touch'
import { choose, identity, item, list, off, pane, type Sheet, slide, tabs, trimmed } from './frame'
import { mark } from './icons'
import { letters } from './keypad'
import { type Desk, entered, owned, remember, type Spot, spot, typed } from './state'
import { naturally } from './words'

export type Sort = Kind | 'user'
const LIFE = 30 // s a list stands before it is worked out again
// kept is a list that costs something to work out, worked out again only once it is old.
export function kept(d: Desk, name: string, make: () => Spot[], life = LIFE): Spot[] {
  const { near } = d.u, had = near[name]
  if (had && d.s.time - had.time < life && had.time <= d.s.time) return had.spots
  for (const k of Object.keys(near)) if (d.s.time - near[k].time > LIFE) delete near[k]
  near[name] = { time: d.s.time, spots: make() }
  return near[name].spots
}
export const FILTERS: Record<string, readonly Sort[]> = { All: [...KINDS, 'user'], Airport: ['airport', 'heliport'], INT: ['fix'], VOR: ['vor', 'dme'], NDB: ['ndb'], User: ['user'] }
// nearest is what lies near of some kinds, the closest first: 25 within 200 NM.
export function nearest(d: Desk, sorts: readonly Sort[], from: Place = d.s.flight.place, most = 25): Spot[] {
  const square = (radians: number): number => Math.round(radians * 3000) // about a mile
  return kept(d, `near ${sorts.join()} ${square(from.latitude)} ${square(from.longitude)} ${most}`, () => {
    const kinds = sorts.filter((k): k is Kind => k !== 'user'), found = kinds.length ? (d.w.database?.nearest(from, kinds, most) ?? []).map((f) => ({ spot: spot(f.record), distance: f.distance })) : []
    const own = sorts.includes('user') ? d.u.own.map((o) => ({ spot: owned(o), distance: geodesic(from, o.place).distance })).filter((o) => o.distance < FAR) : []
    return [...found, ...own].sort((a, b) => a.distance - b.distance).slice(0, most).map((f) => f.spot)
  })
}
// sought is every waypoint a name may mean, the pilot's own first.
export const sought = (d: Desk, text: string, sorts: readonly Sort[], from: Place = d.s.flight.place): Spot[] => (!text ? [] : kept(d, `sought ${text} ${sorts.join()}`, () => [
  ...(sorts.includes('user') ? d.u.own.filter((o) => o.name.startsWith(text)).map(owned) : []), ...(d.w.database?.search(text, from, sorts.filter((k): k is Kind => k !== 'user'), 60) ?? []).map(entered),
]))
// planned is each waypoint of the flight plan, once.
export function planned(d: Desk): Spot[] {
  const out: Spot[] = []
  for (const l of route(d.s.navigator.plan)) if (l.place && l.name && !out.some((o) => o.name === l.name && geodesic(o.place, l.place!).distance < 100)) out.push({ kind: l.kind as Spot['kind'], name: l.name, title: '', region: l.region, place: l.place })
  return out.map((o) => named(d, o))
}
// named is a place of the plan as the record it came from has it, where there is one.
export function named(d: Desk, o: Spot): Spot {
  const own = d.u.own.find((w) => w.name === o.name)
  if (own && geodesic(own.place, o.place).distance < 100) return owned(own)
  const found = kept(d, `named ${o.name} ${o.region}`, () => (d.w.database?.named(o.name, o.place) ?? []).slice(0, 1).map(entered))[0]
  return found && geodesic(found.place, o.place).distance < 3000 ? { ...found, place: { ...found.place, altitude: o.place.altitude } } : { ...o, kind: 'point' }
}

// row is a waypoint in a list: its key, and how far off it lies and which way.
export function row(d: Desk, p: Spot, y: number, wide: number, press: () => void, high = 74): Widget[] {
  const g = geodesic(d.s.flight.place, p.place), far = Math.min(300, wide * 0.45)
  return [identity(d, 2, y, wide - far - 8, high, p, press), ...off(d, wide - far + 4, y + high / 2, g.distance, g.bearing, 24, 110)]
}
export const rows = (d: Desk, spots: readonly Spot[], wide: number, press: (p: Spot) => void): Widget[] => spots.flatMap((p, i) => row(d, p, i * 80 + 2, wide, () => press(p)))

export interface Pick { title?: string; sorts?: readonly Sort[]; done: (p: Spot) => void; leave: () => void; from?: Place }
const TABS = ['Recent', 'Nearest', 'Flight Plan', 'User', 'Search Name', 'Search City'] as const
export function pick(d: Desk, o: Pick): Sheet {
  const t = d.u.typed, sorts = o.sorts ?? FILTERS.All, done = (p: Spot): void => { d.u.typed = typed(); remember(d.u, p); o.done(p) }
  if (t.finding) return find(d, { ...o, sorts, done })
  const found = sought(d, t.text, sorts, o.from), whole = found.filter((p) => p.name === t.text), first = found.length ? kept(d, `first ${t.text} ${sorts.join()}`, () => [[...found].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0))[0]])[0] : undefined
  const sheet = letters(d, {
    title: o.title ?? 'Waypoint Identifier', most: 6, fill: t.fresh || !first ? '' : first.name.slice(t.text.length), under: !t.text ? '' : !found.length ? 'No matches found' : whole.length > 1 || (!whole.length && found.filter((p) => p.name === first!.name).length > 1) ? 'Duplicates found' : trimmed((whole[0] ?? first!).title || (whole[0] ?? first!).region, 30),
    mark: found.length ? (c, x, y) => mark(c, d, whole[0] ?? first!, x + 14, y, 26) : undefined,
    quick: quick(d, found[0] ?? null, done),
    done: (text) => {
      const name = found.some((p) => p.name === text) ? text : t.fresh ? text : (first?.name ?? text), all = found.filter((p) => p.name === name)
      if (!all.length) t.wrong = text ? 'No matches found.' : 'Enter a waypoint identifier.'
      else if (all.length > 1) t.several = all
      else done(all[0])
    },
  })
  const several = t.several.length ? { ...duplicates(d, t.several, done), shut: () => { t.several = [] } } : null
  return { ...sheet, hint: 'Wpt Ident / Psh Enter', first: { words: 'Find', sign: 'lens', press: () => { t.finding = true } }, back: o.leave, over: several ?? sheet.over }
}
const duplicates = (d: Desk, all: readonly Spot[], done: (p: Spot) => void): Layout => slide(d, 'Duplicates Found', [{ columns: 1, high: 70, items: all.slice(0, 20).map((p) => item(`${p.name}  ${trimmed(p.title || p.region, 30)}  ${p.region}`, () => done(p), { size: 25 })) }])
const quick = (d: Desk, p: Spot | null, done: (p: Spot) => void): Widget => key(0, 0, 10, 10, '', p ? () => done(p) : null, {
  name: 'quick', paint: (c) => {
    write(c, 'FastFind', 112, 14, 19, INK.label, 'center')
    write(c, p ? p.name : '______', 12, 48, 32, p ? INK.cyan : INK.dim)
    write(c, p ? trimmed(p.title || p.region, 20) : 'No suggestion', 12, 82, 20, p ? INK.white : INK.dim)
    if (p) mark(c, d, p, 198, 48, 26)
  },
})
// find is the pages behind the Find key.
export function find(d: Desk, o: Pick & { sorts: readonly Sort[] }): Sheet {
  const t = d.u.typed, x = 134, y = 48, w = 814, h = 432, side = 128, inner = { x: x + side + 12, y: y + 8, w: w - side - 24, h: h - 16 }, head = 78
  if (t.asking) {
    const which = t.asking
    return { ...letters(d, { title: which === 'name' ? 'Search Facility Name' : 'Search City Name', most: 24, words: true, done: (text) => { t.query[which] = text; t.asking = '' } }), back: () => { t.asking = '' } }
  }
  const within = FILTERS[t.filter] ?? FILTERS.All, fits = o.sorts.filter((k) => within.includes(k)), search = t.tab === 'Search Name' || t.tab === 'Search City', which = t.tab === 'Search Name' ? 'name' : 'city', query = t.query[which]
  const spots = ((): Spot[] => {
    const may = (p: Spot): boolean => p.kind === 'point' || o.sorts.includes(p.kind as Sort)
    switch (t.tab) {
      case 'Recent': return d.u.recent.filter(may)
      case 'Nearest': return nearest(d, fits)
      case 'Flight Plan': return planned(d).filter(may)
      case 'User': return o.sorts.includes('user') ? [...d.u.own].sort((a, b) => naturally(a.name, b.name)).map(owned) : []
      case 'Search Name': return query ? kept(d, `title ${query}`, () => (d.w.database?.titled(query, d.s.flight.place, 60) ?? []).filter((e) => e.kind !== 'fix').map(entered)).filter(may) : []
      default: return query ? kept(d, `city ${query}`, () => (d.w.database?.within(d.s.flight.place, FAR, ['airport', 'heliport']) ?? []).filter((f) => 'city' in f.record && f.record.city.toUpperCase().includes(query)).slice(0, 60).map((f) => spot(f.record))).filter(may) : []
    }
  })()
  const extra = search || t.tab === 'Nearest', top = inner.y + (extra ? head : 0)
  const widgets: Widget[] = [pane(x + side, y, w - side - 2, h), ...tabs(TABS.map((name) => ({ name })), t.tab, (name) => { t.tab = name; delete d.u.touching.scroll.find }, x + 2, y + 2, side, h - 4)]
  if (search) widgets.push(key(inner.x + 60, inner.y, inner.w - 120, head - 8, which === 'name' ? 'Search Facility Name' : 'Search City Name', () => { t.asking = which; t.text = query; t.fresh = true; t.at = query.length }, { value: query || '________', size: 20, large: 26 }))
  if (t.tab === 'Nearest') widgets.push(key(inner.x + inner.w - 220, inner.y, 210, head - 8, 'Filter', () => { t.choosing = true; delete d.u.touching.scroll.choose }, { value: t.filter, size: 20, large: 26 }))
  if (!spots.length) widgets.push(words(inner.x + inner.w / 2, top + 90, search && !query ? '' : !d.w.database ? 'No Navigation Database' : t.tab === 'Nearest' ? 'None within 200 NM' : 'No Waypoints', 25, { align: 'center', ink: INK.grey }))
  return {
    title: `Find ${t.tab === 'Search Name' ? 'by Facility Name' : t.tab === 'Search City' ? 'by City' : t.tab === 'User' ? 'User Waypoints' : t.tab === 'Flight Plan' ? 'Flight Plan Waypoints' : `${t.tab} Waypoints`}`, sign: 'lens', widgets,
    lists: spots.length ? [list(d, 'find', inner.x, top, inner.w, inner.y + inner.h - top, rows(d, spots, inner.w - 12, o.done))] : [], back: () => { t.finding = false },
    over: t.choosing ? choose(d, 'Select Filter', Object.keys(FILTERS).filter((k) => k === 'All' || FILTERS[k].some((sort) => o.sorts.includes(sort))).map((k) => [k, k] as const), t.filter, (k) => { t.filter = k }, 400, () => { t.choosing = false }) : null,
  }
}
