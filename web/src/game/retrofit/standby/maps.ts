// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The GI 275's maps: the Map page and the HSI Map page (109 to 137), the two weather
// pages' (147 to 168) and the Terrain page's (174 to 186), each the shared map in the
// round of the glass, with this unit's own marks over it.

import type { Airspace, Beacon } from '../../garmin/database'
import { type Item, project } from '../../garmin/map'
import { drag, found, home, panned, plot, point, type Sight, told } from '../chart'
import { box, clamp, type Context, D, FOOT, INK, line, MILE, put, width, write } from '../paint'
import { awareness, tells, unread, type World } from '../suite'
import { near as bands } from '../symbols'
import type { Widget } from '../touch'
import { altitude, distance, near, span } from '../units'
import { across } from './attitude'
import { keys as selectors, pointers, sources, toward } from './course'
import { about, bug, diamond, lubber, MIDDLE, press, round, TONE, tone, upward } from './glass'
import { type At, card, focused, headed, located, type Mapped, nose, open, RATIO, SIZE, type Skies, written } from './state'
import { ALOFT, TIMED } from './weather'

export const RING = 162
const name = (page: string): string => `standby ${page}`
export const sight = (x: At, page: string): Sight | undefined => x.k?.sights[name(page)]
// large is a drawing in the glass's own dots, so that a map is as sharp as it can be.
const large = (c: Context, f: () => void): void => { c.save(); c.scale(1 / RATIO, 1 / RATIO); f(); c.restore() }

// kinds are the classes of the database under the names of the unit's keys (116).
const KINDS: Record<string, string> = { B: 'Class B', C: 'Class C', D: 'Class D', restricted: 'Restricted', prohibited: 'Restricted', military: 'MOA' }
const reaching = (k: Skies, a: Airspace, range: number): boolean => { const kind = k.kinds[KINDS[a.class] ?? 'Other']; return kind.on && range <= kind.reach && k.show !== 'Off' && (k.show !== 'Below' || a.floor <= k.ceiling) }
const distant = (a: Airspace, height: number): boolean => height < a.floor - 1500 * FOOT || height > a.ceiling + 1500 * FOOT // (116)
// airy is the world with only those airspaces and airways the pilot wants to see in it. What a smart airspace leaves faint is handed back.
function airy(x: At, page: 'Map' | 'HSI Map', faint: Airspace[]): World {
  const { s, u, w } = x, k = u.skies, base = w.database, range = u.charts[page].range, roads = u.airways[page]
  if (!base) return w
  const wanted = (one: Airspace): boolean => {
    if (page === 'HSI Map') return k.card === 'All' || (k.card === 'Below' && one.floor <= k.ceiling)
    if (!reaching(k, one, range)) return false
    if (!k.smart || !distant(one, s.flight.place.altitude)) return true
    faint.push(one)
    return false
  }
  const database = Object.create(base, {
    airspaces: { value: (...a: Parameters<typeof base.airspaces>) => base.airspaces(...a).filter(wanted) },
    within: { value: (...a: Parameters<typeof base.within>) => base.within(...a).filter((f) => page !== 'Map' || !('private' in f.record) || !f.record.private || (u.strips.on && range <= u.strips.reach)) },
    ways: { value: (...a: Parameters<typeof base.ways>) => base.ways(...a).filter((one) => { const high = /^[JQ]/.test(one.airway); return (high ? roads.high : roads.low) && range <= (high ? roads.reach.high : roads.reach.low) }) },
  }) as typeof base
  return { ...w, database }
}

function chart(c: Context, x: At, page: Mapped | 'Terrain' | 'window', options: { ring: number; y?: number }): Sight | null {
  const { k, s, u } = x
  if (!k) return null
  const m = page === 'Terrain' || page === 'window' ? u.terrain.chart : u.charts[page], faint: Airspace[] = [], w = page === 'Map' || page === 'HSI Map' ? airy(x, page, faint) : x.w
  let seen: Sight | null = null
  const held = m.up
  if (page === 'Map') m.extended = u.extension.on && m.range <= u.extension.reach
  if (!headed(u) && m.up === 'heading') m.up = 'track' // (120)
  large(c, () => {
    seen = plot(c, k, s, w, m, { key: name(page), x: 0, y: 0, w: SIZE, h: SIZE, ring: options.ring * RATIO, middle: { x: SIZE / 2, y: (options.y ?? MIDDLE) * RATIO }, size: 25, units: u.units, plain: true })
    for (const a of faint) line(c, a.ring.map((p) => { const q = project(seen!.view, p); return [q.x, q.y] as const }), '#565d63', 2.4, true)
    if (page === 'Map') overlays(c, x, seen!)
  })
  m.up = held
  return seen
}
// overlays are what the Map page can add: an airspace's top and foot in hundreds of feet, and a compass round each VOR (116, 119).
function overlays(c: Context, x: At, seen: Sight): void {
  const { u } = x, range = u.charts.Map.range
  if (u.skies.labels && range <= u.skies.reach) {
    const written: { x: number; y: number }[] = []
    for (const i of seen.items) {
      if (i.kind !== 'airspace') continue
      const a = i.record as Airspace, at = i.points.reduce((best, p) => (Math.hypot(p.x - SIZE / 2, p.y - SIZE / 2) < Math.hypot(best.x - SIZE / 2, best.y - SIZE / 2) ? p : best)), high = String(Math.round(a.ceiling / FOOT / 100)), low = a.floor <= 0 || a.grounded ? 'GND' : String(Math.round(a.floor / FOOT / 100))
      if (Math.hypot(at.x - SIZE / 2, at.y - SIZE / 2) > SIZE * 0.42 || written.some((p) => Math.hypot(p.x - at.x, p.y - at.y) < 60)) continue
      written.push(at)
      write(c, high, at.x, at.y - 13, 23, '#9cc4f2', 'center')
      line(c, [[at.x - 18, at.y], [at.x + 18, at.y]], '#9cc4f2', 2)
      write(c, low, at.x, at.y + 14, 23, '#9cc4f2', 'center')
    }
  }
  if (u.roses.on && range <= u.roses.reach) for (const i of seen.items) {
    if (i.kind !== 'vor') continue
    const at = i.points[0], north = (i.record as Beacon).variation - seen.view.up, r = 74
    c.beginPath()
    c.arc(at.x, at.y, r, 0, 7)
    c.strokeStyle = '#35c0d8'
    c.lineWidth = 1.6
    c.stroke()
    for (let n = 0; n < 36; n++) { const a = n * 10 * D + north, long = n % 9 === 0 ? 17 : n % 3 === 0 ? 11 : 6; line(c, [[at.x + r * Math.sin(a), at.y - r * Math.cos(a)], [at.x + (r - long) * Math.sin(a), at.y - (r - long) * Math.cos(a)]], '#35c0d8', 1.6) }
  }
}
const loop = (c: Context, r: number, thick = 2.4, y = MIDDLE): void => { c.beginPath(); c.arc(MIDDLE, y, r, 0, 7); c.strokeStyle = INK.black; c.lineWidth = thick + 2; c.stroke(); c.strokeStyle = INK.white; c.lineWidth = thick; c.stroke() }

const WORDS = { north: 'NORTH', track: 'TRK', heading: 'HDG' } as const
// paint is the Map page or one of the weather pages.
export function paint(c: Context, x: At, page: 'Map' | 'SXM WX' | 'FIS-B WX'): void {
  const { s, u, w } = x, m = u.charts[page], f = s.flight, up = !headed(u) && m.up === 'heading' ? 'track' : m.up, bearing = up === 'north' ? 0 : up === 'track' && f.speed > 2 ? f.track : f.heading
  c.fillStyle = '#0b1012'
  c.fillRect(0, 0, 480, 480)
  if (!u.failed.position || panned(m)) chart(c, x, page, { ring: RING })
  if (m.ring && !panned(m)) loop(c, RING)
  if (!located(u)) { c.fillStyle = 'rgba(0, 0, 0, 0.35)'; c.fillRect(0, 0, 480, 480); write(c, 'No GPS POS', MIDDLE, MIDDLE, 38, TONE.yellow, 'center', 600) }
  if (!w.database) write(c, 'NO DATA', MIDDLE, 186, 27, TONE.yellow, 'center', 600)
  upward(c, 66, 122, -bearing, WORDS[up])
  if (panned(m)) banner(c, x, page)
  else if (page === 'Map') weathered(c, x, 'Map')
}
// banner is what the pointer is on: how high the ground is, which way and how far (133).
function banner(c: Context, x: At, page: Mapped): void {
  const t = told(x.s, x.w, x.u.charts[page]), u = x.u.units
  c.fillStyle = 'rgba(8, 12, 14, 0.88)'
  c.fillRect(0, 0, 480, 72)
  write(c, 'ELEV:', MIDDLE - 6, 28, 24, TONE.label, 'right'); put(c, altitude(t?.height ?? null, u), MIDDLE + 4, 28, 25, INK.white)
  write(c, 'BRG:', 164, 56, 24, TONE.label, 'right'); put(c, written(x.u, x.s, located(x.u) ? (t?.bearing ?? null) : null, true), 172, 56, 25, INK.white)
  write(c, 'DIS:', 284, 56, 24, TONE.label, 'right'); put(c, distance(located(x.u) ? (t?.distance ?? null) : null, u), 292, 56, 25, INK.white)
}
// weathered is which weather a map has been asked to show, struck out as none is received (131).
function weathered(c: Context, x: At, page: 'Map' | 'HSI Map'): void {
  const { u } = x, asked = u.layers[page]
  if (!u.legend || !asked.length) return
  asked.slice(0, 4).forEach((one, k) => {
    const y = 330 + k * 22, words = TIMED[one] ?? one, wide = width(c, words, 14) + 12
    box(c, 126 - 12, y - 10, wide, 20, 2, 'rgba(0, 0, 0, 0.8)', '#7f8a93', 1)
    write(c, words, 120, y + 1, 14, '#9aa4ac')
    line(c, [[116, y + 8], [114 + wide - 2, y - 8]], TONE.yellow, 1.8)
  })
}
const titles: Partial<Record<Item['kind'], string>> = { airport: 'Waypoint Info', heliport: 'Waypoint Info', vor: 'Waypoint Info', dme: 'Waypoint Info', ndb: 'Waypoint Info', fix: 'Waypoint Info', airspace: 'Airspace Info' }
// keys are the map's: its range, and once it has been touched what lies there (133).
export function keys(x: At, page: 'Map' | 'SXM WX' | 'FIS-B WX', set: () => void): Widget[] {
  const { u } = x, m = u.charts[page], at = () => sight(x, page), moved = panned(m), out: Widget[] = [
    { kind: 'zone', x: 0, y: 0, w: 480, h: 434, name: 'map', tap: (left, down) => point(m, at(), left * RATIO, down * RATIO), move: (left, down) => drag(m, at(), left * RATIO, down * RATIO) },
    press('range', 6, 262, 114, 52, { value: near(m.range, u.units), size: 26, tint: INK.white, bright: focused(u) === 'range' }, set),
  ]
  const things = found(m, at()).filter((i) => titles[i.kind])
  if (moved) {
    out.push(press('Back', 22, 180, 72, 72, { label: 'Back', sign: 'back', over: true, size: 24, ink: INK.white }, () => home(m)))
    if (things.length > 1) out.push(press('Next', 364, 256, 110, 54, { label: 'Next', size: 27, ink: INK.white }, () => { m.chosen++ }))
    if (things.length) out.push(press('Info', 126, 344, 232, 84, { label: titles[things[0].kind], value: things[0].name, size: 23, large: 30, tint: INK.white }, () => { u.subject = { kind: things[0].kind as NonNullable<typeof u.subject>['kind'], record: things[0].record }; open(u, 'Info') }))
  }
  if (page !== 'Map' && !things.length) out.push(press('Time Stamps', 178, 372, 124, 58, { label: 'Time\nStamps', size: 22, ink: INK.white }, () => open(u, `Time Stamps:${page}`)))
  if (page !== 'Map' && u.layers[page].some((l) => ALOFT.includes(l))) out.push(press('WX ALT', 22, 322, 122, 60, { label: 'WX ALT', value: u.level ? altitude(u.level, u.units) : 'Surface', size: 20, large: 25, bright: focused(u) === 'level' }, () => { u.focus[page] = 'level'; u.used = x.s.time }))
  return out
}

// ---- the compass over the map ----

export function rose(c: Context, x: At): void {
  const { s, u } = x, f = s.flight, up = card(u, s, nose(u, s)), known = headed(u)
  if (located(u)) chart(c, x, 'HSI Map', { ring: RING }); else { c.fillStyle = '#5c5a1c'; c.fillRect(0, 0, 480, 480) }
  // the card's own dark band round the map
  c.beginPath()
  c.arc(MIDDLE, MIDDLE, 250, 0, 7)
  c.arc(MIDDLE, MIDDLE, 172, 7, 0, true)
  c.fillStyle = 'rgba(0, 0, 0, 0.62)'
  c.fill('evenodd')
  round(c, up, 236, 200, 25)
  if (u.charts['HSI Map'].ring) loop(c, RING, 2)
  pointers(c, x, up, 176, 150)
  about(c, card(u, s, s.bugs.heading, true) - up, () => bug(c, 236))
  if (located(u) && f.speed > 2) about(c, card(u, s, f.track) - up, () => diamond(c, 226))
  lubber(c, written(u, s, nose(u, s)), known, 76)
  if (!located(u)) write(c, 'No GPS POS', MIDDLE, 200, 36, TONE.yellow, 'center', 600)
  if (!x.w.database) write(c, 'NO DATA', MIDDLE, 172, 24, TONE.yellow, 'center', 600)
  c.fillStyle = 'rgba(0, 0, 0, 0.78)'
  c.fillRect(0, 386, 480, 50)
  across(c, x, 404, 'rgba(0, 0, 0, 0)')
  const to = u.source === 'gps' ? toward(x, 'gps') : s.heard[u.source]
  if (to && to.distance !== null) { put(c, distance(to.distance, u.units), 182, 425, 17, tone(u.source), 'center'); write(c, span(f.speed > 5 ? to.distance / f.speed : null), 298, 425, 17, tone(u.source), 'center') }
  sources(c, x, 291)
  if (unread(s, 'navigator')) { box(c, 202, 324, 76, 18, 2, INK.white, INK.black, 1); write(c, 'MSG', MIDDLE, 333, 14, INK.black, 'center', 700) }
  weathered(c, x, 'HSI Map')
}
export const roses = (x: At, set: (focus: 'heading' | 'course' | 'range') => void): Widget[] => [
  press('range', 26, 220, 104, 42, { value: near(x.u.charts['HSI Map'].range, x.u.units), size: 25, tint: INK.white, chosen: focused(x.u) === 'range' }, () => set('range')),
  ...selectors(x, 322, set),
]

// ---- the ground ----

const IDENTIFIER = 'HTER-FLTA'
// state is what the terrain system says of itself, in words (186).
export function state(x: At): { words: string; bright: string } | null {
  const { s, u, w } = x, a = s.alerts[0]
  if (!w.relief) return { words: 'TER FAIL', bright: TONE.yellow }
  if (!located(u)) return { words: 'TER N/A', bright: TONE.yellow }
  if (a) return { words: a.level === 'warning' ? 'PULL UP' : tells(a).tag, bright: a.level === 'warning' ? TONE.red : TONE.yellow }
  const said = awareness(s, w)
  return said && said !== 'RP MODE' ? { words: said, bright: said === 'TER TEST' ? INK.white : TONE.yellow } : null
}
function legend(c: Context, x: At): void {
  const all = bands(x.s.profile.rotor), draw = (side: 1 | -1, title: string[], rows: readonly { above: number; colour: string }[]) => {
    const top = 316, high = 25
    title.forEach((t, k) => write(c, t, MIDDLE + side * 200, 284 + k * 20 + (title.length < 2 ? 14 : 0), 19, TONE.label, 'center'))
    // each band to its foot, down the edge of the glass outside the ring
    rows.forEach((b, k) => {
      c.save()
      c.beginPath()
      c.rect(side < 0 ? 0 : MIDDLE + 60, top + k * high, 180, high)
      c.clip()
      c.beginPath()
      c.rect(0, 0, 480, 480)
      c.arc(MIDDLE, MIDDLE, 176, 0, 7)
      c.fillStyle = b.colour
      c.fill('evenodd')
      c.restore()
    })
    rows.forEach((b, k) => {
      const y = top + (k + 1) * high, at = clamp(MIDDLE + side * (Math.sqrt(Math.max(0, 176 ** 2 - (y - MIDDLE) ** 2)) + 24), 34, 446)
      write(c, x.u.units.altitude === 'feet' ? String(Math.round(b.above / FOOT)) : String(Math.round(b.above)), at, y - 1, 16, INK.black, 'center', 700)
      write(c, x.u.units.altitude === 'feet' ? String(Math.round(b.above / FOOT)) : String(Math.round(b.above)), at - 0.8, y - 1.8, 16, INK.white, 'center', 700)
    })
    write(c, x.u.units.altitude === 'feet' ? 'FT' : 'M', MIDDLE + side * 188, top + 10, 14, INK.white, 'center', 600)
  }
  draw(-1, ['TER'], all.ground)
  draw(1, ['OBST', 'Wire'], all.obstacles)
}
export function ground(c: Context, x: At): void {
  const { s, u } = x, m = u.terrain.chart, arc = u.terrain.view === 'arc', y = arc ? 320 : MIDDLE, r = arc ? 230 : RING, words = state(x)
  c.fillStyle = INK.black
  c.fillRect(0, 0, 480, 480)
  m.shown.plan = u.terrain.plan
  if (located(u) && x.w.relief) chart(c, x, 'Terrain', { ring: r, y })
  if (arc) sector(c, MIDDLE, y, r); else { loop(c, r); loop(c, r / 2, 2) }
  const half = near(m.range / 2, u.units), wide = width(c, `${half.text}${half.unit}`, 18) + 4, left = arc ? MIDDLE - r * 0.5 : MIDDLE - r / 2, high = arc ? y - r * 0.29 - 14 : MIDDLE - 12
  if (!arc) { box(c, left - wide / 2, high - 13, wide, 26, 3, INK.black, INK.white, 1.4); put(c, half, left, high + 1, 20, INK.white, 'center') }
  if (u.terrain.legend) legend(c, x)
  upward(c, 66, 110, -nose(u, s), headed(u) ? 'HDG' : 'TRK')
  write(c, 'GSL', MIDDLE, 20, 24, INK.black, 'center', 700); write(c, 'GSL', MIDDLE - 1, 19, 24, TONE.label, 'center', 600)
  const f = altitude(located(u) ? Math.round(s.flight.place.altitude / (10 * FOOT)) * 10 * FOOT : null, u.units)
  put(c, f, MIDDLE + 2, 50, 31, INK.black, 'center', 600); put(c, f, MIDDLE, 48, 31, INK.white, 'center', 600)
  if (words) { box(c, MIDDLE - 68, 366, 136, 32, 0, words.bright, INK.black, 1.4); write(c, words.words, MIDDLE, 383, 23, words.bright === TONE.red ? INK.white : INK.black, 'center', 600) }
  box(c, MIDDLE - 68, 400, 136, 32, 0, INK.black, INK.white, 1.4)
  write(c, IDENTIFIER, MIDDLE, 417, 22, INK.white, 'center')
}
function sector(c: Context, x: number, y: number, r: number): void {
  for (const [ink, thick] of [[INK.black, 4.4], [INK.white, 2.4]] as const) {
    c.beginPath()
    c.moveTo(x, y)
    c.arc(x, y, r, -150 * D, -30 * D)
    c.closePath()
    c.strokeStyle = ink
    c.lineWidth = thick
    c.stroke()
  }
}
export const reach = (x: At, set: () => void): Widget[] => [press('range', 6, 208, 102, 44, { value: near(x.u.terrain.chart.range, x.u.units), size: 25, tint: INK.white, chosen: focused(x.u) === 'range' }, set)]

// ---- the windows that come up ----

// warned is the ground ahead in a page of another kind when it warns (184).
export function warned(c: Context, x: At): void {
  const { s, u } = x, m = u.terrain.chart, range = m.range, a = s.alerts[0]
  box(c, 32, 30, 416, 404, 0, '#363e44')
  c.save()
  c.beginPath()
  c.rect(32, 30, 416, 242)
  c.clip()
  c.fillStyle = INK.black
  c.fillRect(32, 30, 416, 242)
  m.range = MILE
  m.shown.plan = false
  chart(c, x, 'window', { ring: 160, y: 184 })
  m.range = range
  sector(c, MIDDLE, 184, 160)
  const f = near(MILE, u.units), wide = width(c, f.text + f.unit, 20) + 14
  box(c, 104 - wide / 2, 104, wide, 26, 0, INK.black, INK.white, 1.4)
  put(c, f, 104, 118, 21, INK.white, 'center')
  upward(c, 90, 214, -nose(u, s), headed(u) ? 'HDG' : 'TRK')
  c.restore()
  if (!a) return
  const bright = a.level === 'warning'
  box(c, 108, 378, 264, 38, 0, bright ? TONE.red : TONE.yellow, INK.black, 2)
  write(c, bright ? 'PULL UP' : tells(a).tag, MIDDLE, 398, 28, bright ? INK.white : INK.black, 'center', 600)
}
