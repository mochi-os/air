// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The map page: the shared map with what this display alone adds to it, the banner of
// what is touched, its menu, its three views and the pages that set them up.
// (190-01717-10 Rev U, 5-6 to 5-33.)

import { type Chart, chart, drag, found, home, panned, point, RANGES, scale, type Sight, told } from '../chart'
import type { Airspace, Airport, Database, Obstacle, Waypoint } from '../../garmin/database'
import { type Item, project, type View } from '../../garmin/map'
import type { Contact } from '../../garmin/traffic'
import type { Leg } from '../../garmin/plan'
import { signed } from '../../garmin/path'
import { bearing, box, clock, type Context, D, FOOT, INK, line, MILE, put, shape, sign, write } from '../paint'
import { awareness, reading, type Suite, type World } from '../suite'
import { LAND } from '../symbols'
import { key, type Layout, panel, type Widget, words, zone } from '../touch'
import { altitude, distance, near } from '../units'
import { able, FIELD } from './vision'
import { scaled } from './attitude'
import { chosen as tabbed, foot, ground, list, pane, tabs } from './frame'
import { plot } from './legs'
import { blinks, maps, type Mapped, open, remember, type Room, seen, type Service, shut, type Unit, view, visit, type Zone } from './state'
import { type Choices, type Entries, FOOTER, type Menus, menu, opens, type Questions, setting, STRIP, toggle } from './windows'

// ---- what the map is drawn from ----

const CLASS: Record<string, Zone> = { B: 'bravo', C: 'charlie', D: 'delta', restricted: 'restricted', prohibited: 'restricted', military: 'military' }
const zoned = (a: Airspace): Zone => CLASS[a.class] ?? 'other'
export const upper = (airway: string): boolean => /^(J|Q|U)/.test(airway) // the high ones, by how they are named
// through is the database as a view of the map would have it: without the airspaces, the airways and the private fields it leaves out.
export function through(w: World, m: Mapped): World {
  const database = w.database
  if (!database) return w
  const range = m.chart.range, seen_ = Object.create(database) as Database
  seen_.airspaces = (place, radius) => database.airspaces(place, radius).filter((a) => { const z = m.classes[zoned(a)]; return (a.class === 'prohibited' || (z.on && range <= z.range)) && a.floor < m.below && (m.chart.detail < 2 || a.class === 'prohibited' || a.class === 'restricted') })
  seen_.ways = (place, radius) => database.ways(place, radius).filter((v) => m.airways === 'all' || (m.airways === 'high') === upper(v.airway))
  if (!m.private) seen_.within = (place, radius, kinds) => database.within(place, radius, kinds).filter((f) => f.record.kind !== 'airport' || !(f.record as Airport).private)
  return { ...w, database: seen_ }
}
const FILTER = { normal: [-2700, 2700], above: [-2700, 9900], below: [-9900, 2700], unrestricted: [-9900, 9900] } // ft (7-8)
export const heard = (t: Contact, filter: keyof typeof FILTER): boolean => t.level === 'advisory' || t.height === null || (t.height >= FILTER[filter][0] * FOOT && t.height <= FILTER[filter][1] * FOOT)
// given is the suite as the map shows it: the traffic this view asks for, and the fuel kept as this pilot keeps it.
function given(r: Room, m: Mapped): Suite {
  const { u, s } = r
  return { ...s, contacts: s.contacts.filter((t) => heard(t, u.setup.traffic.filter) && (m.traffic === 'all' || t.level === 'advisory' || (m.traffic === 'advisories' && t.level === 'near'))), profile: { ...s.profile, fuel: { ...s.profile.fuel, reserve: m.reserve } } }
}
export const ringed = (wide: number): { x: number; y: number; r: number } => ({ x: wide / 2, y: 375, r: wide > 600 ? 180 : 133 })

// ---- what this display adds ----

function extras(c: Context, r: Room, m: Mapped, sight: Sight): void {
  const { u, s, w } = r, v = sight.view, o = m.chart, f = s.flight, room = u.setup.units
  if (m.smart) { // airspace far above or below is grey: 1,000 ft at the sea, 2,000 at 10,000 ft (5-29)
    const apart = Math.min(2000, 1000 + Math.max(0, s.altitude / FOOT) / 10) * FOOT
    for (const i of sight.items) if (i.kind === 'airspace') { const a = i.record as Airspace; if (s.altitude < a.floor - apart || s.altitude > a.ceiling + apart) line(c, i.points.map((p) => [p.x, p.y] as const), '#8a9097', 2.4) }
  }
  for (const i of sight.items) if (i.kind === 'airway' && upper(i.name)) line(c, i.points.map((p) => [p.x, p.y] as const), '#2fb52f', 1.8)
  if (m.labels) for (const i of sight.items) if (i.kind === 'airspace') tagged(c, v, i)
  const under = found(o, sight)[0]
  if (under?.kind === 'airspace') line(c, under.points.map((p) => [p.x, p.y] as const), '#d9b3ff', 5)
  if (m.rose && o.range <= 50 * MILE) for (const i of sight.items) if (i.kind === 'vor') compass(c, i.points[0], v, s.variation)
  if (m.constraints !== 'off') limits(c, r, m, sight)
  if (m.sight && u.setup.vision.on && able(s, w) && !panned(o)) { // how much of the ground the flight display looks at (5-22)
    const p = project(v, f.place), half = FIELD(1280 - r.wide, scaled(true)) / 2
    c.setLineDash([9, 7])
    for (const side of [-1, 1]) { const a = f.heading - v.up + side * half; line(c, [[p.x, p.y], [p.x + v.ring * 1.25 * Math.sin(a), p.y - v.ring * 1.25 * Math.cos(a)]], INK.white, 1.8) }
    c.setLineDash([])
  }
  if (m.enhanced && o.ring && !panned(o)) {
    c.beginPath()
    c.arc(v.x, v.y, v.ring / 2, 0, 7)
    c.strokeStyle = '#e4e8ec'
    c.lineWidth = 1.6
    c.stroke()
    const t = near(o.range / 2, room)
    box(c, v.x - v.ring * 0.36 - 22, v.y - v.ring * 0.36 - 9, 44, 18, 2, INK.black, INK.white, 1)
    put(c, t, v.x - v.ring * 0.36, v.y - v.ring * 0.36, 12, INK.white, 'center')
  }
  if (m.scale && o.topography) topography(c)
}
function tagged(c: Context, v: View, i: Item): void { // an airspace's ceiling over its floor, in hundreds of feet
  const a = i.record as Airspace, inside = i.points.filter((p) => p.x > 30 && p.y > 40 && p.x < v.width - 30 && p.y < 560)
  if (!inside.length || Math.max(...i.points.map((p) => p.x)) - Math.min(...i.points.map((p) => p.x)) < 40) return
  const p = inside[Math.floor(inside.length / 2)], ink = a.class === 'C' || a.class === 'military' ? '#ff8cff' : '#8fc3ff', hundreds = (m: number) => String(Math.round(m / FOOT / 100)), foot = a.floor <= 0 ? 'SFC' : hundreds(a.floor)
  const put_ = (t: string, y: number) => { c.lineJoin = 'round'; write(c, t, p.x + 1, y + 1, 13, INK.black, 'center', 700); write(c, t, p.x, y, 13, ink, 'center', 700) }
  if (a.class === 'D') { box(c, p.x - 14, p.y - 9, 28, 18, 3, 'rgba(0,0,0,0.4)', ink, 1.4); put_(hundreds(a.ceiling), p.y + 1); return }
  put_(hundreds(a.ceiling), p.y - 8)
  line(c, [[p.x - 12, p.y], [p.x + 12, p.y]], ink, 1.6)
  put_(foot, p.y + 9)
}
function compass(c: Context, p: { x: number; y: number }, v: View, variation: number): void { // round a VOR, by magnetic north
  const r = 58
  c.beginPath()
  c.arc(p.x, p.y, r, 0, 7)
  c.strokeStyle = '#36c6d8'
  c.lineWidth = 1.3
  c.stroke()
  for (let n = 0; n < 36; n++) { const a = n * 10 * D + variation - v.up, long = n % 3 ? 5 : 9; line(c, [[p.x + r * Math.sin(a), p.y - r * Math.cos(a)], [p.x + (r - long) * Math.sin(a), p.y - (r - long) * Math.cos(a)]], '#36c6d8', n % 9 ? 1.2 : 2.4) }
}
// limited is a leg's altitude as the maker writes it: a line under for at or above, over for at or below, both for at.
export function limited(c: Context, leg: Leg, x: number, y: number, size: number, right = false): number {
  const limit = leg.chosen ?? leg.limit
  if (!limit) return 0
  const word = `${Math.round(limit.altitude / FOOT)}FT`, ink = leg.chosen ? INK.cyan : INK.white
  write(c, word, x, y, size, ink, right ? 'right' : 'left')
  const wide = word.length * size * 0.56, from = right ? x - wide : x
  if (limit.rule !== 'below') line(c, [[from, y + size * 0.62], [from + wide, y + size * 0.62]], ink, 1.4)
  if (limit.rule !== 'above') line(c, [[from, y - size * 0.66], [from + wide, y - size * 0.66]], ink, 1.4)
  return wide
}
function limits(c: Context, r: Room, m: Mapped, sight: Sight): void {
  const n = r.s.navigator, at = n.legs.findIndex((l) => l.key === n.active), chosen = found(m.chart, sight)[0], next = n.legs.slice(Math.max(0, at)).find((l) => l.chosen ?? l.limit)
  for (const l of n.legs) {
    if (!l.place || !(l.chosen ?? l.limit)) continue
    if (m.constraints !== 'all' && chosen?.record !== l && !(m.constraints === 'next' && l === next)) continue
    const p = project(sight.view, l.place)
    if (p.x < 0 || p.y < 0 || p.x > sight.view.width || p.y > sight.view.height) continue
    box(c, p.x + 8, p.y + 6, 64, 18, 2, 'rgba(0,0,0,0.65)')
    limited(c, l, p.x + 11, p.y + 15, 13)
  }
}
function topography(c: Context): void {
  const bands = [...LAND], x = 0, y = 250, h = 34
  box(c, x, y, 48, bands.length * h, [0, 4, 4, 0], INK.black, INK.white, 1)
  bands.forEach((b, i) => box(c, x + 1, y + 1 + i * h, 46, h - 1, 0, b.colour))
  bands.slice(0, -1).forEach((b, i) => { const t = String(Math.round(b.above / FOOT)); write(c, t, x + 25, y + (i + 1) * h + 1, 13, INK.black, 'center', 700); write(c, t, x + 24, y + (i + 1) * h, 13, INK.white, 'center', 700) })
}

// ---- the signs of what lies over the map ----

type Over = [name: string, there: boolean]
export function overlays(r: Room, o: { obstacles: boolean; lines: boolean; terrain: boolean; traffic: boolean; rain: boolean; lightning: boolean; scope?: boolean; notices?: boolean }): Over[] {
  const { s, w } = r, out: Over[] = []
  if (o.lightning) out.push(['lightning', false])
  if (o.scope) out.push(['scope', false])
  if (o.notices) out.push(['notices', false])
  if (o.rain) out.push(['rain', false])
  if (o.obstacles) out.push(['obstacle', !!w.database])
  if (o.lines && s.profile.rotor) out.push(['line', !!w.database])
  if (o.terrain) out.push(['terrain', !!w.relief && awareness(s, w) !== 'TER N/A'])
  if (o.traffic) out.push(['traffic', s.receiving])
  return out
}
export function badges(c: Context, all: Over[], right: number, foot_: number, metres = false): void { // from the right, each crossed out where its data is not there (5-17)
  if (!all.length) return
  const wide = all.length * 26 + 6
  box(c, right - wide, foot_ - 28, wide, 28, 3, INK.black, '#8b949d', 1)
  all.forEach(([name, there], i) => {
    const x = right - wide + 16 + i * 26, y = foot_ - 14
    if (name === 'terrain') sign(c, 'terrain', x, y, 20)
    else if (name === 'traffic') { shape(c, [[x - 4, y - 7], [x + 3, y], [x - 4, y + 7], [x - 11, y]], INK.black, INK.white, 1.8); line(c, [[x + 7, y + 7], [x + 7, y - 5]], INK.white, 2); shape(c, [[x + 7, y - 9], [x + 11, y - 3], [x + 3, y - 3]], INK.white); if (metres) write(c, 'FT', x, y - 9, 9, INK.white, 'center', 700) }
    else if (name === 'obstacle') { line(c, [[x - 5, y + 9], [x, y - 7], [x + 5, y + 9]], INK.white, 1.8); for (const a of [20, 60, 120, 160]) line(c, [[x + 3 * Math.cos(a * D), y - 5 - 3 * Math.sin(a * D)], [x + 8 * Math.cos(a * D), y - 5 - 8 * Math.sin(a * D)]], INK.white, 1.4) }
    else if (name === 'line') { line(c, [[x - 6, y + 9], [x - 2, y - 9], [x + 2, y - 9], [x + 6, y + 9]], INK.white, 1.8); line(c, [[x - 7, y - 4], [x + 7, y - 4]], INK.white, 1.8); line(c, [[x - 4, y + 2], [x + 4, y + 2]], INK.white, 1.4) }
    else if (name === 'rain') { box(c, x - 9, y - 9, 9, 18, 0, '#1fb01f'); box(c, x, y - 9, 9, 18, 0, '#e6d800'); box(c, x - 3, y - 3, 6, 8, 0, '#d01010') }
    else if (name === 'notices') { c.beginPath(); c.arc(x, y, 7, 0, 7); c.strokeStyle = INK.yellow; c.lineWidth = 2.6; c.stroke() }
    else if (name === 'lightning') for (const [p, q] of [[-5, -4], [5, -1], [-2, 6]]) { line(c, [[x + p - 4, y + q], [x + p + 4, y + q]], INK.yellow, 2.4); line(c, [[x + p, y + q - 4], [x + p, y + q + 4]], INK.yellow, 2.4) }
    else shape(c, [[x + 3, y - 10], [x - 7, y + 2], [x - 1, y + 2], [x - 4, y + 10], [x + 7, y - 2], [x + 1, y - 2]], INK.yellow)
    if (!there) { line(c, [[x - 10, y - 10], [x + 10, y + 10]], INK.white, 2.4); line(c, [[x + 10, y - 10], [x - 10, y + 10]], INK.white, 2.4) }
  })
}

// ---- the page ----

const above = (s: Suite, a: Airport): number => Math.max(a.place.altitude, ...a.runways.flatMap((x) => x.ends.map((e) => e.place.altitude))) + 0 * s.time
export function banner(r: Room, m: Chart, sight: Sight | undefined, y: number): Widget[] {
  const { u, s, w } = r, t = told(s, w, m)
  if (!t) return []
  const under = found(m, sight), first = under[0], room = u.setup.units, wide = 262, tower = first?.kind === 'obstacle' ? (first.record as Obstacle) : null, field = first && (first.kind === 'airport' || first.kind === 'heliport') && 'runways' in (first.record as object) ? (first.record as Airport) : null
  const high = field ? above(s, field) : t.height
  const out: Widget[] = [zone(0, y, wide, 68, { name: 'banner', paint: (c) => {
    box(c, 0, 0, wide, 68, [0, 6, 0, 0], 'rgba(0,0,0,0.82)')
    write(c, 'Pan Mode', wide / 2, 12, 15, INK.white, 'center')
    const show = (name: string, f: { text: string; unit: string }, x: number, y_: number) => { write(c, name, x, y_, 15, INK.white); put(c, f, x + 45, y_, 17, INK.white) }
    show('BRG:', { text: `${bearing(t.bearing)}°`, unit: '' }, 6, 33)
    show('DIS:', distance(t.distance, room), 136, 33)
    if (tower) { show('AGL:', altitude(tower.height, room), 6, 55); show('MSL:', altitude(tower.place.altitude, room), 136, 55) } else {
      show('ETE:', { text: t.time === null || t.time > 359999 ? '__:__' : clock(t.time, t.time >= 3600), unit: '' }, 6, 55)
      write(c, 'ELEV:', 136, 55, 15, INK.white)
      put(c, altitude(high, room), 136 + 45, 55, 17, INK.white)
    }
  } })]
  const point_ = first && first.kind !== 'obstacle' && first.kind !== 'traffic' && first.kind !== 'airway' && first.kind !== 'line' ? first : null
  if (point_?.kind === 'airspace') out.push(key(wide + 4, y, 172, 66, 'Airspace Info', () => { u.space = (point_.record as Airspace).identifier; visit(u, 'airspace') }, { value: point_.name, size: 15, large: 16, tint: INK.white }))
  else if (point_ && known(r, point_)) out.push(key(wide + 4, y, 172, 66, 'Waypoint Info', () => { const x = known(r, point_)!; remember(u, x); const kind = x.kind === 'heliport' ? 'airport' : x.kind === 'dme' ? 'vor' : x.kind; u.waypoints[kind] = seen(x); visit(u, `waypoint/${kind}`) }, { value: point_.name, size: 15, large: 19, tint: INK.white }))
  if (under.length > 1) out.push(key(wide + 180, y, 66, 66, 'Next', () => { m.chosen++ }, { size: 18 }))
  return out
}
// known is the database's own record of a thing on the map: a leg's end is looked up by its name and place.
export function known(r: Room, i: Item): Waypoint | null {
  const x = i.record as Waypoint | Leg
  if (!('segment' in x)) return x
  const place = x.place, d = r.w.database
  if (!place || !d) return null
  const e = d.named(x.name, place)[0]
  return e ? d.waypoint(e) : null
}
export function mapped(r: Room): Layout {
  const { u, s, w, k } = r, m = view(u), o = m.chart, name = `map ${u.setup.view} ${r.wide}`, ring = ringed(r.wide), under = through(w, m), y = panned(o) || o.pointer ? 585 : FOOTER - 6, room = u.setup.units
  const shown: Chart = { ...o, vector: o.shown.vector === false ? 0 : o.vector, shown: { ...o.shown, airways: m.airways !== 'off' && o.shown.airways !== false } }
  const back_ = () => { if (panned(o) || o.pointer) home(o); else visit(u, 'home') }
  const out: Widget[] = [zone(0, 0, r.wide, STRIP, {
    name: 'map', move: (x, y_) => drag(o, k.sights[name], x, y_), tap: (x, y_) => point(o, k.sights[name], x, y_),
    paint: (c) => {
      const sight = plot(c, k, given(r, m), under, shown, { key: name, x: 0, y: 0, w: r.wide, h: STRIP, ring: ring.r, middle: { x: ring.x, y: ring.y }, size: 16, units: room }, s.time)
      extras(c, r, m, sight)
      box(c, r.wide - 101, 3, 98, 32, 4, 'rgba(0,0,0,0.85)', '#3f474f', 1)
      write(c, m.name, r.wide - 52, 20, m.name.length > 9 ? 13 : 18, INK.white, 'center')
      const on = (layer: 'obstacles' | 'lines' | 'traffic') => o.shown[layer] !== false && o.range <= (o.reach[layer] ?? Infinity) && (layer === 'traffic' || o.detail < 2)
      badges(c, overlays(r, { obstacles: on('obstacles'), lines: on('lines'), terrain: o.terrain, traffic: on('traffic'), rain: m.weather.NEXRAD.on && o.range <= m.weather.NEXRAD.range, lightning: m.weather.Lightning.on, scope: m.strikes, notices: false }), r.wide - 4, y, room.altitude === 'metres')
      const worst = s.alerts[0]
      if (worst && blinks(u.clock)) { const warning = worst.level === 'warning'; box(c, r.wide / 2 - 60, 40, 120, 26, 3, warning ? '#d00000' : INK.yellow); write(c, worst.threat.toUpperCase(), r.wide / 2, 54, 18, warning ? INK.white : INK.black, 'center', 600) }
      if (!panned(o)) for (const [i, t] of off(r, o).entries()) write(c, t, ring.x, ring.y + ring.r + 26 + i * 20, 17, INK.yellow, 'center', 600)
      if (m.charts) { box(c, r.wide / 2 - 90, 72, 180, 24, 3, 'rgba(0,0,0,0.8)'); write(c, 'Chart Not Available', r.wide / 2, 85, 16, INK.white, 'center') }
    },
  })]
  out.push(zone(0, 0, 90, 88, { name: 'north', press: () => { o.up = 'north' } })) // the arrow turns the map north up (5-7)
  out.push(...banner(r, o, k.sights[name], y + 1), ...foot(r, 'menu:map', [], back_))
  return { widgets: out }
}
// off is what is said of an advisory beyond the map: how far it is, how high, and which way it goes (5-16).
export function off(r: Room, o: Chart): string[] {
  return r.s.contacts.filter((t) => t.level === 'advisory' && t.distance > o.range).slice(0, 2).map((t) => `TA ${distance(t.distance, { ...r.u.setup.units, distance: 'nautical' }).text}NM ${t.height === null ? '' : `${t.height < 0 ? '-' : '+'}${String(Math.abs(Math.round(t.height / FOOT / 100))).padStart(2, '0')}`}${t.trend > 0 ? '↑' : t.trend < 0 ? '↓' : ''}`)
}

// ---- its menu ----

const SERVICES: [Service, string][] = [['sirius', 'SiriusXM'], ['broadcast', 'FIS-B'], ['connext', 'Connext']]
const DETAIL = ['Full', 'High', 'Medium', 'Low'], AIRWAYS = { off: 'Off', low: 'Low', high: 'High', all: 'All' } as const
export const MENUS: Menus = {
  map: (r) => {
    const { u } = r, m = view(u), o = m.chart, w = Math.min(r.wide, 512), each = (w - 28) / 4, at = (i: number, row: number): [number, number, number, number] => [5 + i * (each + 6), 40 + row * 78, each, 72]
    return menu(r, 'Map Menu', 360, [
      toggle(...at(0, 0), 'TOPO', o.topography, () => { o.topography = !o.topography; if (o.topography) o.terrain = false }),
      toggle(...at(1, 0), 'Terrain', o.terrain, () => { o.terrain = !o.terrain; if (o.terrain) { o.topography = false; m.weather.NEXRAD.on = false } }),
      setting(...at(2, 0), 'Airways', AIRWAYS[m.airways], opens(r, 'choice:airways')),
      toggle(...at(3, 0), 'Airspaces', o.shown.airspaces !== false, () => { o.shown.airspaces = o.shown.airspaces === false }),
      toggle(...at(0, 1), 'Charts', m.charts, () => { m.charts = !m.charts }), toggle(...at(1, 1), 'Traffic', o.shown.traffic !== false, () => { o.shown.traffic = o.shown.traffic === false }), toggle(...at(2, 1), 'Radar', false, null),
      toggle(...at(3, 1), 'NEXRAD', m.weather.NEXRAD.on, () => { m.weather.NEXRAD.on = !m.weather.NEXRAD.on; if (m.weather.NEXRAD.on) o.terrain = false }),
      setting(5, 198, 160, 72, 'Map View', m.name, opens(r, 'choice:view'), { size: 18 }), key(171, 198, 160, 72, 'Map Setup', () => visit(u, 'map/setup'), { size: 19 }), setting(337, 198, w - 342, 72, 'Map Detail', DETAIL[o.detail], opens(r, 'choice:detail'), { size: 18 }),
    ])
  },
}
const within = (ranges: readonly number[], now: number, r: Room, pick: (n: number) => void, title: string) => ({ title, items: ranges.map((n) => ({ words: '', value: near(n, r.u.setup.units), chosen: Math.abs(n - now) < 1, pick: () => pick(n) })) })
const REACH = [0.5, 1, 1.5, 2.5, 5, 7.5, 10, 15, 25, 30, 40, 50, 75, 100, 150, 250, 500, 1000].map((n) => n * MILE)
const picked = <K extends string>(title: string, names: Record<K, string>, now: K, pick: (k: K) => void) => ({ title, items: (Object.keys(names) as K[]).map((k) => ({ words: names[k], chosen: k === now, pick: () => pick(k) })) })
const UP = { north: 'North Up', track: 'Track Up', heading: 'Heading Up' }, CONSTRAINTS = { off: 'Off', selected: 'Selected Only', next: 'Next & Selected', all: 'All' }, TRAFFIC = { all: 'All Traffic', advisories: 'Alerts & Advisories', alerts: 'Alerts Only' }
const BELOW: [number, string][] = [[Infinity, 'All'], [5000 * FOOT, 'Below 5,000 FT'], [10000 * FOOT, 'Below 10,000 FT'], [18000 * FOOT, 'Below 18,000 FT']] // a guess: the guide only says it filters by altitude
export const CHOICES: Choices = {
  airways: ({ u }) => picked('Select Airways', AIRWAYS, view(u).airways, (k) => { view(u).airways = k; view(u).chart.shown.airways = k !== 'off' }),
  detail: ({ u }) => ({ title: 'Select Detail Level', items: DETAIL.map((words_, i) => ({ words: words_, chosen: view(u).chart.detail === i, pick: () => { view(u).chart.detail = i as Chart['detail'] } })) }),
  view: (r) => ({ title: 'Select a View', items: [...r.u.setup.views.map((v, i) => ({ words: v.name, chosen: i === r.u.setup.view, pick: () => { r.u.setup.view = i } })), { words: 'Customize', pick: () => open(r.u, r.p, 'menu:customize') }] }),
  up: ({ u }) => picked('Select Orientation', UP, view(u).chart.up, (k) => { view(u).chart.up = k }),
  above: (r) => within(REACH.filter((n) => n >= 5 * MILE), view(r.u).chart.above ?? 0, r, (n) => { view(r.u).chart.above = n }, 'North Up Above'),
  least: (r) => within(RANGES.filter((n) => n <= view(r.u).chart.automatic.most), view(r.u).chart.automatic.least, r, (n) => { view(r.u).chart.automatic.least = n }, 'Auto Zoom Min'),
  most: (r) => within(RANGES.filter((n) => n >= view(r.u).chart.automatic.least), view(r.u).chart.automatic.most, r, (n) => { view(r.u).chart.automatic.most = n }, 'Auto Zoom Max'),
  vector: ({ u }) => ({ title: 'Track Vector Length', items: [30, 60, 120, 300, 600, 1200].map((n) => ({ words: '', value: n < 120 ? { text: String(n), unit: 'SEC' } : { text: String(n / 60), unit: 'MIN' }, chosen: view(u).chart.vector === n, pick: () => { view(u).chart.vector = n } })) }),
  constraints: ({ u }) => picked('Constraints', CONSTRAINTS, view(u).constraints, (k) => { view(u).constraints = k }),
  below: ({ u }) => ({ title: 'Show Airspaces', items: BELOW.map(([n, words_]) => ({ words: words_, chosen: view(u).below === n, pick: () => { view(u).below = n } })) }),
  notices: ({ u }) => ({ title: 'TFRs', items: [['off', 'Off'] as const, ...SERVICES].map(([n, words_]) => ({ words: words_, chosen: view(u).notices === n, pick: () => { view(u).notices = n } })) }),
  reach: (r, layer) => { const o = view(r.u).chart; return within(REACH, o.reach[layer as 'fix'] ?? Infinity, r, (n) => { o.reach[layer as 'fix'] = n }, 'Select Range') },
  zone: (r, name) => { const z = view(r.u).classes[name as Zone]; return within(REACH, z.range, r, (n) => { z.range = n }, 'Select Range') },
  product: (r, name) => { const z = view(r.u).weather[name]; return within(REACH, z.range, r, (n) => { z.range = n }, 'Select Range') },
  traffic: ({ u }) => picked('Traffic Type', TRAFFIC, view(u).traffic, (k) => { view(u).traffic = k }),
  service: ({ u }) => ({ title: 'Datalink Weather', items: SERVICES.map(([n, words_]) => ({ words: words_, chosen: view(u).link === n, pick: () => { view(u).link = n } })) }),
}
export const ENTRIES: Entries = {
  reserve: ({ u }) => ({ title: 'Fuel Reserve Time', kind: 'number', now: String(Math.round(view(u).reserve / 60)), unit: 'MIN', most: 3, accept: (t) => { const n = Number(t); if (!(n >= 0 && n <= 240)) return false; view(u).reserve = n * 60 } }),
  view: ({ u }) => ({ title: 'Map View Name', kind: 'letters', now: view(u).name, most: 12, accept: (t) => { if (!t.trim()) return false; view(u).name = t.trim() } }),
}
export const QUESTIONS: Questions = {
  view: (r) => ({ title: 'Restore Defaults', words: `Restore ${view(r.u).name} to its default name and settings?`, keys: [{ words: 'Cancel', press: () => undefined }, { words: 'OK', press: () => { r.u.setup.views[r.u.setup.view] = maps(`Map ${r.u.setup.view + 1}`) } }] }),
}
MENUS.customize = (r) => { const w = 300, x = (r.wide - w) / 2; return { shut: () => shut(r.p), widgets: [panel(x, 220, w, 260, { name: 'sheet', tint: '#050709', paint: (c) => { box(c, 0, 0, w, 260, 7, '#050709', INK.edge, 1.4); write(c, `Customize ${view(r.u).name}`, w / 2, 22, 19, INK.white, 'center') } }), key(x + 14, 264, w - 28, 62, 'Rename', opens(r, 'entry:view'), { size: 20 }), key(x + 14, 332, w - 28, 62, 'Restore Defaults', opens(r, 'question:view'), { size: 20 }), key(x + 14, 400, w - 28, 62, 'Close', () => shut(r.p), { size: 20 })] } }

// ---- its setting up ----

const TABS = ['Map', 'Aviation', 'Land', 'Traffic', 'Weather']
type Line = { words: string; on?: boolean; press?: (() => void) | null; right?: { words: string; value?: string | { text: string; unit: string }; press: (() => void) | null } | null; wide?: boolean; value?: string; title?: boolean }
export function setup(r: Room): Layout {
  const { u } = r, m = view(u), o = m.chart, tab = tabbed(u, 'map', TABS), room = u.setup.units, all: Line[] = []
  const flag = (words_: string, k: 'enhanced' | 'sight' | 'scale' | 'smart' | 'labels' | 'rose' | 'private') => all.push({ words: words_, on: m[k], press: () => { m[k] = !m[k] } })
  const range = (metres: number, name: string) => ({ words: 'Range', value: near(metres, room), press: opens(r, `choice:${name}`) })
  const layer = (words_: string, k: 'obstacles' | 'lines' | 'large' | 'medium' | 'small' | 'heliport' | 'vor' | 'ndb' | 'fix' | 'traffic' | 'airspaces' | 'runways') => all.push({ words: words_, on: o.shown[k] !== false, press: () => { o.shown[k] = o.shown[k] === false }, right: range(o.reach[k] ?? 250 * MILE, `reach/${k}`) })
  const none = (words_: string) => all.push({ words: words_, on: false, press: null, right: { words: 'Range', value: '', press: null } })
  const defaults = maps(m.name)
  let restore = () => { }
  if (tab === 'Map') {
    all.push({ words: 'Map Orientation', value: UP[o.up], press: opens(r, 'choice:up'), wide: true })
    all.push({ words: 'North Up Above', on: o.above !== null, press: () => { o.above = o.above === null ? 25 * MILE : null }, right: { words: 'Range', value: near(o.above ?? 25 * MILE, room), press: o.above === null ? null : opens(r, 'choice:above') } })
    all.push({ words: 'Auto Zoom', on: o.automatic.on, press: () => { o.automatic.on = !o.automatic.on; o.held = null }, right: { words: 'Settings', press: opens(r, 'menu:automatic') } })
    all.push({ words: 'Track Vector', on: o.shown.vector !== false, press: () => { o.shown.vector = o.shown.vector === false }, right: { words: 'Length', value: o.vector < 120 ? { text: String(o.vector), unit: 'SEC' } : { text: String(o.vector / 60), unit: 'MIN' }, press: opens(r, 'choice:vector') } })
    all.push({ words: 'Fuel Range Ring', on: !!o.shown.fuel, press: () => { o.shown.fuel = !o.shown.fuel }, right: { words: 'Reserve Time', value: { text: String(Math.round(m.reserve / 60)), unit: 'MIN' }, press: opens(r, 'entry:reserve') } })
    all.push({ words: 'Selected ALT Range Arc', on: o.shown.intercept !== false, press: () => { o.shown.intercept = o.shown.intercept === false } })
    all.push({ words: 'Constraints', value: CONSTRAINTS[m.constraints], press: opens(r, 'choice:constraints'), wide: true })
    all.push({ words: 'Glide Range Ring', value: 'Off', press: null, wide: true }) // aeroplanes alone (5-24)
    flag('Enhanced Range Ring', 'enhanced')
    all.push({ words: 'LAT/LON Lines', on: !!o.shown.grid, press: () => { o.shown.grid = !o.shown.grid } })
    all.push({ words: 'Field of View', on: m.sight, press: u.setup.vision.on ? () => { m.sight = !m.sight } : null })
    flag('TOPO Scale', 'scale')
    all.push({ words: 'Chart Color Scheme', value: m.night ? 'Night' : 'Day', press: () => { m.night = !m.night }, wide: true })
    restore = () => { Object.assign(o, { up: defaults.chart.up, above: null, automatic: defaults.chart.automatic, vector: 60, held: null }); Object.assign(o.shown, { vector: true, fuel: false, intercept: true, grid: false }); Object.assign(m, { constraints: defaults.constraints, reserve: defaults.reserve, enhanced: false, sight: false, scale: false, night: false }) }
  } else if (tab === 'Aviation') {
    all.push({ words: 'Airspaces', title: true })
    flag('Smart Airspace', 'smart')
    all.push({ words: 'Show Airspaces', on: o.shown.airspaces !== false, press: () => { o.shown.airspaces = o.shown.airspaces === false }, right: { words: 'Filter', value: BELOW.find(([n]) => n === m.below)?.[0] === Infinity ? 'All' : { text: `<${Math.round(m.below / FOOT / 1000)},000`, unit: 'FT' }, press: opens(r, 'choice:below') } })
    all.push({ words: 'TFRs', value: m.notices === 'off' ? 'Off' : SERVICES.find(([n]) => n === m.notices)![1], press: opens(r, 'choice:notices'), wide: true })
    flag('Altitude Labels', 'labels')
    for (const [z, words_] of [['bravo', 'Class B/TMA'], ['charlie', 'Class C/TCA'], ['delta', 'Class D'], ['restricted', 'Restricted'], ['military', 'MOA (Military)'], ['other', 'Other/ADIZ']] as const) all.push({ words: words_, on: m.classes[z].on, press: () => { m.classes[z].on = !m.classes[z].on }, right: range(m.classes[z].range, `zone/${z}`) })
    const way = (words_: string, own: 'low' | 'high', other: 'low' | 'high') => { const on = m.airways === own || m.airways === 'all'; all.push({ words: words_, on, press: () => { m.airways = on ? (m.airways === 'all' ? other : 'off') : m.airways === other ? 'all' : own; o.shown.airways = m.airways !== 'off' }, right: range(o.reach.airways ?? 50 * MILE, 'reach/airways') }) }
    way('Low Altitude Airways', 'low', 'high')
    way('High Altitude Airways', 'high', 'low')
    all.push({ words: 'Airports', title: true })
    flag('Private Airports', 'private')
    layer('Small Airports', 'small'); layer('Medium Airports', 'medium'); layer('Large Airports', 'large'); layer('Heliports', 'heliport')
    all.push({ words: 'VORs', title: true })
    layer('VORs', 'vor'); flag('Compass Rose', 'rose'); layer('NDBs', 'ndb'); layer('Intersections', 'fix')
    none('VRPs'); none('SafeTaxi')
    all.push({ words: 'Runway Extensions', on: o.extended, press: () => { o.extended = !o.extended } })
    restore = () => { o.reach = { ...defaults.chart.reach, obstacles: o.reach.obstacles, lines: o.reach.lines, traffic: o.reach.traffic }; o.shown = { ...defaults.chart.shown, obstacles: o.shown.obstacles, lines: o.shown.lines, traffic: o.shown.traffic, vector: o.shown.vector, fuel: o.shown.fuel, intercept: o.shown.intercept, grid: o.shown.grid }; o.extended = true; Object.assign(m, { smart: true, labels: true, rose: false, private: true, below: Infinity, classes: defaults.classes, airways: 'off', notices: defaults.notices }) }
  } else if (tab === 'Land') {
    layer('Obstacles', 'obstacles')
    if (r.s.profile.rotor) layer('Wires', 'lines'); else none('Wires')
    for (const n of ['Railroads', 'Rivers/Lakes', 'State/Province Borders', 'Local Roads', 'Local Highways', 'National Highways', 'Freeways', 'Small Cities', 'Medium Cities', 'Large Cities']) none(n) // the basemap has these, and there is none
    restore = () => { o.reach.obstacles = defaults.chart.reach.obstacles; o.reach.lines = defaults.chart.reach.lines; o.shown.obstacles = o.shown.lines = true }
  } else if (tab === 'Traffic') {
    layer('Traffic', 'traffic')
    all.push({ words: 'Traffic Type', value: TRAFFIC[m.traffic], press: opens(r, 'choice:traffic'), wide: true })
    restore = () => { o.shown.traffic = true; o.reach.traffic = defaults.chart.reach.traffic; m.traffic = 'all' }
  } else {
    all.push({ words: 'Stormscope', on: false, press: null, right: { words: 'Mode', value: '', press: null } })
    all.push({ words: 'Datalink Weather', value: SERVICES.find(([n]) => n === m.link)![1], press: opens(r, 'choice:service'), wide: true })
    for (const n of { sirius: ['NEXRAD', 'Lightning', 'Cell Movement', 'METAR', 'Cloud Tops', 'Echo Tops'], broadcast: ['NEXRAD', 'Lightning', 'METAR'], connext: ['NEXRAD', 'Lightning', 'METAR', 'IR Satellite'] }[m.link]) all.push({ words: n === 'NEXRAD' && m.link === 'connext' ? 'PRECIP' : n, on: m.weather[n].on, press: () => { const p = m.weather[n]; p.on = !p.on; if (p.on && n === 'NEXRAD') o.terrain = false; if (p.on && n === 'Cloud Tops') m.weather['Echo Tops'].on = false; if (p.on && n === 'Echo Tops') m.weather['Cloud Tops'].on = false }, right: range(m.weather[n].range, `product/${n}`) })
    restore = () => { m.weather = defaults.weather; m.link = defaults.link }
  }
  const x = 116, wide = r.wide - x - 6, high = 78, inner = wide - 20, rows: Widget[] = []
  let y = 4
  for (const l of all) {
    if (l.title) { rows.push(words(8, y + 14, l.words, 17, { ink: INK.label })); y += 30; continue }
    if (l.wide) rows.push(setting(0, y, inner, high - 6, l.words, l.value ?? '', l.press ?? null, { name: `${tab} ${l.words}` }))
    else if (l.right) {
      rows.push(toggle(0, y, inner * 0.62 - 4, high - 6, l.words, !!l.on, l.press ?? null, { name: `${tab} ${l.words}`, size: 18 }))
      rows.push(l.right.value === undefined ? key(inner * 0.62, y, inner * 0.38, high - 6, l.right.words, l.right.press, { size: 18, name: `${tab} ${l.words} ${l.right.words}` }) : setting(inner * 0.62, y, inner * 0.38, high - 6, l.right.words, l.right.value, l.right.press, { size: 15, large: 20, name: `${tab} ${l.words} ${l.right.words}` }))
    } else rows.push(toggle(0, y, inner, high - 6, l.words, !!l.on, l.press ?? null, { name: `${tab} ${l.words}`, size: 18 }))
    y += high
  }
  rows.push(key(0, y, inner, high - 6, 'Restore Defaults', restore, { size: 19, name: `${tab} defaults` }))
  y += high
  return { widgets: [ground(r, 'Map Setup', 'mapped'), ...tabs(r, 'map', TABS, 40, 430), pane(x - 6, 38, wide + 8, 606), ...foot(r, null)], lists: [list(`setup ${tab}`, x, 45, wide, 592, y, rows)] }
}
MENUS.automatic = (r) => { const o = view(r.u).chart.automatic, w = 330, x = (r.wide - w) / 2, room = r.u.setup.units; return { shut: () => shut(r.p), widgets: [panel(x, 240, w, 210, { name: 'sheet', tint: '#050709', paint: (c) => { box(c, 0, 0, w, 210, 7, '#050709', INK.edge, 1.4); write(c, 'Auto Zoom Settings', w / 2, 22, 19, INK.white, 'center') } }), setting(x + 12, 284, 150, 74, 'Min', near(o.least, room), opens(r, 'choice:least')), setting(x + 168, 284, 150, 74, 'Max', near(o.most, room), opens(r, 'choice:most')), key(x + 90, 366, 150, 72, 'Close', () => shut(r.p), { size: 20 })] } }

// ---- an airspace ----

const NAMES: Record<string, string> = { B: 'CL B', C: 'CL C', D: 'CL D', E: 'CL E', restricted: 'R', prohibited: 'P', military: 'MOA', warning: 'W', alert: 'A' }
export function airspace(r: Room): Layout {
  const { u, s, w, k } = r, a = w.database?.airspaces(s.flight.place, 400 * MILE).find((x) => x.identifier === u.space) ?? null, room = u.setup.units
  if (!a) return { widgets: [ground(r, 'Airspace Info', 'waypoint'), words(r.wide / 2, 300, 'No Airspace Selected', 20, { align: 'center' }), ...foot(r, null)] }
  const mid = { latitude: a.ring.reduce((n, p) => n + p.latitude, 0) / a.ring.length, longitude: a.ring[0].longitude + a.ring.reduce((n, p) => n + signed(p.longitude - a.ring[0].longitude), 0) / a.ring.length, altitude: 0 }
  const far = Math.max(...a.ring.map((p) => Math.hypot(p.latitude - mid.latitude, signed(p.longitude - mid.longitude) * Math.cos(mid.latitude)))) * 6371008, range = RANGES.find((n) => n > far * 1.1) ?? RANGES[RANGES.length - 1]
  const m: Chart = { ...chart(range), up: 'north', middle: mid, detail: 0 }, inside = s.altitude >= a.floor && s.altitude <= a.ceiling, floor = a.floor <= 0 ? { text: 'Surface', unit: '' } : altitude(a.floor, room)
  return { widgets: [ground(r, 'Airspace Info', 'waypoint'), zone(0, 32, r.wide, 706, { name: 'airspace', paint: (c) => {
    a.name.split(' ').reduce<string[]>((l, t) => { const last = l[l.length - 1]; if (last !== undefined && last.length + t.length < 22) l[l.length - 1] = `${last} ${t}`; else l.push(t); return l }, []).slice(0, 2).forEach((t, i) => write(c, t, 10, 22 + i * 22, 18, INK.white))
    c.beginPath(); c.arc(r.wide * 0.56, 34, 25, 0, 7); c.strokeStyle = '#d050d0'; c.lineWidth = 3; c.stroke()
    write(c, NAMES[a.class] ?? 'OTHER', r.wide * 0.56, 35, (NAMES[a.class] ?? 'OTHER').length > 3 ? 14 : 17, INK.white, 'center')
    write(c, 'Status', r.wide * 0.82, 14, 15, INK.label, 'center')
    write(c, reading(s) && inside ? 'In Altitude Limits' : 'No Alarms', r.wide * 0.82, 40, 17, INK.white, 'center')
    line(c, [[0, 66], [r.wide, 66]], '#59616a', 1)
    write(c, 'MAX ALT:', r.wide * 0.55, 84, 15, INK.label); put(c, { ...altitude(a.ceiling, room), unit: `${altitude(a.ceiling, room).unit} MSL` }, r.wide - 10, 84, 18, INK.white, 'right')
    write(c, 'MIN ALT:', r.wide * 0.55, 108, 15, INK.label); put(c, a.floor <= 0 ? floor : { ...floor, unit: `${floor.unit} ${a.grounded ? 'AGL' : 'MSL'}` }, r.wide - 10, 108, 18, INK.white, 'right')
    const sight = plot(c, k, s, w, m, { key: `airspace ${r.wide}`, x: 0, y: 126, w: r.wide, h: 580, ring: 190, size: 15, units: room }, s.time)
    c.save(); c.translate(0, 126); for (const i of sight.items) if (i.kind === 'airspace' && (i.record as Airspace).identifier === a.identifier) line(c, i.points.map((p) => [p.x, p.y] as const), '#d9b3ff', 5); c.restore()
  } }), ...foot(r, null)] }
}
export function zoomed(u: Unit, s: Suite, clicks: number): void { scale(view(u).chart, s, clicks) }
