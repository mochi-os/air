// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// How this unit draws a map, on whichever page one stands: the chart with what the
// pilot has asked to see of it, its compass ring, north and range, the airspaces'
// heights, his own waypoints, and the bar along the foot with the needle and the leg
// (3-5, 3-6).

import type { Airspace, Way } from '../../garmin/database'
import { destination, geodesic, type Place } from '../../earth'
import { navigator, type Navigator, read } from '../../garmin/guidance'
import { type Item, project, type View } from '../../garmin/map'
import { at, length } from '../../garmin/path'
import type { Leg, Plan } from '../../garmin/plan'
import { type Contact } from '../../garmin/traffic'
import { type Chart, drag, type Look, plot, point, RANGES, scale as step, type Sight, tag } from '../chart'
import { box, type Context, D, FOOT, INK, line, put, shape, width, within, write } from '../paint'
import { here, type Suite, type World } from '../suite'
import { LAND } from '../symbols'
import { type Widget, zone } from '../touch'
import { near as short } from '../units'
import * as units from '../units'
import { mark, picture } from './icons'
import { signal } from './signal'
import { type Desk, owned, type Space } from './state'

export interface Area { x: number; y: number; w: number; h: number }
// sort is which of the setup's kinds an airspace is; one that is prohibited is always shown.
export const sort = (a: Airspace): Space | 'prohibited' => {
  const c = a.class.toUpperCase()
  return c === 'PROHIBITED' ? 'prohibited' : c === 'B' || c === 'TMA' || c === 'AWY' ? 'b' : c === 'C' || c === 'CTA' ? 'c' : c === 'A' || c === 'D' ? 'd' : c === 'RESTRICTED' || c === 'DANGER' ? 'restricted' : c === 'MILITARY' || c === 'MOA' ? 'military' : 'other'
}
const high = (name: string): boolean => /^(J|Q|U)/.test(name)
// lens is the world with only what the pilot has asked to see of its airspaces and airways at a range.
export function lens(d: Desk, range: number): World {
  const base = d.w.database, m = d.u.mapping
  if (!base) return d.w
  const database = Object.create(base) as typeof base
  database.airspaces = (place, radius) => base.airspaces(place, radius).filter((a) => { const s = sort(a); return s === 'prohibited' || (range <= m.spaces[s] && a.floor <= m.below) })
  database.ways = (place, radius): Way[] => (m.airways === 'off' ? [] : base.ways(place, radius).filter((w) => m.airways === 'all' || high(w.airway) === (m.airways === 'high')))
  return { ...d.w, database }
}
// The bands of height the traffic is shown in, m below and above (5-89).
export const BANDS = { normal: [-2700, 2700], above: [-2700, 9900], below: [-9900, 2700], unrestricted: [-9900, 9900] } as const
export const seen = (d: Desk, all: readonly Contact[], sorts: 'all' | 'advisories' | 'alerts' = 'all'): Contact[] => {
  const [least, most] = BANDS[d.u.mapping.altitudes]
  return all.filter((c) => (c.level === 'advisory' || c.height === null || (c.height >= least * FOOT && c.height <= most * FOOT)) && (sorts === 'all' || c.level === 'advisory' || (sorts === 'advisories' && c.level === 'near')))
}

export interface Plate extends Area { key: string; ring: number; middle?: { x: number; y: number }; arc?: boolean; bands?: Look['bands']; compass?: 'off' | 'on' | 'enhanced'; north?: { x: number; y: number; bare?: boolean } | null; range?: boolean; size?: number; traffic?: 'all' | 'advisories' | 'alerts' }
// chart draws one in its place.
export function chart(c: Context, d: Desk, m: Chart, a: Plate): Sight | null {
  if (!d.k) return null
  const { u, w } = d, how = u.mapping, size = a.size ?? 19
  const s: Suite = { ...d.s, contacts: seen(d, d.s.contacts, a.traffic ?? how.traffic), profile: { ...d.s.profile, fuel: { ...d.s.profile.fuel, reserve: how.reserve } } }
  const world = w.database ? lens(d, m.range) : w, chosen: Chart = { ...m, shown: { ...m.shown, airways: how.airways !== 'off' && m.shown.airways !== false, airspaces: m.shown.airspaces } }
  const sight = plot(c, d.k, s, world, chosen, { key: a.key, x: a.x, y: a.y, w: a.w, h: a.h, ring: a.ring, middle: a.middle, size: size * 0.86, units: u.settings.units, plain: true, bands: a.bands })
  c.save()
  c.translate(a.x, a.y)
  within(c, 0, 0, a.w, a.h, () => {
    const v = sight.view
    spaces(c, d, sight, m)
    mine(c, d, sight, m)
    heights(c, d, sight)
    if (a.compass !== 'off' && !m.middle) compass(c, d, v, a.compass ?? 'on', a.arc ?? false, size)
    if (a.north !== null) north(c, v, m, a.north ?? { x: 50, y: 40 }, size)
    if (a.range !== false) scale(c, d, v, m, { x: v.width - 18, y: v.height - 18 }, size)
    if (!signal(d).position) { box(c, a.w / 2 - 130, v.y + 30, 260, 40, 4, 'rgba(0,0,0,0.88)', INK.yellow, 1.4); write(c, 'No GPS Position', a.w / 2, v.y + 50, 27, INK.yellow, 'center') } // 2-122
  })
  c.restore()
  return sight
}
export function compass(c: Context, d: Desk, v: View, how: 'on' | 'enhanced', arc: boolean, size: number): void {
  const top = v.up - units.north(d.s.variation, d.u.settings.units), wide = arc ? 60 : 180
  c.beginPath()
  c.arc(v.x, v.y, v.ring, (-90 - wide) * D, (wide - 90) * D)
  c.strokeStyle = INK.white
  c.lineWidth = 2
  c.stroke()
  const step = how === 'enhanced' ? 5 : 30
  for (let k = 0; k < 360; k += step) {
    const angle = k * D - top, off = Math.atan2(Math.sin(angle), Math.cos(angle)) / D
    if (Math.abs(off) > wide) continue
    const sin = Math.sin(angle), cos = -Math.cos(angle), long = size * (k % 30 === 0 ? 0.62 : k % 10 === 0 ? 0.45 : 0.28), r = v.ring
    line(c, [[v.x + r * sin, v.y + r * cos], [v.x + (r - long) * sin, v.y + (r - long) * cos]], INK.white, 2)
    const letter = k % 90 === 0 ? 'NESW'[k / 90] : how === 'enhanced' && k % 30 === 0 ? String(k / 10).padStart(2, '0') : ''
    if (letter) write(c, letter, v.x + (r - size * 1.35) * sin, v.y + (r - size * 1.35) * cos, size * (k % 90 === 0 ? 1.05 : 0.85), INK.white, 'center', 600)
  }
  tag(c, v.range, v.x - v.ring * (arc ? 0.5 : 0.72), v.y - v.ring * (arc ? 0.866 : 0.72), size * 0.9, d.u.settings.units)
}
// north is the arrow to true north with the map's way up under it.
export function north(c: Context, v: View, m: Chart, at: { x: number; y: number; bare?: boolean }, size: number): void {
  c.save()
  c.translate(at.x, at.y)
  c.rotate(-v.up)
  shape(c, [[0, -size * 1.4], [size * 0.8, size], [0, size * 0.45], [-size * 0.8, size]], '#dfe3e8', INK.black, 1)
  c.rotate(v.up)
  write(c, 'N', 0, 0, size * 0.85, INK.black, 'center', 700)
  c.restore()
  if (at.bare) return // where the page says so elsewhere
  const up = m.above !== null && m.range > m.above ? 'north' : m.up
  const words = up === 'north' ? 'NORTH UP' : up === 'track' ? 'TRK UP' : 'HDG UP', wide = width(c, words, size * 0.74) + 8
  c.fillStyle = 'rgba(0,0,0,0.75)'
  c.fillRect(at.x - wide / 2, at.y + size * 1.3, wide, size * 0.95) // or a name on the map runs into it
  write(c, words, at.x, at.y + size * 1.75, size * 0.74, INK.white, 'center')
}
// scale is a length of the map to measure by, at its lower right: the ring's, or half of it.
export function scale(c: Context, d: Desk, v: View, m: Chart, at: { x: number; y: number }, size: number): void {
  const half = [...RANGES].reverse().find((r) => r <= m.range / 2.5) ?? m.range / 2, long = half * v.scale, x = at.x - long, y = at.y, high = long < size * 3.6 ? size * 0.95 : size * 0.75 // clear of its ends where it is too short to stand between them
  line(c, [[x, y - 8], [x, y], [at.x, y], [at.x, y - 8]], INK.black, 5)
  line(c, [[x, y - 8], [x, y], [at.x, y], [at.x, y - 8]], INK.white, 2.4)
  put(c, short(half, d.u.settings.units), at.x - long / 2, y - high - (high > size * 0.8 ? 4 : 0), size * 0.9, INK.white, 'center')
  if (m.automatic.on && !m.held) write(c, 'Auto', at.x - long / 2, y - high - size * 0.95, size * 0.8, INK.white, 'center')
}
const level = (altitude: number, grounded: boolean): string => (grounded && altitude <= 0 ? 'SFC' : altitude > 60000 * FOOT ? 'UNL' : String(Math.round(altitude / FOOT / 100)))
export const limits = (a: Airspace): [string, string] => [level(a.ceiling, false), a.floor <= 0 ? 'SFC' : `${level(a.floor, false)}${a.grounded ? ' AGL' : ''}`]
// spaces are the heights airspaces stand between. Smart Airspace dims those far above and below (3-26).
function spaces(c: Context, d: Desk, sight: Sight, m: Chart): void {
  const how = d.u.mapping, aloft = d.s.altitude, off = (1000 + 1000 * Math.min(1, Math.max(0, aloft / (10000 * FOOT)))) * FOOT, taken: { x: number; y: number }[] = [], v = sight.view
  for (const item of sight.items.filter((i) => i.kind === 'airspace')) {
    const a = item.record as Airspace, far = how.smart && (a.floor - aloft > off || aloft - a.ceiling > off)
    if (far) line(c, item.points.map((p) => [p.x, p.y] as const), 'rgba(0,0,0,0.55)', 3.4)
    if (m.range > how.labels || m.detail > 1) continue
    const p = item.points.find((q) => q.x > 40 && q.y > 70 && q.x < v.width - 60 && q.y < v.height - 90 && taken.every((t) => Math.hypot(t.x - q.x, t.y - q.y) > 44))
    if (!p) continue
    taken.push(p)
    const [ceiling, floor] = limits(a), ink = far ? INK.grey : INK.white, wide = Math.max(width(c, ceiling, 14), width(c, floor, 14)) + 8
    box(c, p.x - wide / 2, p.y - 17, wide, 34, 2, 'rgba(0,0,0,0.75)')
    write(c, ceiling, p.x, p.y - 8, 14, ink, 'center')
    if (sort(a) !== 'restricted' && sort(a) !== 'prohibited') { line(c, [[p.x - wide / 2 + 3, p.y], [p.x + wide / 2 - 3, p.y]], ink, 1.2); write(c, floor, p.x, p.y + 9, 14, ink, 'center') }
  }
}
// mine are the pilot's own waypoints, and what the measuring key is set to.
function mine(c: Context, d: Desk, sight: Sight, m: Chart): void {
  if (m.range > d.u.mapping.own) return
  for (const o of d.u.own) {
    const p = project(sight.view, o.place)
    if (p.x < -10 || p.y < -10 || p.x > sight.view.width + 10 || p.y > sight.view.height + 10) continue
    mark(c, d, owned(o), p.x, p.y, 20)
    write(c, o.name, p.x + 14, p.y - 12, 16, INK.white)
    sight.items.push({ kind: 'fix', name: o.name, record: { own: o.name }, points: [p] })
  }
}
// heights are the altitudes the plan crosses its waypoints at, where the setup asks for them (3-13).
function heights(c: Context, d: Desk, sight: Sight): void {
  const how = d.u.mapping.constraints, n = d.s.navigator
  if (how === 'off') return
  const from = n.legs.findIndex((l) => l.key === n.active), done = new Set<number>()
  for (const l of n.legs) {
    const limit = l.chosen ?? (how === 'all' ? l.limit : undefined), at = n.legs.indexOf(l)
    if (!limit || !l.place || done.has(l.key) || (how === 'next' && at < from)) continue
    done.add(l.key)
    const p = project(sight.view, l.place), text = `${Math.round(limit.altitude / FOOT)}FT`, wide = width(c, text, 15) + 10
    if (p.x < 0 || p.y < 0 || p.x > sight.view.width || p.y > sight.view.height) continue
    box(c, p.x + 14, p.y + 4, wide, 22, 3, 'rgba(0,0,0,0.8)', l.key === n.active ? INK.magenta : INK.white, 1.2)
    write(c, text, p.x + 14 + wide / 2, p.y + 16, 15, l.chosen ? INK.cyan : INK.white, 'center')
    if (limit.rule === 'at' || limit.rule === 'below') line(c, [[p.x + 18, p.y + 6.5], [p.x + 10 + wide, p.y + 6.5]], INK.cyan, 1.4)
    if (limit.rule === 'at' || limit.rule === 'above') line(c, [[p.x + 18, p.y + 24], [p.x + 10 + wide, p.y + 24]], INK.cyan, 1.4)
  }
}
// ladder is the scale of the ground's colours by height (3-19).
export function ladder(c: Context, d: Desk, x: number, y: number, h: number): void {
  const set = d.u.settings.units, each = h / LAND.length
  box(c, x, y - 24, 118, h + 30, 4, 'rgba(0,0,0,0.7)')
  write(c, set.altitude === 'feet' ? 'FT' : 'M', x + 74, y - 10, 15, INK.label, 'center')
  LAND.forEach((b, i) => { c.fillStyle = b.colour; c.fillRect(x + 8, y + i * each, 26, each); write(c, units.altitude(Math.max(0, b.above), set).text, x + 108, y + (i + 0.5) * each, 15, INK.white, 'right') })
}

// ---- the bar at the foot ----

const arrow = (c: Context, x: number, y: number, ink: string): void => { line(c, [[x - 13, y], [x + 5, y]], ink, 3); shape(c, [[x + 14, y], [x + 3, y - 7], [x + 3, y + 7]], ink) }
export const DIRECT = (c: Context, x: number, y: number, ink: string, size = 22): void => { line(c, [[x - size, y], [x + size * 0.7, y]], ink, 2.6); shape(c, [[x + size * 1.15, y], [x + size * 0.6, y - 6], [x + size * 0.6, y + 6]], ink); write(c, 'D', x - size * 0.1, y, size, ink, 'center', 700) }
const NAMES: Record<string, string> = { initial: 'iaf', intermediate: '', final: 'faf', missed: 'map' }
export const role = (l: Leg | null | undefined): string => (!l ? '' : l.path === 'HM' && l.segment === 'missed' ? 'mahp' : l.path === 'HM' ? '' : l.role ? NAMES[l.role] : '') // 3-81
// status is the leg flown, from, to and next, over the needle (3-6).
export function status(c: Context, d: Desk, x: number, y: number, w: number, h: number): void {
  const n = d.s.navigator, r = read(n, here(d.s)), i = n.legs.findIndex((l) => l.key === n.active), middle = x + w / 2, direct = n.start !== null && !n.start.vectors, top = y + h * 0.29, foot = y + h * 0.74
  box(c, x, y, w, h, 5, 'rgba(0,0,0,0.88)', INK.edge, 1.6)
  const name = (l: Leg | undefined | null, at: number, ink: string): void => {
    const text = l?.name || '______', extra = role(l), wide = width(c, text, 22)
    write(c, text, at - (extra ? 14 : 0), top, 22, ink, 'center')
    if (extra) write(c, extra, at + wide / 2 - 8, top + 3, 15, ink)
  }
  if (r) {
    if (direct || i <= 0) DIRECT(c, x + w * 0.24, top, INK.magenta, 18)
    else { name(n.legs[i - 1], x + w * 0.16, INK.white); arrow(c, x + w * 0.325, top, INK.magenta) }
    if (n.start?.vectors) write(c, 'VTF', x + w * 0.24, top, 20, INK.magenta, 'center')
    name(r.leg, middle, INK.magenta)
    const next = n.legs[i + 1]
    if (next && next.segment !== 'missed') { arrow(c, x + w * 0.68, top, INK.white); name(next, x + w * 0.84, INK.white) }
  } else {
    write(c, '______', x + w * 0.16, top, 22, INK.white, 'center')
    arrow(c, x + w * 0.325, top, INK.magenta)
    write(c, '______', middle, top, 22, INK.magenta, 'center')
    arrow(c, x + w * 0.68, top, INK.white)
    write(c, '______', x + w * 0.84, top, 22, INK.white, 'center')
  }
  line(c, [[x + 6, y + h * 0.5], [x + w - 6, y + h * 0.5]], INK.edge, 1.2)
  for (const k of [-1, -0.5, 0.5, 1]) { c.beginPath(); c.arc(middle + k * w * 0.36, foot, 4, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 1.8; c.stroke() }
  shape(c, [[middle, foot - 9], [middle + 7, foot], [middle, foot + 9], [middle - 7, foot]], INK.white)
  if (!r) return
  const share = r.across / r.scale, at = middle - Math.max(-1, Math.min(1, share)) * w * 0.36
  if (Math.abs(share) > 1) write(c, units.joined(units.distance(Math.abs(r.across), d.u.settings.units)), middle + (share > 0 ? -1 : 1) * w * 0.2, foot, 18, INK.magenta, 'center') // the needle is off its scale: how far instead
  shape(c, r.from ? [[at, foot + 11], [at - 10, foot - 9], [at + 10, foot - 9]] : [[at, foot - 11], [at - 10, foot + 9], [at + 10, foot + 9]], INK.magenta, INK.black, 1)
}
export interface Badge { sign: 'mast' | 'wire' | 'traffic' | 'terrain' | 'storm' | 'rain'; out?: boolean }
// badges are the small signs that say what lies over the map at this range (3-41).
export function badges(c: Context, all: readonly Badge[], x: number, y: number): void {
  all.forEach((b, i) => {
    const at = x + i * 32
    box(c, at, y, 29, 29, 3, 'rgba(0,0,0,0.85)', INK.edge, 1)
    if (b.sign === 'mast') { line(c, [[at + 9, y + 24], [at + 14.5, y + 7], [at + 20, y + 24]], INK.white, 2) }
    else if (b.sign === 'wire') { line(c, [[at + 6, y + 24], [at + 6, y + 8], [at + 14, y + 13], [at + 23, y + 8], [at + 23, y + 24]], INK.white, 1.8) }
    else if (b.sign === 'traffic') { shape(c, [[at + 14.5, y + 5], [at + 24, y + 14.5], [at + 14.5, y + 24], [at + 5, y + 14.5]], INK.white) }
    else picture(c, b.sign === 'storm' ? 'storm' : b.sign === 'rain' ? 'weather' : 'terrain', at + 14.5, y + 14.5, 25)
    if (b.out) for (const k of [1, -1]) line(c, [[at + 3, y + (k > 0 ? 3 : 26)], [at + 26, y + (k > 0 ? 26 : 3)]], INK.red, 2.6)
  })
}
// hand is the finger's own part of a map: a drag takes the ground with it, a tap puts the pointer down.
export const hand = (d: Desk, m: Chart, key: string, a: Area, still = false): Widget => zone(a.x, a.y, a.w, a.h, {
  name: `map ${key}`, move: still ? undefined : (x, y) => drag(m, d.k?.sights[key], x, y), tap: still ? undefined : (x, y) => point(m, d.k?.sights[key], x, y),
})
export const items = (d: Desk, key: string): Item[] => d.k?.sights[key]?.items ?? []

// ---- a plan drawn by itself ----

// fitted is where a map must stand and how far it must reach for all of a plan to lie on it.
function fitted(n: Navigator, a: Plate): { middle: Place; range: number } | null {
  const all = n.stretches.flatMap((t) => [...t.pieces, ...t.round].flatMap((o) => [0, 0.5, 1].map((share) => at(o, length(o) * share).place))), places = all.length ? all : n.legs.flatMap((l) => (l.place ? [l.place] : []))
  if (!places.length) return null
  const from = places[0], east = places.map((o) => { const g = geodesic(from, o); return g.distance * Math.sin(g.bearing) }), up = places.map((o) => { const g = geodesic(from, o); return g.distance * Math.cos(g.bearing) }), [w, e, s, t] = [Math.min(...east), Math.max(...east), Math.min(...up), Math.max(...up)]
  const middle = destination(from, Math.atan2((w + e) / 2, (s + t) / 2), Math.hypot((w + e) / 2, (s + t) / 2)), range = Math.max((e - w) / 2 / (a.w / 2 - 60), (t - s) / 2 / (a.h / 2 - 50), 600 / a.ring) * a.ring
  return { middle: { ...middle, altitude: 0 }, range }
}
export interface Preview { picture: (c: Context) => void; zoom: (way: number) => void; hand: Widget }
// preview is a plan on a map of its own, all of it in view until the pilot moves the map.
export function preview(d: Desk, plan: Plan, a: Plate): Preview {
  const m = d.u.charts.preview, own = d.s.navigator, make = (): Navigator => navigator(own.unit, plan), hold = (): void => { const f = m.middle ? null : fitted(make(), a); if (f) Object.assign(m, f) }
  return {
    zoom: (way) => { hold(); step(m, d.s, way) },
    hand: zone(a.x, a.y, a.w, a.h, { name: `map ${a.key}`, move: (dx, dy) => { hold(); drag(m, d.k?.sights[a.key], dx, dy) } }),
    picture: (c) => { const n = make(), f = m.middle ? null : fitted(n, a); chart(c, { ...d, s: { ...d.s, navigator: n } }, { ...m, ...f, up: 'north', above: null, pointer: null }, { ...a, compass: 'off' }) },
  }
}
