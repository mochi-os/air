// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Traffic page: the aircraft heard round this one, nose up, on two rings and nothing
// else (5-77 to 5-103). Its distances are in nautical miles and its heights in feet
// whatever the pilot's units are.

import { destination, geodesic, type Place } from '../../earth'
import { signed } from '../../garmin/path'
import { tag as written } from '../../garmin/map'
import type { Contact } from '../../garmin/traffic'
import { box, type Context, D, FOOT, INK, KNOT, line, MILE, shape, within, write } from '../paint'
import { airports, hush, TEST } from '../suite'
import { style } from '../symbols'
import { key, type Layout, words, zone } from '../touch'
import * as units from '../units'
import { choose, item, PAGE, quit, type Sheet, slide } from './frame'
import { type Area, seen } from './mapping'
import { disc, picture } from './icons'
import { ask, type Desk, type Page, type Mapping } from './state'

export const RANGES = [0.5, 1, 2, 4, 6, 12, 24, 40].map((n) => n * MILE) // a guess at the steps
const FILTERS: Record<Mapping['altitudes'], [string, string]> = { normal: ['Normal', 'NORM'], above: ['Above', 'ABV'], below: ['Below', 'BLW'], unrestricted: ['Unrestricted', 'UNR'] }
const VECTORS = { absolute: 'Absolute', relative: 'Relative', none: 'Off' } as const
const SPANS = [0, 15, 30, 60, 120, 180, 240, 300]
const spanned = (n: number): string => (n < 60 ? `${n} SEC` : `${n / 60} MIN`)
export const testing = (d: Desk): boolean => d.s.time - d.u.watched.tested < TEST
// surface is whether traffic on the ground is shown too: on it, or low near a field (5-97).
export const surface = (d: Desk): boolean => d.s.flight.grounded || airports(d.s, d.w, 5 * MILE).some((a) => d.s.flight.place.altitude - a.place.altitude < 1500 * FOOT)
const down = (d: Desk, o: Contact): boolean => { const ground = o.speed < 40 * KNOT ? d.w.relief?.at(o.place) : null; return !!ground && o.place.altitude - ground.height < 15 }

// pattern is what the test shows: one of each sort of aircraft (5-81).
function pattern(d: Desk): Contact[] {
  const { place, heading } = d.s.flight, one = (identifier: string, level: Contact['level'], turn: number, miles: number, height: number, trend: Contact['trend'], track: number | null): Contact => {
    const at = destination(place, heading + turn * D, miles * MILE)
    return { identifier, level, place: { ...at, altitude: place.altitude + height * FOOT }, distance: miles * MILE, bearing: heading + turn * D, relative: signed(turn * D), height: height * FOOT, trend, track: track === null ? null : heading + track * D, speed: 120 * KNOT }
  }
  return [one('TEST1', 'advisory', -90, 2, -200, 1, 90), one('TEST2', 'near', 45, 3.6, -1000, -1, null), one('TEST3', 'other', -40, 4, 1000, 0, 160)]
}
// mute stops the words of the alert that is up, and of no later one (2-112).
export function mute(d: Desk, identifier: string): void {
  d.u.silenced = identifier
  hush(d.s, 'Traffic')
}
export function contacts(d: Desk): Contact[] {
  if (testing(d)) return pattern(d)
  const low = surface(d)
  return seen(d, d.s.contacts).filter((o) => o.level === 'advisory' || low || !down(d, o))
}
export interface Scope extends Area { across: number; down: number; ring: number; size: number }
const spot = (d: Desk, a: Scope, o: Contact, range: number): { x: number; y: number; out: boolean } => {
  const g = geodesic(d.s.flight.place, o.place), angle = g.bearing - d.s.flight.heading, far = (g.distance / range) * a.ring, r = Math.min(far, a.ring)
  return { x: a.across + r * Math.sin(angle), y: a.down - r * Math.cos(angle), out: far > a.ring }
}
// scope is the picture itself, on the page or in the window an alert brings up.
export function scope(c: Context, d: Desk, a: Scope): void {
  const { s } = d, m = d.u.charts.traffic, f = s.flight, look = style(s.profile.rotor, a.size, a.size * 1.35), all = contacts(d), label = (miles: number, r: number): void => {
    const x = a.across - r * 0.72, y = a.down + r * 0.69, words = miles < 1 ? String(miles) : String(Math.round(miles * 10) / 10), wide = a.size * (words.length * 0.62 + 1.9)
    box(c, x - wide / 2, y - a.size * 0.68, wide, a.size * 1.36, 3, INK.black, INK.white, 1.2)
    write(c, words, x - a.size * 0.45, y, a.size, INK.white, 'center')
    write(c, 'NM', x + wide / 2 - 4, y + 2, a.size * 0.62, INK.white, 'right')
  }
  c.save()
  c.translate(a.x, a.y)
  within(c, 0, 0, a.w, a.h, () => {
    c.fillStyle = '#26292e'; c.fillRect(0, 0, a.w, a.h)
    disc(c, a.across, a.down, a.ring, INK.black, INK.white, 2); disc(c, a.across, a.down, a.ring / 2, null, INK.white, 2)
    for (let k = 0; k < 12; k++) disc(c, a.across + a.ring * Math.sin(k * 30 * D), a.down - a.ring * Math.cos(k * 30 * D), 3.6, INK.white)
    if (m.range <= 2 * MILE && surface(d)) runways(c, d, a, m.range)
    label(m.range / MILE, a.ring); label(m.range / 2 / MILE, a.ring / 2)
    shape(c, [[a.across, a.down - a.size * 0.9], [a.across + a.size * 0.62, a.down + a.size * 0.7], [a.across, a.down + a.size * 0.35], [a.across - a.size * 0.62, a.down + a.size * 0.7]], INK.white, INK.black, 1)
    for (const o of [...all].reverse()) {
      const p = spot(d, a, o, m.range), land = down(d, o)
      if (p.out && o.level !== 'advisory') continue
      const chosen = o.identifier === d.u.watched.chosen, colour = o.level === 'advisory' ? INK.yellow : land ? '#c9764a' : INK.white, to = (place: Place): { x: number; y: number } => { const g = geodesic(f.place, place), r = (g.distance / m.range) * a.ring, angle = g.bearing - f.heading; return { x: a.across + r * Math.sin(angle), y: a.down - r * Math.cos(angle) } }
      const moves = o.track !== null && m.vector > 0 && !p.out && m.motion !== 'none' && !(m.motion === 'relative' && f.grounded)
      if (moves) {
        const own = m.motion === 'relative' ? { x: f.speed * Math.sin(f.track), y: f.speed * Math.cos(f.track) } : { x: 0, y: 0 }, x = o.speed * Math.sin(o.track!) - own.x, y = o.speed * Math.cos(o.track!) - own.y, end = to(destination(o.place, Math.atan2(x, y), Math.hypot(x, y) * m.vector))
        c.save(); c.beginPath(); c.arc(a.across, a.down, a.ring, 0, 7); c.clip()
        line(c, [[p.x, p.y], [end.x, end.y]], o.level === 'advisory' ? INK.yellow : m.motion === 'relative' ? INK.lamp : INK.white, 2); c.restore()
      }
      if (chosen) disc(c, p.x, p.y, a.size * 1.25, null, INK.cyan, 2.4)
      c.save()
      c.translate(p.x, p.y)
      const turn = o.track === null ? 0 : o.track - f.heading
      c.rotate(turn)
      look.symbols[o.level](c, a.size * 1.35, { colour, lit: false, pointed: o.track !== null, beyond: p.out ? Math.atan2(p.x - a.across, a.down - p.y) - turn : null })
      c.restore()
      if (o.height !== null) write(c, written(o.height), p.x, p.y + (o.height >= 0 ? -1 : 1) * a.size * 1.55, a.size * 1.05, colour, 'center', 600)
      if (o.trend) { const x = p.x + a.size * 1.3, h = a.size * 0.55 * o.trend; line(c, [[x, p.y + h], [x, p.y - h]], colour, 2); shape(c, [[x, p.y - h * 1.5], [x + 4.5, p.y - h * 0.5], [x - 4.5, p.y - h * 0.5]], colour) }
    }
    if (m.motion !== 'none') write(c, m.motion === 'relative' && f.grounded ? 'RELATIVE MOTION - UNAVAILABLE' : `${VECTORS[m.motion].toUpperCase()} MOTION - ${spanned(m.vector)}`, a.across, a.h - a.size * 0.8, a.size * 0.95, INK.white, 'center')
    if (!s.receiving && !testing(d)) write(c, 'Unavailable', a.across, a.down - a.ring * 0.72, a.size * 1.5, INK.white, 'center')
  })
  c.restore()
}
function runways(c: Context, d: Desk, a: Scope, range: number): void { // the fields about, close in (5-97)
  const f = d.s.flight, at = (place: Place): [number, number] => { const g = geodesic(f.place, place), r = (g.distance / range) * a.ring, angle = g.bearing - f.heading; return [a.across + r * Math.sin(angle), a.down - r * Math.cos(angle)] }
  c.save()
  c.beginPath(); c.arc(a.across, a.down, a.ring, 0, 7); c.clip()
  for (const field of airports(d.s, d.w, 5 * MILE)) for (const r of field.runways) {
    const [one, two] = r.ends
    if (!one || !two) continue
    line(c, [at(one.place), at(two.place)], '#7c848c', Math.max(3, (r.width / range) * a.ring))
    if (range < 1.5 * MILE) for (const e of r.ends) { const [x, y] = at(e.place); write(c, e.name, x, y, a.size, INK.white, 'center') }
  }
  c.restore()
}

const PLATE: Scope = { x: PAGE.x, y: 0, w: PAGE.w, h: PAGE.h, across: 407, down: 240, ring: 214, size: 19 }
export const range = (d: Desk, way: number): void => { const m = d.u.charts.traffic, now = RANGES.findIndex((r) => r >= m.range * 0.999); m.range = RANGES[Math.max(0, Math.min(RANGES.length - 1, (now < 0 ? RANGES.length - 1 : now) + way))] }
export function traffic(d: Desk, p: Page): Sheet {
  const { u, s } = d, m = u.charts.traffic, how = u.mapping, all = contacts(d), one = all.find((o) => o.identifier === u.watched.chosen), threat = all.find((o) => o.level === 'advisory'), on = s.receiving, f = s.flight, act = item
  const by = (x: number, y: number): Contact[] => all.map((o) => ({ o, at: spot(d, PLATE, o, m.range) })).filter(({ o, at }) => (!at.out || o.level === 'advisory') && Math.hypot(at.x - x, at.y - y) < 44).sort((a, b) => Math.hypot(a.at.x - x, a.at.y - y) - Math.hypot(b.at.x - x, b.at.y - y)).map(({ o }) => o)
  const beside = one ? by(spot(d, PLATE, one, m.range).x, spot(d, PLATE, one, m.range).y).sort((a, b) => (a.identifier < b.identifier ? -1 : 1)) : [], closing = one && one.track !== null ? -(one.speed * Math.cos(one.track - one.bearing) - f.speed * Math.cos(f.track - one.bearing)) : null
  const over = ((): Layout | null => {
    switch (p.ask) {
      case 'menu': return slide(d, 'Traffic Menu', [
        { columns: 3, high: 84, items: [act('ADS-B Status', () => { s.receiving = !s.receiving }, { lamp: on }), act('Test', f.grounded ? () => { u.watched.tested = s.time; quit(d)() } : null), act('On Scene', () => { s.scene = !s.scene }, { lamp: s.scene })] },
        { columns: 3, high: 84, items: [act('Motion Vector', () => ask(d, 'motion'), { value: VECTORS[m.motion], size: 20, large: 25 }), act('Vector Duration', m.motion === 'none' ? null : () => ask(d, 'seconds'), { value: spanned(m.vector), size: 20, large: 25 }), act('Altitude Filter', () => ask(d, 'filter'), { value: FILTERS[how.altitudes][0], size: 20, large: 25 })] },
      ])
      case 'motion': return choose(d, 'Select Motion Vector', (['absolute', 'relative', 'none'] as const).map((k) => [VECTORS[k], k] as const), m.motion, (k) => { m.motion = k })
      case 'seconds': return choose(d, 'Select Vector Duration', SPANS.map((n) => [spanned(n), n] as const), m.vector, (n) => { m.vector = n })
      case 'filter': return choose(d, 'Select Altitude Filter', (['normal', 'above', 'below', 'unrestricted'] as const).map((k) => [FILTERS[k][0], k] as const), how.altitudes, (k) => { how.altitudes = k })
    }
    return null
  })()
  const x = PAGE.x + PAGE.w - 168, state = testing(d) ? 'Test' : on ? 'On' : 'Off', degree = units.angle(one?.track ?? null, s.variation, u.settings.units)
  return {
    ground: 'black', menu: () => ask(d, 'menu'), over, zoom: (way) => range(d, way),
    picture: (c) => {
      scope(c, d, PLATE)
      if (one && !spot(d, PLATE, one, m.range).out) { const at = spot(d, PLATE, one, m.range); shape(c, [[PAGE.x + at.x, at.y], [x, 10], [x, 200]], 'rgba(190,198,208,0.16)') }
    },
    widgets: [
      zone(PAGE.x, 0, PAGE.w, PAGE.h, { name: 'scope', press: () => { const at = u.touching.finger; const hit = at ? by(at.x - PAGE.x, at.y)[0] : undefined; u.watched.chosen = hit?.identifier ?? '' } }),
      zone(PAGE.x + 4, 4, 168, 150, { name: 'state', paint: (c) => {
        box(c, 0, 0, 168, 34, 5, 'rgba(6,8,12,0.9)', INK.edge, 1); picture(c, 'traffic', 20, 17, 25); write(c, 'Traffic', 42, 17, 22, INK.white)
        box(c, 0, 38, 168, 78, 5, 'rgba(6,8,12,0.9)', INK.edge, 1); write(c, 'ADS:', 10, 56, 18, INK.label); write(c, state, 56, 56, 21, INK.white)
        if (on && !testing(d) && surface(d)) write(c, '+SURF', 96, 56, 19, INK.white)
        write(c, 'ALT:', 10, 82, 18, INK.label); write(c, FILTERS[how.altitudes][1], 56, 82, 21, INK.white)
        write(c, s.scene ? 'ON SCENE' : '', 10, 104, 17, INK.lamp)
        box(c, 0, 120, 96, 28, 5, 'rgba(6,8,12,0.9)', INK.edge, 1); write(c, 'HDG UP', 48, 134, 18, INK.white, 'center')
      } }),
      zone(x, 4, 164, 190, { name: 'about', paint: (c) => {
        const ink = one ? INK.white : INK.dim, left = 12
        box(c, 0, 0, 164, 190, 5, 'rgba(6,8,12,0.92)', INK.edge, 1)
        write(c, one?.identifier ?? 'Traffic', 82, 22, 22, ink, 'center'); write(c, one ? (one.category ?? 'Aircraft') : 'Category', 82, 50, 20, ink, 'center')
        const rows: [string, units.Figure][] = [['CR:', { text: closing === null ? '____' : String(Math.round(closing / KNOT)), unit: 'KT' }], ['TRK:', degree], ['GS:', { text: one && one.track !== null ? String(Math.round(one.speed / KNOT)) : '____', unit: 'KT' }]]
        rows.forEach(([name, v], i) => { write(c, name, left, 84 + i * 32, 18, INK.label); write(c, v.unit === '°' ? units.joined(v) : v.text, v.unit === '°' ? 152 : 128, 84 + i * 32, 22, ink, 'right'); if (v.unit !== '°') write(c, v.unit, 152, 87 + i * 32, 14, ink, 'right') })
      } }),
      threat && !testing(d) ? key(x, 200, 164, 78, 'Mute Alert', u.silenced === threat.identifier ? null : () => mute(d, threat.identifier), { size: 23 })
        : key(x, 200, 164, 78, 'Next', beside.length > 1 ? () => { u.watched.chosen = beside[(beside.findIndex((o) => o.identifier === u.watched.chosen) + 1) % beside.length].identifier } : null, { size: 24 }),
      ...(testing(d) ? [words(PAGE.x + 407, 60, 'TEST MODE', 24, { align: 'center' })] : []),
    ],
  }
}
