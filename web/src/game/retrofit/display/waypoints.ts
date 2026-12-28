// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The waypoint pages: a field with its tabs, an intersection, a VOR, a visual reporting
// point and an NDB, the lists they are found in, and the window that sends a frequency
// from one of them to the navigator's radio.
// (190-01717-10 Rev U, 5-52 to 5-57.)

import { geodesic, type Place } from '../../earth'
import { type Airport, apart, type Beacon, type Entry, FAR, type Kind, type Runway, type Waypoint } from '../../garmin/database'
import { grade } from '../../garmin/map'
import { chart, RANGES } from '../chart'
import { box, type Context, D, decimals, INK, line, MILE, put, shape, width, write } from '../paint'
import { tune } from '../suite'
import { style } from '../symbols'
import { key, type Layout, type List, panel, type Widget, words, zone } from '../touch'
import { altitude, angle, distance } from '../units'
import { condition } from './utilities'
import { chosen as tabbed, foot, ground, list, pane, tabs } from './frame'
import { plot } from './legs'
import { open, page, recall, remember, type Room, shut, type Unit, visit } from './state'
import { type Choices, type Entries, type Menus, opens, setting, STRIP } from './windows'

export type Group = 'airport' | 'fix' | 'vor' | 'point' | 'ndb'
const GROUPS: Record<Group, { title: string; mark: string; kinds: Kind[] }> = {
  airport: { title: 'Airport', mark: 'medium', kinds: ['airport', 'heliport'] }, fix: { title: 'Intersection', mark: 'fix', kinds: ['fix'] }, vor: { title: 'VOR', mark: 'vor', kinds: ['vor', 'dme'] }, point: { title: 'VRP', mark: 'point', kinds: [] }, ndb: { title: 'NDB', mark: 'ndb', kinds: ['ndb'] },
}
export const grouped = (kind: Kind): Group => (kind === 'heliport' ? 'airport' : kind === 'dme' ? 'vor' : kind)
export const cased = (text: string): string => text.toLowerCase().replace(/(^|[\s/(-])[a-z]/g, (m) => m.toUpperCase())
const REGIONS: Record<string, string> = { K1: 'NW USA', K2: 'SW USA', K3: 'N CEN USA', K4: 'S CEN USA', K5: 'E CEN USA', K6: 'NE USA', K7: 'SE USA', PA: 'Alaska', PH: 'Hawaii', PM: 'Midway Is', PG: 'Guam', PK: 'Marshall Is', PW: 'Wake Is', P: 'Pacific', K: 'USA', AAL: 'Alaska', ACE: 'N CEN USA', AEA: 'E USA', AGL: 'N CEN USA', ANE: 'NE USA', ANM: 'NW USA', ASO: 'SE USA', ASW: 'S CEN USA', AWP: 'SW USA' }
export const region = (code: string): string => REGIONS[code] ?? code
// spelled is a place in degrees and minutes to the hundredth, as these pages have it (5-53).
export function spelled(p: { latitude: number; longitude: number }): [string, string] {
  const say = (value: number, sides: string, figures: number): string => { const all = Math.round((Math.abs(value) / D) * 6000), left = all % 6000; return `${sides[value < 0 ? 1 : 0]}${figures > 2 ? '' : ' '}${String(Math.floor(all / 6000)).padStart(figures, '0')}°${String(Math.floor(left / 100)).padStart(2, '0')}.${String(left % 100).padStart(2, '0')}'` }
  return [say(p.latitude, 'NS', 2), say(p.longitude, 'EW', 3)]
}
// icon is a waypoint's sign as the map has it.
export function icon(c: Context, x: Waypoint | string, size: number, at: [number, number], rotor = true): void {
  const s = style(rotor, 15, size), name = (typeof x !== 'string' ? (x.kind === 'airport' || x.kind === 'heliport' ? grade(x, s.grades) : x.kind) : x === 'airport' ? 'medium' : x) as keyof typeof s.symbols, colour = s.marks[name] ?? INK.white
  c.save()
  c.translate(at[0], at[1])
  c.strokeStyle = c.fillStyle = colour
  c.lineWidth = 1.5
  s.symbols[name]?.(c, size, { colour, lit: false, pointed: false, beyond: null })
  c.restore()
}
// arrow is which way a thing lies from the nose.
export function arrow(c: Context, turn: number, x: number, y: number, size = 9): void {
  const sin = Math.sin(turn), cos = Math.cos(turn), at = (a: number, b: number): [number, number] => [x + a * cos + b * sin, y + a * sin - b * cos]
  line(c, [at(0, -size), at(0, size * 0.4)], INK.cyan, 2)
  shape(c, [at(0, size), at(size * 0.5, 0), at(-size * 0.5, 0)], INK.cyan)
}
const bound = (r: Room, p: Place): { distance: number; bearing: number; turn: number } => { const g = geodesic(r.s.flight.place, p); return { distance: g.distance, bearing: g.bearing, turn: g.bearing - r.s.flight.heading } }

// ---- choosing one ----

const listed = (r: Room, x: { kind: Kind; identifier: string; region: string } | undefined): Entry | undefined => (x ? r.w.database?.named(x.identifier).find((n) => n.kind === x.kind && n.region === x.region) : undefined)
// show opens a waypoint's own page. The record of one far away is asked for, and the page waits for it.
export function show(r: Room, x: Entry | Waypoint): void {
  const { u, w } = r, group = grouped(x.kind)
  u.waypoints[group] = { kind: x.kind, identifier: x.identifier, region: x.region }
  remember(u, x)
  const e = 'place' in x ? listed(r, x) : x
  if (e) void w.database?.record(e)
  visit(u, `waypoint/${group}`)
}
export function current(r: Room, group: Group): Waypoint | null { // the one last looked at, else the destination, else the nearest
  const { u, s, w } = r, own = recall(w, u.waypoints[group])
  if (own || u.waypoints[group]) return own
  if (group === 'airport' && s.navigator.plan.destination) return s.navigator.plan.destination
  return GROUPS[group].kinds.length ? w.database?.nearest(s.flight.place, GROUPS[group].kinds, 1)[0]?.record ?? null : null
}

// ---- the page ----

export function groups(r: Room): Layout {
  const { u } = r, w = (r.wide - 30) / 2, all = Object.entries(GROUPS) as [Group, (typeof GROUPS)[Group]][], at = (i: number): [number, number] => [10 + (i % 2) * (w + 10), 46 + Math.floor(i / 2) * 142]
  return { widgets: [ground(r, 'Waypoint Info', 'waypoint'),
    ...all.flatMap(([k, o], i) => [key(...at(i), w, 132, '', () => visit(u, `waypoint/${k}`), { name: o.title }), zone(...at(i), w, 132, { name: `${o.title} sign`, paint: (c) => { icon(c, o.mark, 46, [w / 2, 54]); write(c, o.title, w / 2, 108, 20, INK.white, 'center') } })]),
    ...foot(r, null)] }
}
const HARD = /^(ASPH|CONC|PEM|BIT|MAC|PAV|TARMAC|ASP|CON)/, WATER = /^WAT/
export const surface = (code: string): 'hard' | 'soft' | 'water' => (HARD.test(code) ? 'hard' : WATER.test(code) ? 'water' : 'soft')
const paved = (code: string): string => (HARD.test(code) ? 'Hard Surface' : WATER.test(code) ? 'Water' : /^(TURF|GRASS|GRE|GRS)/.test(code) ? 'Turf' : /^(GRVL|GRAVEL)/.test(code) ? 'Gravel' : /^(DIRT|EARTH|SOIL)/.test(code) ? 'Dirt' : code ? 'Soft' : 'Unknown')
const field = (c: Context, name: string, value: string | { text: string; unit: string }, x: number, y: number, right: number): void => { write(c, name, x, y, 16, INK.label); put(c, typeof value === 'string' ? { text: value, unit: '' } : value, right, y, 18, INK.white, 'right') }
const RULE = '#59616a'
// located is the map on a page: north up about the waypoint, which only its range changes (5-52).
function located(r: Room, x: Waypoint, y: number, h: number, left: number, range: number, plain = false): Widget {
  const w = r.wide - left - (plain ? 9 : 0), own = { ...chart(range), up: 'north' as const, middle: x.place, extended: false }
  return zone(left, y, w, h, { name: 'located', paint: (c) => {
    plot(c, r.k, r.s, r.w, own, { key: `waypoint ${r.wide} ${left} ${plain}`, x: 0, y: 0, w, h, ring: Math.min(w, h) * 0.4, size: 15, units: r.u.setup.units }, r.s.time)
    if (plain) return
    c.strokeStyle = INK.white; c.lineWidth = 2; c.beginPath(); c.arc(w / 2, h / 2, 16, 0, 7); c.stroke()
  } })
}
const TABS = ['Info', 'Preview', 'Runways', 'FREQs', 'WX Data', 'NOTAMs', 'APT DIR', 'NRST VRPs'], EMPTY = ['WX Data', 'NOTAMs', 'APT DIR', 'NRST VRPs']
const USES: Record<string, string> = { CTAF: 'CTAF', TOWER: 'Tower', GROUND: 'Ground', CLEARANCE: 'Clearance', APPROACH: 'Approach', DEPARTURE: 'Departure', UNICOM: 'Unicom', MULTICOM: 'Multicom', RADIO: 'Radio', CENTER: 'Center', EMERGENCY: 'Emergency' }
export const used = (use: string): string => USES[use] ?? (use.length > 5 ? cased(use) : use)
const declined = (variation: number): string => `${Math.round(Math.abs(variation) / D)}°${variation < 0 ? 'W' : 'E'}`
const loading = (r: Room, value: number, name: string) => (): void => { r.u.frequency = { value, name }; open(r.u, r.p, 'menu:load') }

export function waypoint(r: Room): Layout {
  const { u, s, w } = r, group = (page(u).split('/')[1] ?? 'airport') as Group, o = GROUPS[group], x = current(r, group), room = u.setup.units, rotor = s.profile.rotor
  const id = x?.identifier ?? u.waypoints[group]?.identifier ?? '_____', to = x ? bound(r, x.place) : null, wide = Math.min(226, r.wide * 0.44), own = group === 'airport' ? (x as Airport | null) : null
  const out: Widget[] = [ground(r, `Waypoint Info – ${o.title}`, 'waypoint'), key(4, 36, wide, 72, '', o.kinds.length ? opens(r, `entry:waypoint/${group}`) : null, { name: 'Identifier' }), zone(4, 36, wide, 72, { name: 'identity', words: '', value: `${id}`, paint: (c) => {
    write(c, id, 10, 24, 25, INK.cyan)
    icon(c, x ?? o.mark, 20, [wide - (own ? 72 : 20), 23], rotor)
    if (own) write(c, own.private ? 'Private' : 'Public', wide - 56, 24, 15, INK.white)
    if (x) write(c, cased(x.name).slice(0, 25), 10, 54, 16, INK.white)
  } }), zone(wide + 8, 36, r.wide - wide - 12, 72, { name: 'where', paint: (c) => {
    const at = x ? spelled(x.place) : ['_ __°__.__\'', '____°__.__\''], right = r.wide - wide - 16
    write(c, 'DIS:', 4, 20, 15, INK.label); write(c, 'BRG:', 4, 52, 15, INK.label)
    if (to) { put(c, distance(to.distance, room), 132, 20, 18, INK.white, 'right'); arrow(c, to.turn, 54, 52); put(c, angle(to.bearing, s.variation, room), 132, 52, 18, INK.white, 'right') } else { write(c, '____', 132, 20, 18, INK.white, 'right'); write(c, '___°', 132, 52, 18, INK.white, 'right') }
    line(c, [[142, 6], [142, 66]], RULE, 1)
    write(c, at[0], right, 20, 17, INK.white, 'right'); write(c, at[1], right, 52, 17, INK.white, 'right')
  } })]
  if (!x) return { widgets: [...out, words(r.wide / 2, 330, u.waypoints[group] ? 'Loading Waypoint Data' : o.kinds.length ? 'No Waypoint Selected' : `No ${o.title} Data`, 20, { align: 'center' }), ...foot(r, null)] }
  if (group !== 'airport') {
    const beacon = group === 'vor' || group === 'ndb' ? (x as Beacon) : null, other = w.database?.nearest(x.place, group === 'fix' ? ['vor'] : ['airport'], 1)[0]?.record, high = beacon ? 118 : 62, half = r.wide / 2
    out.push(zone(4, 112, r.wide - 8, high, { name: 'facts', paint: (c) => {
      const from = half + 8, end = r.wide - 18
      box(c, 0, 0, r.wide - 8, high, 5, '#0b0d10', RULE, 1); line(c, [[half, 6], [half, high - 6]], RULE, 1)
      write(c, 'Location', 8, 15, 14, INK.label); write(c, region(x.region), 8, 42, 18, INK.white)
      write(c, group === 'fix' ? 'From NRST VOR' : 'To NRST APT', from, 15, 14, INK.label)
      if (other) { const g = group === 'fix' ? geodesic(other.place, x.place) : geodesic(x.place, other.place); write(c, other.identifier, from, 42, 18, INK.white); icon(c, other, 17, [from + 76, 42], rotor); put(c, distance(g.distance, room), end - 56, 42, 17, INK.white, 'right'); put(c, angle(g.bearing, s.variation, room), end, 42, 17, INK.white, 'right') } else write(c, 'None', from, 42, 18, INK.white)
      if (!beacon) return
      line(c, [[6, 62], [r.wide - 14, 62]], RULE, 1)
      if (group === 'ndb') { write(c, 'Frequency', 8, 76, 14, INK.label); put(c, { text: decimals(beacon.frequency, 1), unit: 'KHZ' }, 8, 101, 19, INK.white); write(c, 'Marker', from, 76, 14, INK.label); write(c, '____', from, 101, 18, INK.white); return }
      write(c, 'Station Declination', from, 76, 14, INK.label); write(c, declined(beacon.variation), from, 101, 18, INK.white); write(c, 'Class', end - 66, 76, 14, INK.label); write(c, '____', end - 66, 101, 18, INK.white)
    } }))
    if (group === 'vor' && beacon) out.push(setting(10, 176, half - 16, 50, 'Frequency', { text: decimals(beacon.frequency, 2), unit: 'MHZ' }, loading(r, Math.round(beacon.frequency * 1e6), beacon.identifier), { size: 13, large: 18 }))
    out.push(located(r, x, 116 + high, STRIP - 116 - high, 0, u.span), ...foot(r, null))
    return { widgets: out }
  }
  // a field: its tabs, those with nothing to show dark
  const f = x as Airport, tab = tabbed(u, 'airport', TABS), left = 100, top = 114, high = 534, inner = r.wide - left - 6, lists: List[] = []
  out.push(...tabs(r, 'airport', TABS, top + 2, high - 4, left - 4, EMPTY))
  if (tab === 'Info') {
    out.push(pane(left, top, inner, high), zone(left + 10, top + 10, inner - 20, 240, { name: 'facts', paint: (c) => {
      const end = inner - 28
      write(c, 'Location', 4, 16, 15, INK.label); write(c, [cased(f.city), region(f.region)].filter(Boolean).join(', ').slice(0, 34), 4, 40, 18, INK.white)
      const facts: [string, string | { text: string; unit: string }][] = [['Elevation', altitude(f.place.altitude, room)], ['Time Zone', '____'], ['Magnetic Variation', declined(f.variation)], ['Fuel', '____']]
      facts.forEach(([n, v], i) => { line(c, [[0, 62 + i * 44], [end + 8, 62 + i * 44]], RULE, 1); field(c, n, v, 4, 85 + i * 44, end) })
    } }), key(left + inner / 2 - 80, top + 280, 160, 84, 'View Charts', () => { u.picture = { airport: f.identifier, condition: condition(s) }; visit(u, 'charts') }, { sign: 'chart', size: 18 }))
  } else if (tab === 'Preview') out.push(pane(left, top, inner, high), located(r, x, top + 3, high - 6, left + 3, Math.min(u.span, 2.5 * MILE), true))
  else if (tab === 'Runways') {
    const all: { name: string; own: Runway | null; length: number; width: number; surface: string; lit: boolean | null }[] = [...f.runways.map((n) => ({ name: n.ends.map((e) => e.name).join('/'), own: n, length: n.length, width: n.width, surface: n.surface, lit: n.lit })), ...f.pads.map((n) => ({ name: n.name, own: null, length: n.length, width: n.width, surface: n.surface, lit: null }))]
    const now = all[Math.min(u.runway, all.length - 1)]
    out.push(pane(left, top, inner, high))
    if (now) out.push(setting(left + 10, top + 10, 170, 70, 'Runways', now.name, opens(r, 'choice:runway')), zone(left + 10, top + 90, inner - 20, 200, { name: 'facts', paint: (c) => {
      const end = inner - 28
      put(c, altitude(now.length, room), 4, 16, 20, INK.white); write(c, '×', 104, 16, 18, INK.white); put(c, altitude(now.width, room), 126, 16, 20, INK.white)
      ;([['Surface', paved(now.surface)], ['Lighting', now.lit === null ? '____' : now.lit ? 'Lighted' : 'None'], ['Traffic Pattern', '____'], ['PCL Frequency', '____']] as [string, string][]).forEach(([n, v], i) => { line(c, [[0, 34 + i * 40], [end + 8, 34 + i * 40]], RULE, 1); field(c, n, v, 4, 55 + i * 40, end) })
    } }), located(r, x, top + 292, high - 295, left + 3, RANGES.find((n) => n > now.length * 0.9) ?? 2.5 * MILE, true))
    else out.push(words(left + inner / 2, top + 200, 'No Runway Data', 19, { align: 'center' }))
  } else {
    const rows: Widget[] = [], each = 70, broad = inner - 28
    f.frequencies.forEach((q, i) => {
      const y = i * each, hz = Math.round(q.value * 1e6)
      rows.push(zone(0, y, broad - 124, each - 5, { name: `row ${i}`, paint: (c) => { box(c, 0, 0, broad - 124, each - 5, 6, '#07090c', RULE, 1.2); write(c, used(q.use), 10, q.name ? 22 : 33, 19, INK.white); if (q.name) write(c, cased(q.name).slice(0, 24), 10, 47, 14, INK.label) } }))
      rows.push(key(broad - 120, y, 118, each - 5, '', loading(r, hz, f.identifier), { value: decimals(q.value, hz >= 118e6 ? 3 : 2), large: 20, tint: INK.white, name: `${used(q.use)} ${q.value}` }))
      if (q.use === 'CTAF') rows.push(zone(broad - 28, y + 41, 20, 20, { name: 'common', paint: (c) => { c.beginPath(); c.arc(10, 10, 8, 0, 7); c.fillStyle = INK.white; c.fill(); write(c, 'c', 10, 9, 14, INK.black, 'center', 700) } }))
    })
    out.push(pane(left, top, inner, high))
    if (!f.frequencies.length) out.push(words(left + inner / 2, top + 200, 'No Frequency Data', 19, { align: 'center' }))
    lists.push(list('frequencies', left + 7, top + 8, inner - 12, high - 16, f.frequencies.length * each, rows))
  }
  out.push(...foot(r, null))
  return { widgets: out, lists }
}

// ---- finding one ----

const FIND = ['Recent', 'Nearest', 'Flight Plan', 'Search Name', 'Search City']
export const FILTERS: Record<string, Kind[]> = { All: ['airport', 'heliport', 'vor', 'dme', 'ndb', 'fix'], Airport: ['airport', 'heliport'], Intersection: ['fix'], VOR: ['vor', 'dme'], NDB: ['ndb'], VRP: [] }
const FACILITIES: Kind[] = ['airport', 'heliport', 'vor', 'ndb']
// suits is what the pilot has asked of an airport for it to be listed: a surface, and a runway of a length (2-31).
const suits = (u: Unit) => (x: Waypoint): boolean => {
  const o = u.setup.criteria
  return x.kind !== 'airport' || (o.surface === 'any' && !o.length) || x.runways.some((n) => { const own = surface(n.surface); return n.length >= o.length && (o.surface === 'any' || (o.surface === 'firm' ? own !== 'water' : own === o.surface)) })
}
interface Row { entry: Entry | Waypoint; place: Place; full: Waypoint | null }
export function rows(r: Room, tab: string): Row[] {
  const { u, s, w } = r, d = w.database, here = s.flight.place
  if (!d) return []
  const whole = (x: Waypoint): Row => ({ entry: x, place: x.place, full: x }), named = (e: Entry): Row => ({ entry: e, place: { latitude: e.latitude, longitude: e.longitude, altitude: 0 }, full: d.waypoint(e) })
  if (tab === 'Recent') return u.recent.flatMap((x) => { const e = listed(r, x); return e ? [named(e)] : [] })
  if (tab === 'Nearest') { const kinds = FILTERS[u.search.filter] ?? FILTERS.All; return kinds.length ? d.nearest(here, kinds, 25, FAR, suits(u)).map((x) => whole(x.record)) : [] }
  if (tab === 'Flight Plan') return s.navigator.legs.flatMap((l) => { const e = l.place && l.kind !== 'runway' && l.kind !== 'point' ? d.named(l.name, l.place)[0] : undefined; return e ? [named(e)] : [] }).filter((x, i, all) => all.findIndex((y) => y.entry.identifier === x.entry.identifier && y.entry.kind === x.entry.kind) === i)
  if (tab === 'Search Name') return d.titled(u.search.name, here, 200).filter((e) => FACILITIES.includes(e.kind)).slice(0, 50).map(named)
  const city = u.search.city.toUpperCase(), base = city ? d.nearest(here, ['airport', 'heliport'], 1, FAR, (x) => (x as Airport).city.toUpperCase().includes(city))[0] : null
  return base ? d.nearest(base.record.place, FACILITIES, 50, 25 * MILE).map((x) => whole(x.record)) : []
}
export function finder(r: Room): Layout {
  const { u, s } = r, tab = tabbed(u, 'find', FIND), left = 108, top = 40, wide = r.wide - left - 6, all = rows(r, tab), each = 68, room = u.setup.units, search = tab === 'Search Name' ? 'name' : tab === 'Search City' ? 'city' : null, from = search ? 88 : 8, w = wide - 200
  const made = all.flatMap((x, i): Widget[] => {
    const g = bound(r, x.place), y = i * each, name = x.entry.identifier, title = cased(x.entry.name).slice(0, 22)
    return [key(0, y, w, each - 4, '', () => show(r, x.entry), { name }), zone(0, y, w, each - 4, { name: `about ${i}`, paint: (c) => { write(c, name, 10, 22, 21, INK.white); icon(c, x.full ?? x.entry.kind, 17, [w - 18, 20], s.profile.rotor); write(c, title, 10, 48, 14, INK.white) } }),
      zone(w + 2, y, 180, each - 4, { name: `where ${i}`, paint: (c) => { arrow(c, g.turn, 14, 32); put(c, angle(g.bearing, s.variation, room), 74, 33, 18, INK.white, 'right'); line(c, [[82, 8], [82, 56]], RULE, 1); put(c, distance(g.distance, room), 168, 33, 18, INK.white, 'right') } })]
  })
  const none = search && !u.search[search] ? '' : tab === 'Recent' ? 'No Recent Waypoints' : tab === 'Flight Plan' ? 'No Flight Plan Waypoints' : tab === 'Nearest' ? 'None Within 200 NM' : 'No matches found'
  return {
    widgets: [ground(r, 'Find Waypoint', 'waypoint'), ...tabs(r, 'find', FIND, top + 2, 430, left - 4), pane(left, top, wide, 606), ...(search ? [setting(left + 10, top + 8, wide - 20, 72, search === 'name' ? 'Search Facility Name' : 'Search City Name', u.search[search] || '_____', opens(r, `entry:${search}`))] : []), ...(all.length ? [] : [words(left + wide / 2, 300, none, 18, { align: 'center' })]), ...foot(r, null, tab === 'Nearest' ? [(x, y) => setting(x, y, 110, 77, 'Filter', u.search.filter, opens(r, 'choice:nearest'), { size: 16, large: 17 })] : [])],
    lists: [list(`find ${tab}`, left + 7, top + from, wide - 12, 598 - from, all.length * each, made)],
  }
}

// ---- a frequency on its way to the radio ----

export const MENUS: Menus = {
  // The pilot chooses where the frequency goes, on the one navigator there is to send it to (5-57).
  load: (r) => {
    const { u, s } = r, q = u.frequency, w = 312, x = (r.wide - w) / 2, y = 190
    if (!q) return { widgets: [] }
    const com = q.value >= 118e6, one = com ? 'com1' : 'nav1', word = decimals(q.value / 1e6, com ? 3 : 2), send = (where: 'active' | 'standby') => () => { tune(s, one, where, q.value, q.name); shut(r.p) }
    const column = (name: string, k: number, live: boolean): Widget[] => {
      const from = x + 8 + k * 150
      return [zone(from, y + 46, 146, 172, { name, paint: (c) => { const wide = width(c, name, 15) + 10; box(c, 0, 8, 146, 164, 6, null, '#8b949d', 1.2); box(c, 73 - wide / 2, 0, wide, 16, 0, '#050709'); write(c, name, 73, 9, 15, live ? INK.white : INK.grey, 'center') } }),
        key(from + 10, y + 68, 126, 68, 'Active', live ? send('active') : null, { value: '↕', size: 19, large: 20, tint: INK.white, name: `${name} Active` }), key(from + 10, y + 142, 126, 68, 'Standby', live ? send('standby') : null, { size: 19, name: `${name} Standby` })]
    }
    return { shut: () => shut(r.p), widgets: [panel(x, y, w, 304, { name: 'sheet', tint: '#050709', paint: (c) => { box(c, 0, 0, w, 304, 7, '#050709', INK.edge, 1.4); write(c, `Load ${word} to:`, w / 2, 26, 20, INK.white, 'center') } }), ...column(com ? 'COM1' : 'NAV1', 0, true), ...column(com ? 'COM2' : 'NAV2', 1, false), key(x + 96, y + 230, 120, 64, 'Cancel', () => shut(r.p), { size: 19 })] }
  },
}
export const CHOICES: Choices = {
  runway: (r) => { const f = current(r, 'airport') as Airport | null; return { title: 'Runways', items: [...(f?.runways ?? []).map((n) => n.ends.map((e) => e.name).join('/')), ...(f?.pads ?? []).map((n) => n.name)].map((n, i) => ({ words: n, chosen: i === r.u.runway, pick: () => { r.u.runway = i } })) } },
  nearest: ({ u }) => ({ title: 'Filter', items: Object.keys(FILTERS).map((n) => ({ words: n, chosen: u.search.filter === n, pick: () => { u.search.filter = n } })) }),
  duplicate: (r, id) => ({ title: 'Duplicates', items: (r.w.database?.named(id, r.s.flight.place) ?? []).slice(0, 20).map((e) => ({ words: `${e.identifier}  ${region(e.region)}`, value: distance(apart(r.s.flight.place, e), r.u.setup.units), pick: () => show(r, e) })) }),
}
export const ENTRIES: Entries = {
  waypoint: (r, detail) => {
    const { u, s, w } = r, group = (detail || 'airport') as Group, kinds = GROUPS[group].kinds, d = w.database
    return {
      title: `${GROUPS[group].title} Identifier`, kind: 'letters', now: current(r, group)?.identifier ?? '', most: 6,
      hint: (t) => { const all = t && d ? d.search(t, s.flight.place, kinds, 3) : [], same = all.filter((e) => e.identifier === all[0].identifier); return { text: all[0]?.identifier ?? t, words: !t ? '' : !all.length ? 'No matches found' : same.length > 1 ? 'Duplicate found' : cased(all[0].name) } },
      accept: (t) => {
        const all = d?.named(t, s.flight.place).filter((n) => kinds.includes(n.kind)) ?? []
        if (!all.length) return false
        if (all.length > 1) open(u, r.p, `choice:duplicate/${t}`); else show(r, all[0])
      },
      beside: [key(155, 655, 70, 77, 'Find', () => visit(u, 'find'), { sign: 'waypoint', size: 16 })],
    }
  },
  name: ({ u }) => ({ title: 'Facility Name', kind: 'letters', now: u.search.name, most: 12, accept: (t) => { u.search.name = t.trim() } }),
  city: ({ u }) => ({ title: 'City Name', kind: 'letters', now: u.search.city, most: 12, accept: (t) => { u.search.city = t.trim() } }),
}
