// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The waypoints' own pages (3-57 to 3-65): what is known of an airport, a fix, a beacon or
// a waypoint of the pilot's, with the ground about it on a map, and the lists of those he
// has made and of those a name or a city finds.

import { geodesic } from '../../earth'
import type { Airport } from '../../garmin/database'
import { route } from '../../garmin/plan'
import { scale as step } from '../chart'
import { box, type Context, D, INK } from '../paint'
import { key, type Layout, panel, type Widget, words, zone } from '../touch'
import * as units from '../units'
import { loading, planned } from './editing'
import { find, nearest, pick, rows, type Sort } from './finder'
import { choose, confirm, identity, item, label, list, off, PAGE, pane, quit, type Sheet, slide, tabs, trimmed } from './frame'
import { position } from './grid'
import { kindred } from './map'
import { type Area, chart, hand } from './mapping'
import { brief, service } from './procedures'
import { offer, offered, station, written } from './radios'
import { airport, ask, type Desk, leave, open, type Own, owned, type Page, record, remember, type Spot, typed } from './state'
import { naturally } from './words'

export const SORTS: Record<string, { title: string; sorts: readonly Sort[] }> = {
  airport: { title: 'Airport', sorts: ['airport', 'heliport'] }, fix: { title: 'INT', sorts: ['fix'] }, vor: { title: 'VOR', sorts: ['vor', 'dme'] }, visual: { title: 'VRP', sorts: [] }, ndb: { title: 'NDB', sorts: ['ndb'] }, user: { title: 'User WPT', sorts: ['user'] },
}
export const MANY = 1000 // user waypoints it holds (3-66)
// flown is whether a user waypoint is on the way being flown, where it may be neither changed nor deleted (3-71).
export const flown = (d: Desk, o: Own): boolean => [...route(planned(d)), ...d.s.navigator.legs].some((l) => l.name === o.name && !!l.place && geodesic(l.place, o.place).distance < 100)
// portrait is the ground about a place, on a map the finger moves.
export function portrait(d: Desk, p: Spot, a: Area, ring = 150): { picture: (c: Context) => void; zoom: (way: number) => void; hand: Widget } {
  const m = d.u.charts.info
  return {
    zoom: (way) => step(m, d.s, way), hand: { ...hand(d, m, 'info', a), tap: undefined, move: (x, y) => { m.middle ??= { ...p.place }; hand(d, m, 'info', a).move!(x, y) } },
    picture: (c) => { chart(c, d, { ...m, middle: m.middle ?? p.place }, { ...a, key: 'info', ring, compass: 'off', north: { x: 44, y: 36 } }) },
  }
}

const HEADER = 94, UNDER = 50 + HEADER // the line every kind begins with: what it is, how far, and where
function header(d: Desk, spot: Spot | null): Widget[] {
  const g = spot ? geodesic(d.s.flight.place, spot.place) : null, set = d.u.settings, at = spot ? position(spot.place, set.form) : ['_ __°__.__\'', '____°__.__\''], x = PAGE.x + 6
  return [
    identity(d, x, 50, 330, 86, spot, () => ask(d, 'spot'), { none: '______' }), words(x + 352, 74, 'DIS:', 19, { ink: INK.label }), { ...words(x + 540, 74, '', 25, { align: 'right' }), value: units.distance(g?.distance ?? null, set.units) },
    words(x + 352, 112, 'BRG:', 19, { ink: INK.label }), ...(g ? off(d, x + 420, 112, g.distance, g.bearing, 25).slice(0, 1) : []), { ...words(x + 540, 112, '', 25, { align: 'right' }), value: units.angle(g?.bearing ?? null, d.s.variation, set.units) },
    ...at.map((r, i) => words(x + 796, 74 + i * 38, r, 25, { align: 'right' })),
  ]
}
// settled is what the page is on: what it was opened with, or the one of its kind looked at last, or the nearest.
function settled(d: Desk, p: Page): Spot | null {
  const kind = p.about.kind ?? 'airport'
  if (p.about.spot === undefined) p.about.spot = (kind === 'user' ? d.u.recent.find((o) => o.kind === 'user' && d.u.own.some((w) => w.name === o.name)) ?? (d.u.own.length ? owned(d.u.own[d.u.own.length - 1]) : null) : d.u.recent.find((o) => kindred(o) === kind) ?? nearest(d, SORTS[kind].sorts)[0]) ?? null
  const now = p.about.spot
  if (now?.kind === 'user') { const own = d.u.own.find((o) => o.name === now.name); return own ? owned(own) : (p.about.spot = null) }
  return now
}
export function waypoint(d: Desk, p: Page): Sheet {
  const { u } = d, kind = p.about.kind ?? 'airport', sort = SORTS[kind] ?? SORTS.airport, title = `Waypoint Info – ${sort.title}`
  const take = (o: Spot): void => { remember(u, o); p.about = { kind: kindred(o), spot: o }; p.ask = ''; u.charts.info.middle = null; loading(d, o, () => undefined) }
  if (p.ask.startsWith('list')) return owns(d, p, take)
  if (p.ask === 'spot') return pick(d, { sorts: sort.sorts, done: take, leave: quit(d) })
  const spot = settled(d, p)
  if (kind === 'airport') return field(d, p, spot, title)
  if (p.ask === 'preview' && spot) { const view = portrait(d, spot, { x: PAGE.x, y: 44, w: PAGE.w, h: PAGE.h - 44 }); return { title: `${spot.name} – ${sort.title}`, sign: kind, picture: view.picture, zoom: view.zoom, back: quit(d), widgets: [view.hand] } }
  return { title, sign: kind, widgets: [...header(d, spot), ...(kind === 'user' ? mine(d, spot) : facts(d, spot, kind)), ...foot(d, spot, kind)], over: over(d, p, spot) }
}
const over = (d: Desk, p: Page, spot: Spot | null): Layout | null => (p.ask === 'erase' && spot ? confirm(d, `Are you sure you want to delete\nthe user waypoint ${spot.name}?`, () => { d.u.own = d.u.own.filter((o) => o.name !== spot.name); d.u.recent = d.u.recent.filter((o) => o.kind !== 'user' || o.name !== spot.name); p.about = { kind: 'user' } }) : offered(d))
const place = (a: Airport | null, spot: Spot | null): string[] => (a ? [trimmed(a.city, 30), a.region] : [spot?.region ?? '']).filter(Boolean)
// near is the closest of another kind, as a beacon's or a fix's page has it (3-60, 3-61).
function near(d: Desk, x: number, y: number, name: string, spot: Spot | null, sorts: readonly Sort[]): Widget[] {
  const o = spot ? nearest(d, sorts, spot.place, 2).find((q) => q.name !== spot.name || q.kind !== spot.kind) : undefined, g = o && spot ? geodesic(spot.place, o.place) : null, set = d.u.settings.units
  return [words(x, y, name, 19, { ink: INK.label }), identity(d, x - 6, y + 18, 190, 62, o ? { ...o, title: '' } : null), { ...words(x + 300, y + 36, '', 24, { align: 'right' }), value: units.distance(g?.distance ?? null, set) }, { ...words(x + 300, y + 66, '', 24, { align: 'right' }), value: units.angle(g?.bearing ?? null, d.s.variation, set) }]
}
function facts(d: Desk, spot: Spot | null, kind: string): Widget[] {
  const r = spot ? record(d, spot) : null, beacon = r && 'frequency' in r && 'ranging' in r ? r : null, x = PAGE.x + 6, w = PAGE.w - 12, y = UNDER + 2, east = beacon ? Math.round(beacon.variation / D) : null
  const line = (row: number, name: string, value: string): Widget[] => label(x + 18, y + 158 + row * 38, name, value, 200, 23)
  return [
    panel(x, y, w, 246, { tint: INK.black }), words(x + 18, y + 24, 'Location', 19, { ink: INK.label }), ...(spot ? place(null, spot) : ['____']).map((t, i) => words(x + 18, y + 56 + i * 30, t, 24)),
    ...(kind === 'fix' ? near(d, x + 480, y + 24, 'Nearest VOR', spot, ['vor']) : kind === 'visual' ? near(d, x + 480, y + 24, 'Nearest VRP', null, []) : near(d, x + 480, y + 24, 'Nearest Airport', spot, ['airport', 'heliport'])),
    ...(kind === 'vor' ? [key(x + 250, y + 12, 190, 92, 'Frequency', beacon ? () => offer(d, { band: 'nav', frequency: Math.round(beacon.frequency * 1000) * 1000, name: `${beacon.identifier} VOR` }) : null, { value: beacon ? (Math.round(beacon.frequency * 100) / 100).toString().replace(/^(\d+)$/, '$1.').padEnd(6, '0') : '___.__', size: 20, large: 28 }), ...line(0, 'VOR Class:', '____'), ...line(1, 'Station Declination:', east === null ? '___°' : `${Math.abs(east)}°${east < 0 ? 'W' : 'E'}`)] : []),
    ...(kind === 'ndb' ? [words(x + 250, y + 24, 'Frequency', 19, { ink: INK.label }), words(x + 250, y + 62, beacon ? `${Math.round(beacon.frequency)}.0` : '____._', 30), ...line(0, 'Marker:', beacon ? 'None' : '____')] : []),
  ]
}
function mine(d: Desk, spot: Spot | null): Widget[] {
  const x = PAGE.x + 6, y = UNDER + 2, own = spot ? d.u.own.find((o) => o.name === spot.name) : undefined, vor = spot ? (nearest(d, ['vor', 'airport', 'heliport', 'ndb'], spot.place, 1)[0] ?? null) : null, g = vor && spot ? geodesic(vor.place, spot.place) : null, set = d.u.settings.units
  return [
    panel(x, y, PAGE.w - 12, 246, { tint: INK.black }), words(x + 18, y + 24, 'Reference', 19, { ink: INK.label }), identity(d, x + 12, y + 42, 210, 62, vor ? { ...vor, title: '' } : null), words(x + 250, y + 56, 'Radial', 18, { ink: INK.label }), { ...words(x + 440, y + 56, '', 24, { align: 'right' }), value: units.angle(g?.bearing ?? null, d.s.variation, set) }, words(x + 250, y + 90, 'Distance', 18, { ink: INK.label }), { ...words(x + 440, y + 90, '', 24, { align: 'right' }), value: units.distance(g?.distance ?? null, set) },
    ...label(x + 18, y + 150, 'Comment:', own?.words ?? '_________________________', 200, 23), ...label(x + 18, y + 186, 'Type:', own ? (own.field ? 'User Airport' : 'User Waypoint') + (own.temporary ? ' (Temporary)' : '') : '____', 200, 23), ...label(x + 18, y + 222, 'Waypoints Used:', `${d.u.own.length} of 1,000`, 200, 23),
    ...(own?.field ? label(x + 480, y + 56, 'Elevation:', units.altitude(own.place.altitude, set), 150, 23) : []),
  ]
}
// foot is the keys along the bottom. A map of the place is behind one, on this size of unit (3-59).
function foot(d: Desk, spot: Spot | null, kind: string): Widget[] {
  const y = 398, h = 82, x = PAGE.x + 6, wide = (PAGE.w - 12 - 30) / 4, seen = key(x, y, wide, h, 'Preview', spot ? () => { d.u.charts.info.middle = null; ask(d, 'preview') } : null, { sign: 'globe', size: 21 })
  if (kind !== 'user') return [seen]
  const own = spot ? d.u.own.find((o) => o.name === spot.name) : undefined, may = !!own && !flown(d, own)
  return [seen, key(x + wide + 10, y, wide, h, 'Edit', may ? () => open(d, 'create', { name: own!.name }) : null, { size: 25 }), key(x + 2 * (wide + 10), y, wide, h, 'View List', d.u.own.length ? () => ask(d, 'list') : null, { size: 25 }), key(x + 3 * (wide + 10), y, wide, h, 'Delete', may ? () => ask(d, 'erase') : null, { size: 25 })]
}
// owns is the list of all the pilot has made, the one page that has them (3-61, 3-72).
function owns(d: Desk, p: Page, take: (o: Spot) => void): Sheet {
  const { u } = d, how = p.tab || 'All', shown = [...u.own].filter((o) => how === 'All' || (how === 'Airport') === !!o.field).sort((a, b) => naturally(a.name, b.name)), back = (): void => { p.ask = 'list' }, w = PAGE.w - 28
  const windows = ((): Layout | null => {
    if (p.ask === 'list menu') return { ...slide(d, 'User Waypoints Menu', [{ columns: 2, high: 88, items: [item('Filter', () => ask(d, 'list filter'), { value: how, size: 20, large: 26 }), item('Delete All', shown.some((o) => !flown(d, o)) ? () => ask(d, 'list erase') : null)] }]), shut: back }
    if (p.ask === 'list filter') return choose(d, 'Select Filter', ['All', 'Basic', 'Airport'].map((k) => [k, k] as const), how, (k) => { p.tab = k }, 400, back)
    if (p.ask === 'list erase') { const over = confirm(d, `Are you sure you want to delete\n${how === 'All' ? 'all user waypoints' : how === 'Airport' ? 'all user airports' : 'all basic user waypoints'}?`, () => { u.own = u.own.filter((o) => !shown.includes(o) || flown(d, o)); p.about = { kind: 'user' }; p.ask = 'list' }); return { ...over, shut: back } }
    return null
  })()
  return {
    title: 'User Waypoints', sign: 'user', back: quit(d), menu: () => ask(d, 'list menu'), over: windows, widgets: [zone(PAGE.x + 6, 50, PAGE.w - 12, 430, { paint: (c) => box(c, 0, 0, PAGE.w - 12, 430, 5, INK.black, INK.edge, 1.4) }), ...(shown.length ? [] : [words(PAGE.x + PAGE.w / 2, 230, 'No User Waypoints', 25, { align: 'center', ink: INK.grey })])],
    lists: shown.length ? [list(d, 'own', PAGE.x + 14, 56, w, 418, rows(d, shown.map(owned), w - 12, take))] : [],
  }
}

// ---- an airport ----

const LEFT = ['Info', 'Preview', 'Procedures', 'Runways'], RIGHT = ['Frequencies', 'WX Data', 'NOTAMs', 'NRST VRPs'], SIDE = 122
const SURFACES: [RegExp, string][] = [[/ASPH|BIT|TAR/, 'Asphalt'], [/CONC|CEM/, 'Concrete'], [/WAT/, 'Water'], [/TURF|GRASS|SOD/, 'Turf'], [/GRVL|GRAV|CORAL/, 'Gravel'], [/DIRT|EARTH|CLAY|SAND/, 'Dirt'], [/HARD|PAVE|PEM|MAT|STEEL|METAL/, 'Hard'], [/SOFT|SNOW|ICE/, 'Soft']]
export const surfaced = (surface: string): string => SURFACES.find(([k]) => k.test(surface.toUpperCase()))?.[1] ?? (surface ? 'Unknown' : '____')
export const firm = (surface: string): 'hard' | 'soft' | 'water' => { const s = surfaced(surface); return s === 'Water' ? 'water' : ['Asphalt', 'Concrete', 'Hard'].includes(s) ? 'hard' : 'soft' }
const long = (metres: number, d: Desk): string => units.joined(units.altitude(metres, d.u.settings.units))
export function field(d: Desk, p: Page, spot: Spot | null, title: string): Sheet {
  const a = airport(d, spot), tab = p.tab || 'Info', { u } = d, area = { x: PAGE.x + SIDE, y: UNDER, w: PAGE.w - 2 * SIDE, h: PAGE.h - UNDER - 4 }, x = area.x + 18, y = area.y + 14, w = area.w - 24
  if (spot && !a) loading(d, spot, () => undefined)
  const view = tab === 'Preview' && spot ? portrait(d, spot, { x: area.x + 3, y: area.y + 3, w: area.w - 6, h: area.h - 6 }, 110) : null, set = (name: string): void => { p.tab = name; delete u.touching.scroll[`airport ${name}`]; if (name === 'Preview') u.charts.info.middle = null }
  const out: Widget[] = [...header(d, spot), view ? zone(area.x, area.y, area.w, area.h, { paint: (c) => box(c, 0, 0, area.w, area.h, 8, null, '#b9d3ee', 5) }) : pane(area.x, area.y, area.w, area.h), ...tabs(LEFT.map((name) => ({ name })), tab, set, PAGE.x + 2, area.y, SIDE - 2, area.h), ...tabs(RIGHT.map((name) => ({ name })), tab, set, area.x + area.w, area.y, SIDE - 2, area.h, 'right')]
  const none = (text: string): void => { out.push(words(area.x + area.w / 2, area.y + area.h / 2, text, 26, { align: 'center', ink: INK.grey })) }, body = (all: Widget[]): Sheet['lists'] => [list(d, `airport ${tab}`, area.x + 8, area.y + 8, area.w - 16, area.h - 16, all)]
  const sheet: Sheet = { title, sign: 'airport', widgets: out, picture: view?.picture, zoom: view?.zoom, over: offered(d) }
  if (view) out.push(view.hand)
  switch (tab) {
    case 'Info': {
      const best = a?.runways.reduce((m, r) => Math.max(m, r.length), 0) ?? 0
      out.push(words(x, y + 14, 'Location', 19, { ink: INK.label }), ...(a ? place(a, spot) : ['____']).map((t, i) => words(x, y + 46 + i * 32, t, 25)), ...label(x, y + 124, 'Elevation:', units.altitude(a?.place.altitude ?? null, u.settings.units), 220, 24), ...label(x, y + 164, 'Longest Runway:', best ? long(best, d) : '____', 220, 24), ...label(x, y + 204, 'Time Zone:', '____', 220, 24), ...label(x, y + 244, 'Fuel Available:', '____', 220, 24), ...label(x, y + 284, 'Use:', a ? (a.private ? 'Private' : 'Public') : '____', 220, 24))
      return sheet
    }
    case 'Procedures': {
      const all = [...(a?.procedures ?? [])].filter((o) => o.kind === 'approach').sort((m, n) => naturally(m.name, n.name))
      if (!all.length) { none(a ? 'No Approaches' : 'No Data'); return sheet }
      return { ...sheet, lists: body(all.map((o, i) => key(2, i * 80 + 2, w - 8, 74, [brief(o.name), service(o)].filter(Boolean).join(' '), () => open(d, 'procedure', { kind: 'approach', spot, name: o.name, source: '' }, o.runway), { size: 26 }))) }
    }
    case 'Runways': {
      const all = [...(a?.runways ?? []).map((r) => ({ name: r.ends.map((e) => e.name).join(' / '), r, pad: null })), ...(a?.pads ?? []).map((o) => ({ name: `Pad ${o.name}`, r: null, pad: o }))], one = all.find((o) => o.name === p.about.name) ?? all[0], big = one?.r ?? one?.pad
      if (!one || !big) { none(a ? 'No Runways' : 'No Data'); return sheet }
      out.push(key(x, y, 250, 84, 'Runway', all.length > 1 ? () => ask(d, 'runway') : null, { value: one.name, size: 20, large: 28 }), ...label(x, y + 120, 'Size:', `${long(big.length, d)} x ${long(big.width, d)}`, 210, 24), ...label(x, y + 162, 'Surface:', surfaced(big.surface), 210, 24), ...label(x, y + 204, 'Lighting:', one.r ? (one.r.lit ? 'Lighted' : 'None') : '____', 210, 24), ...label(x, y + 246, 'Traffic Pattern:', one.r ? one.r.ends.map((e) => `${e.name}: ____`).join('   ') : '____', 210, 24))
      return { ...sheet, over: p.ask === 'runway' ? choose(d, 'Select Runway', all.map((o) => [o.name, o.name] as const), one.name, (name) => { p.about = { ...p.about, name } }) : sheet.over }
    }
    case 'Frequencies': {
      const all = a ? a.frequencies.filter((f) => f.value >= 108 && f.value < 137) : []
      if (!all.length) { none(a ? 'No Frequencies' : 'No Data'); return sheet }
      return { ...sheet, lists: body(all.flatMap((f, i) => { const o = station(f, a!.identifier), mark = /CTAF|MULTICOM|UNICOM/.test(f.use.toUpperCase()) ? 'c' : /ATIS|ASOS|AWOS|AWIS|ILS|LOC|WX/.test(f.use.toUpperCase()) ? 'RX' : '', at = i * 80 + 2; return [panel(2, at, w - 192, 74, { tint: '#0b0e13', name: `use ${f.use} ${i}` }), words(18, at + 26, f.use, 25), words(18, at + 55, trimmed(f.name, 26), 18, { ink: INK.label }), words(w - 214, at + 37, mark, 23, { align: 'right', ink: INK.cyan }), key(w - 184, at, 176, 74, written(d, o), () => offer(d, o), { size: 28, name: `station ${o.name} ${o.frequency}` })] })) }
    }
    case 'NRST VRPs': none('None within 200 NM'); return sheet
    case 'Preview': return sheet
    default: none('No Data'); return sheet
  }
}

// ---- a search by name ----

// search is Search by Name and Search by City, as pages of their own (3-65).
export function search(d: Desk, p: Page): Sheet {
  const t = d.u.typed
  if (!t.finding) Object.assign(t, { finding: true, tab: p.tab || 'Search Name' })
  const made = find(d, { sorts: ['airport', 'heliport', 'vor', 'dme', 'ndb', 'fix', 'user'], leave: () => leave(d), done: (o) => { d.u.typed = typed(); remember(d.u, o); open(d, 'waypoint', { kind: kindred(o), spot: o }) } })
  return t.asking ? made : { ...made, back: () => leave(d) }
}
