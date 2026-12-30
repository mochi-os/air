// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The traffic and the terrain pages, their menus, and the windows that come up over any
// other page when the ground or an aircraft is a danger.
// (190-01717-10 Rev U, 2-42 to 2-47, sections 7 and 8.)

import { type Chart, chart, tag } from '../chart'
import { destination } from '../../earth'
import { signed } from '../../garmin/path'
import { draw, type Item, pick, type Scene, type Show, view as sighted } from '../../garmin/map'
import type { Contact } from '../../garmin/traffic'
import { bearing, box, type Context, D, fall, FOOT, INK, KNOT, line, MILE, put, shape, sign, width, write } from '../paint'
import { awareness, hush, magnetic, type Suite } from '../suite'
import { near as bands, style } from '../symbols'
import { key, type Layout, type Widget, zone } from '../touch'
import { altitude, near, UNITS } from '../units'
import { foot } from './frame'
import { badges, heard, overlays } from './map'
import { plot } from './legs'
import { blinks, page, type Room, type Unit, visit } from './state'
import { type Choices, FOOTER, menu, type Menus, opens, setting, STRIP, toggle } from './windows'

// ---- traffic ----

export const AROUND = [0.5, 1, 2, 4, 6, 12, 24, 40].map((n) => n * MILE) // the ranges of the outer ring: a guess, the guide leaves them to the receiver
const FILTERS = { normal: 'NORM', above: 'ABOVE', below: 'BELOW', unrestricted: 'UNREST' }
const KINDS: Record<string, string> = { Light: 'Light Aircraft', Small: 'Small Aircraft', Large: 'Large Aircraft', Heavy: 'Heavy Aircraft', Rotor: 'Rotorcraft', Glider: 'Glider', Vehicle: 'Surface Vehicle' }
export const PATTERN = 8 // s the test pattern stays
// pattern is what the self-test shows: an advisory below and climbing, one near and one that is neither.
function pattern(s: Suite): Contact[] {
  const f = s.flight, at = (degrees: number, miles: number, feet: number, level: Contact['level'], trend: Contact['trend']): Contact => ({ identifier: `TEST${miles}`, level, place: { ...destination(f.place, f.heading + degrees * D, miles * MILE), altitude: f.place.altitude + feet * FOOT }, distance: miles * MILE, bearing: f.heading + degrees * D, relative: degrees * D, height: feet * FOOT, trend, track: null, speed: 0 } as Contact)
  return [at(-90, 2, -200, 'advisory', 1), at(30, 3.6, -1000, 'near', -1), at(-30, 3.6, 1000, 'other', 0)]
}
const testing = (u: Unit): boolean => u.pattern !== null && u.clock - u.pattern < PATTERN
// closing is how fast a contact and this aircraft come together, m/s.
export function closing(s: Suite, t: Contact): number {
  if (t.track === null) return 0
  const f = s.flight, x = f.speed * Math.sin(f.track) - t.speed * Math.sin(t.track), y = f.speed * Math.cos(f.track) - t.speed * Math.cos(t.track)
  return x * Math.sin(t.bearing) + y * Math.cos(t.bearing)
}
// around is the disc of traffic, drawn for the page and for the window alike.
export function around(c: Context, r: Room, name: string, w: number, h: number, x: number, y: number, ring: number, range: number): Item[] {
  const { u, s } = r, f = s.flight, o = u.setup.traffic, rings = range > MILE ? [range, range / 2] : [range]
  c.beginPath(); c.arc(x, y, ring, 0, 7); c.fillStyle = INK.black; c.fill()
  const v = sighted(f.place, f.heading, range, ring, w, h, x, y), own = style(s.profile.rotor, 15, 17), all = testing(u) ? pattern(s) : s.contacts.filter((t) => heard(t, o.filter))
  const arrow = (d: Context, size: number) => { shape(d, [[0, -size * 0.75], [size * 0.42, size * 0.6], [-size * 0.42, size * 0.6]], '#c7ccd2', '#6d7378', 1) }
  const scene: Scene = {
    here: { place: f.place, track: f.track, heading: f.heading, speed: f.speed, turn: f.turn }, database: r.w.database, navigator: null, relief: null, bands: bands(s.profile.rotor), contacts: all, motion: o.motion === 'off' || (o.motion === 'relative' && f.grounded) ? 'none' : o.motion,
    within: ring, danger: null, seconds: o.duration, intercept: null, fuel: null, glide: null, wind: null,
  }
  const show: Show = { traffic: Infinity, ...(range <= 2 * MILE ? { runways: Infinity, large: Infinity, medium: Infinity, small: Infinity } : {}) } // the runways about while it watches the ground too (7-18)
  const marks = o.motion === 'relative' ? { ...own, motion: INK.green } : own
  const items = draw(c, v, scene, { ...marks, background: 'rgba(0,0,0,0)', symbols: { ...own.symbols, aircraft: arrow } }, show, null, s.time)
  for (const n of rings) {
    const size = (ring * n) / range
    c.beginPath(); c.arc(x, y, size, 0, 7); c.strokeStyle = '#dfe3e6'; c.lineWidth = 2; c.stroke()
    if (n === range) for (let k = 0; k < 12; k++) { c.beginPath(); c.arc(x + size * Math.sin(k * 30 * D), y - size * Math.cos(k * 30 * D), 3.2, 0, 7); c.fillStyle = INK.white; c.fill() }
    tag(c, n, x - size * 0.8, y - size * 0.6, 14, UNITS)
  }
  if (r.k.sights) r.k.sights[name] = { view: v, items }
  return items
}
const moved = (u: Unit, s: Suite): string => { const o = u.setup.traffic; return o.motion === 'off' ? '' : o.motion === 'relative' && s.flight.grounded ? 'RELATIVE MOTION – UNAVAILABLE' : `${o.motion.toUpperCase()} MOTION – ${o.duration < 60 ? `${o.duration} SEC` : `${o.duration / 60} MIN`}` }
const beneath = (r: Room, name: string, x: number, y: number): Item[] => pick(r.k.sights[name]?.items.filter((i) => i.kind === 'traffic') ?? [], x, y, 26)
export function traffic(r: Room): Layout {
  const { u, s } = r, o = u.setup.traffic, name = `traffic ${r.wide}`, x = r.wide / 2, y = 392, ring = Math.min(222, r.wide * 0.4), chosen = s.contacts.find((t) => t.identifier === u.contact) ?? null, room = u.setup.units
  const out: Widget[] = [zone(0, 0, r.wide, STRIP, {
    name: 'traffic', tap: (a, b) => { const all = beneath(r, name, a, b); u.contact = all[0]?.name ?? null },
    paint: (c) => {
      box(c, 0, 0, r.wide, STRIP, 0, fall(c, 0, STRIP, '#48494b', '#333436'))
      const off = !s.receiving && !testing(u)
      const items = around(c, r, name, r.wide, STRIP, x, y, ring, o.range), at = items.find((i) => i.kind === 'traffic' && i.name === chosen?.identifier)?.points[0]
      if (chosen && at) { // the one chosen, with lines to what is said of it
        c.beginPath(); c.arc(at.x, at.y, 17, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 2.4; c.stroke()
        for (const k of [r.wide - 138, r.wide - 4]) line(c, [[at.x, at.y], [k, 160]], 'rgba(210,214,218,0.55)', 2)
      }
      box(c, 2, 2, 126, 26, 4, '#0b0d0f', '#4a5057', 1); sign(c, 'traffic', 17, 15, 20); write(c, 'Traffic', 74, 16, 17, INK.white, 'center')
      box(c, 2, 30, 126, 48, 4, '#0b0d0f', '#4a5057', 1)
      write(c, 'ADS:', 54, 43, 15, INK.white, 'right'); write(c, testing(u) ? 'TEST' : s.receiving ? 'On' : 'Off', 60, 43, 15, INK.white)
      write(c, 'ALT:', 54, 64, 15, INK.white, 'right'); write(c, FILTERS[o.filter], 60, 64, 15, INK.white)
      box(c, 2, 80, 126, 26, 4, '#0b0d0f', '#4a5057', 1); write(c, 'HDG UP', 65, 94, 16, INK.white, 'center')
      if (s.scene) { box(c, 2, 108, 126, 26, 4, INK.white); write(c, 'ON-SCENE', 65, 122, 15, INK.black, 'center', 600) }
      if (room.altitude === 'metres') write(c, 'Altitudes in FT', 6, 148, 14, INK.white)
      if (off) { write(c, 'TRAFFIC STANDBY', x, y - 52, 22, INK.white, 'center', 600) } else if (testing(u)) write(c, 'TEST MODE', x, y + 84, 20, INK.white, 'center', 600)
      s.contacts.filter((t) => t.level === 'advisory' && t.distance > o.range).slice(0, 3).forEach((t, i) => write(c, `TA ${near(t.distance, UNITS).text}NM ${t.height === null ? '' : `${t.height < 0 ? '-' : '+'}${String(Math.abs(Math.round(t.height / FOOT / 100))).padStart(2, '0')}`}${t.trend > 0 ? '↑' : t.trend < 0 ? '↓' : ''}`, x, y + ring * 0.62 + i * 22, 20, INK.yellow, 'center', 600))
      write(c, moved(u, s), x, FOOTER - 14, 14, INK.white, 'center')
      if (chosen) {
        const a = r.wide - 138, row = (n: string, f: { text: string; unit: string }, k: number) => { write(c, n, a + 48, k, 15, INK.white, 'right'); put(c, f, r.wide - 12, k, 17, INK.white, 'right') }
        box(c, a, 2, 134, 158, 6, 'rgba(8,10,12,0.92)', '#59616a', 1)
        write(c, chosen.identifier, a + 67, 18, 17, INK.white, 'center', 600)
        write(c, KINDS[chosen.category ?? ''] ?? 'Aircraft', a + 67, 42, 15, INK.white, 'center')
        row('CR:', { text: String(Math.round(closing(s, chosen) / KNOT)), unit: 'KT' }, 70)
        row('TRK:', { text: chosen.track === null ? '___' : `${bearing(magnetic(s, chosen.track))}°`, unit: '' }, 94)
        row('GS:', { text: String(Math.round(chosen.speed / KNOT)), unit: 'KT' }, 118)
        write(c, 'AIRB/SURF', a + 67, 144, 13, INK.label, 'center')
      }
    },
  })]
  if (chosen) out.push(key(r.wide - 80, 166, 76, 62, 'Next', () => { const at = r.k.sights[name]?.items.find((i) => i.name === u.contact)?.points[0], all = at ? beneath(r, name, at.x, at.y) : [], k = all.findIndex((i) => i.name === u.contact); if (all.length > 1) u.contact = all[(k + 1) % all.length].name }, { size: 18 }))
  out.push(...foot(r, 'menu:traffic'))
  return { widgets: out }
}

// ---- terrain ----

export const GROUND = [0.5, 1, 2, 4, 10, 20, 40, 100].map((n) => n * MILE)
const about = (range: number, s: Suite, plan: boolean): Chart => ({ ...chart(range), up: 'heading', topography: false, terrain: true, extended: false, vector: 0, shown: { terrain: true, obstacles: true, lines: s.profile.rotor, plan, missed: plan }, reach: { obstacles: 10 * MILE, lines: 10 * MILE } })
// The danger's own range: the page goes to it by itself while it lasts (8-6).
export function closest(s: Suite, range: number): number {
  const place = s.alerts[0]?.place
  if (!place) return range
  const f = s.flight.place, far = Math.hypot(place.latitude - f.latitude, signed(place.longitude - f.longitude) * Math.cos(f.latitude)) * 6371008
  return GROUND.find((n) => n >= far * 1.15) ?? range
}
// over is the ground against the aircraft's height, with its rings.
function over(c: Context, r: Room, name: string, w: number, h: number, x: number, y: number, ring: number, range: number, arc: boolean, plan: boolean): Item[] {
  const { s, k } = r, units = r.u.setup.units
  const sight = plot(c, k, s, r.w, about(range, s, plan), { key: name, x: 0, y: 0, w, h, ring, middle: { x, y }, size: 15, plain: true, units }, s.time)
  for (const n of range > MILE ? [1, 0.5] : [1]) {
    c.beginPath(); c.arc(x, y, ring * n, arc ? -150 * D : 0, arc ? -30 * D : 7); c.strokeStyle = '#eef1f3'; c.lineWidth = 2.2; c.stroke()
    tag(c, range * n, x - ring * n * (arc ? 0.62 : 0.72), y - ring * n * (arc ? 0.785 : 0.69), 14, units)
  }
  if (arc) for (const a of [-60, 60]) line(c, [[x, y], [x + ring * Math.sin(a * D), y - ring * Math.cos(a * D)]], '#aab2ba', 1.4)
  c.save(); c.translate(34, 56); c.rotate(-sight.view.up); shape(c, [[0, -22], [11, 13], [0, 6], [-11, 13]], '#dfe3e8', INK.black, 1); c.rotate(sight.view.up); write(c, 'N', 0, 0, 13, INK.black, 'center', 700); c.restore()
  box(c, 4, 4, 68, 22, 3, 'rgba(0,0,0,0.85)', INK.white, 1); write(c, 'HDG UP', 38, 16, 14, INK.white, 'center')
  return sight.items
}
// scales is the two legends: what each colour of the ground, and of an obstacle, is above or below the aircraft (8-6).
function scales(c: Context, rotor: boolean, y: number): void {
  const all = bands(rotor)
  ;[['Terrain', all.ground], [rotor ? 'Obstacle Wire' : 'Obstacle', all.obstacles]].forEach(([title, b], i) => {
    const rows = b as typeof all.ground, x = 4 + i * 80, each = 25, h = rows.length * each + 50, names = (title as string).split(' ')
    box(c, x, y - h, 76, h, 5, 'rgba(4,6,8,0.9)', '#8b949d', 1)
    names.forEach((n, k) => write(c, n, x + 38, y - h + (names.length > 1 ? 10 : 15) + k * 15, 14, INK.white, 'center'))
    write(c, 'FT', x + 38, y - h + 37, 11, INK.white, 'center')
    const top = y - h + 42
    rows.forEach((o, k) => box(c, x + 8, top + k * each, 60, each, 0, o.colour))
    rows.forEach((o, k) => { const t = String(Math.round(o.above / FOOT)); box(c, x + 16, top + (k + 1) * each - 9, 44, 17, 2, INK.black); write(c, t, x + 38, top + (k + 1) * each, 14, INK.white, 'center') })
  })
}
const plate = (c: Context, text: string, x: number, y: number, ink: string, ground: string): void => { const w = width(c, text, 16, 600) + 14; box(c, x - w, y - 12, w, 24, 2, ground); write(c, text, x - w / 2, y + 1, 16, ink, 'center', 600) }
export function terrain(r: Room): Layout {
  const { u, s, w } = r, o = u.setup.terrain, range = closest(s, o.range), arc = o.arc, x = r.wide / 2, y = arc ? 470 : 375, ring = arc ? Math.min(330, r.wide * 0.56) : r.wide > 600 ? 230 : 188, state = awareness(s, w), room = u.setup.units
  return { widgets: [zone(0, 0, r.wide, STRIP, { name: 'terrain', paint: (c) => {
    over(c, r, `terrain ${r.wide}`, r.wide, STRIP, x, y, ring, range, arc, o.plan)
    write(c, 'GSL', r.wide - 60, 16, 16, INK.white, 'center', 600)
    const high = altitude(s.flight.place.altitude, room)
    c.shadowColor = '#000'; c.shadowBlur = 4 * c.getTransform().a; put(c, high, r.wide - 14, 42, 26, INK.white, 'right', 600); c.shadowBlur = 0
    if (!w.relief) { box(c, x - 130, y - 74, 260, 36, 4, 'rgba(0,0,0,0.85)', INK.yellow, 1.4); write(c, 'No Terrain Data', x, y - 55, 20, INK.yellow, 'center') }
    if (o.legend) scales(c, s.profile.rotor, FOOTER - 6)
    const near_ = range <= 10 * MILE
    badges(c, overlays(r, { obstacles: near_, lines: near_, terrain: false, traffic: false, rain: false, lightning: false }), x + 44, FOOTER - 6)
    const name = `${s.profile.rotor ? 'H' : ''}Terrain-FLTA`, wide = width(c, name, 15) + 14, right = r.wide - 5
    box(c, right - wide, FOOTER - 34, wide, 26, 5, '#07090b', '#c6ccd2', 1.2); write(c, name, right - wide / 2, FOOTER - 20, 15, INK.white, 'center')
    const worst = s.alerts[0]
    let at = FOOTER - 50
    if (state) { plate(c, state, right, at, INK.black, state === 'TER N/A' ? INK.yellow : INK.white); at -= 28 }
    if (worst && (u.clock - u.warned.terrain > 5 || blinks(u.clock))) plate(c, worst.threat.toUpperCase(), right, at, worst.level === 'warning' ? INK.white : INK.black, worst.level === 'warning' ? '#e00000' : INK.yellow)
  } }), ...foot(r, 'menu:terrain')] }
}

// ---- menus ----

const FILTER = { normal: 'Normal', above: 'Above', below: 'Below', unrestricted: 'Unrestricted' }, MOTION = { absolute: 'Absolute', relative: 'Relative', off: 'Off' }
const prefix = (s: Suite): string => (s.profile.rotor ? 'HTerrain' : 'Terrain')
export const MENUS: Menus = {
  traffic: (r) => {
    const { u, s } = r, o = u.setup.traffic, w = (Math.min(r.wide, 512) - 22) / 3
    return menu(r, 'Traffic Menu', 296, [
      toggle(5, 42, w, 74, 'ADS-B', s.receiving, () => { s.receiving = !s.receiving }), key(11 + w, 42, w, 74, 'Test', s.flight.grounded && s.receiving ? () => { u.pattern = u.clock; u.map.windows = [] } : null, { size: 19 }), key(17 + 2 * w, 42, w, 74, 'ADS-B Status', () => visit(u, 'system/broadcast'), { size: 18 }),
      setting(5, 122, w, 80, 'Motion Vector', MOTION[o.motion], opens(r, 'choice:motion'), { size: 17 }), setting(11 + w, 122, w, 80, 'Vector Duration', o.duration < 60 ? { text: String(o.duration), unit: 'SEC' } : { text: String(o.duration / 60), unit: 'MIN' }, o.motion === 'off' ? null : opens(r, 'choice:duration'), { size: 17 }), setting(17 + 2 * w, 122, w, 80, 'Altitude Filter', FILTER[o.filter], opens(r, 'choice:filter'), { size: 17 }),
    ])
  },
  terrain: (r) => {
    const { u, s, w } = r, o = u.setup.terrain, wide = Math.min(r.wide, 512), each = (wide - 28) / 4, name = prefix(s), third = (wide - 22) / 3
    const title = (words: string, x: number, span: number, y: number): Widget => zone(x, y, span, 20, { paint: (c) => { write(c, words, span / 2, 11, 16, INK.label, 'center'); const h = width(c, words, 16) / 2 + 6; line(c, [[2, 16], [2, 11], [span / 2 - h, 11]], '#6f7a85', 1); line(c, [[span / 2 + h, 11], [span - 2, 11], [span - 2, 16]], '#6f7a85', 1) } })
    return menu(r, 'Terrain Menu', 330, [
      title('View', 5, 2 * each + 6, 38), key(5, 60, each, 72, '360', () => { o.arc = false }, { size: 20, chosen: !o.arc }), key(11 + each, 60, each, 72, 'Arc', () => { o.arc = true }, { size: 20, chosen: o.arc }),
      title('Layers', 17 + 2 * each, 2 * each + 6, 38), toggle(17 + 2 * each, 60, each, 72, 'Flight Plan', o.plan, () => { o.plan = !o.plan }, { size: 18 }), toggle(23 + 3 * each, 60, each, 72, 'Legend', o.legend, () => { o.legend = !o.legend }, { size: 18 }),
      title(`${name}-FLTA`, 5, wide - 10, 142), key(5, 164, third, 74, `${name} Test`, w.relief ? () => { s.terrain.tested = s.time; u.map.windows = [] } : null, { size: 18 }), toggle(11 + third, 164, third, 74, `${name} Inhibit`, s.terrain.inhibited, () => { s.terrain.inhibited = !s.terrain.inhibited }, { size: 18 }), toggle(17 + 2 * third, 164, third, 74, 'RP Mode', s.terrain.reduced, s.profile.rotor ? () => { s.terrain.reduced = !s.terrain.reduced } : null, { size: 18 }),
    ])
  },
}
const from = <K extends string>(title: string, names: Record<K, string>, now: K, pick_: (k: K) => void) => ({ title, items: (Object.keys(names) as K[]).map((k) => ({ words: names[k], chosen: k === now, pick: () => pick_(k) })) })
export const CHOICES: Choices = {
  motion: ({ u }) => from('Motion Vector', MOTION, u.setup.traffic.motion, (k) => { u.setup.traffic.motion = k }),
  filter: ({ u }) => from('Altitude Filter', FILTER, u.setup.traffic.filter, (k) => { u.setup.traffic.filter = k }),
  duration: ({ u }) => ({ title: 'Vector Duration', items: [30, 60, 120, 300].map((n) => ({ words: '', value: n < 60 ? { text: String(n), unit: 'SEC' } : { text: String(n / 60), unit: 'MIN' }, chosen: u.setup.traffic.duration === n, pick: () => { u.setup.traffic.duration = n } })) }),
}

// ---- the windows that come up by themselves ----

// raised is every alert now standing, by a name that lasts as long as it does.
export const raised = (s: Suite): string[] => [...(s.alerts[0] ? [`terrain ${s.alerts[0].level}`] : []), ...s.contacts.filter((t) => t.level === 'advisory').map((t) => `traffic ${t.identifier}`)]
export function forget(u: Unit, s: Suite): void { // one that is over may come up again
  const all = raised(s)
  if (u.closed.length) u.closed = u.closed.filter((n) => all.includes(n))
}
export function alerted(r: Room): Layout | null {
  const { u, s } = r, all = raised(s).filter((n) => !u.closed.includes(n)), kind = all.some((n) => n.startsWith('terrain')) && page(u) !== 'terrain' ? 'terrain' : all.some((n) => n.startsWith('traffic')) && page(u) !== 'traffic' ? 'traffic' : null
  if (!kind) return null
  const w = r.wide - 10, h = 560, x = 5, y = 60, inner = w - 12, tall = h - 130, shut = () => { u.closed = [...new Set([...u.closed, ...raised(s).filter((n) => n.startsWith(kind))])] }, worst = s.alerts[0]
  const ground = zone(x, y, w, h, { name: `alert ${kind}`, press: () => undefined, paint: (c) => {
    box(c, 0, 0, w, h, 8, '#04060a', INK.edge, 2)
    c.save(); c.beginPath(); c.rect(6, 6, inner, tall); c.clip(); c.translate(6, 6)
    const ring = Math.min(inner, tall) * 0.44
    if (kind === 'terrain') over(c, r, `alert ${r.wide}`, inner, tall, inner / 2, tall / 2, ring, closest(s, u.setup.terrain.range), false, false)
    else { box(c, 0, 0, inner, tall, 0, '#3d3e40'); const far = Math.max(...s.contacts.filter((t) => t.level === 'advisory').map((t) => t.distance)); around(c, r, `alert ${r.wide}`, inner, tall, inner / 2, tall / 2, ring, AROUND.find((n) => n >= far) ?? AROUND[AROUND.length - 1]); box(c, 4, 4, 68, 22, 3, 'rgba(0,0,0,0.85)', '#59616a', 1); write(c, 'HDG UP', 38, 16, 14, INK.white, 'center'); write(c, moved(u, s), inner / 2, tall - 12, 13, INK.white, 'center') }
    c.restore()
    box(c, 6, 6, inner, tall, 6, null, '#9fb6c8', 3)
    const text = kind === 'traffic' ? 'TRAFFIC ALERT' : worst!.threat.toUpperCase(), warning = kind === 'terrain' && worst!.level === 'warning', wide = width(c, text, 22, 600) + 26, lit = blinks(u.clock) // white and red change places as it flashes
    box(c, (w - wide) / 2, tall + 12, wide, 32, 4, warning ? (lit ? '#e00000' : INK.white) : INK.yellow)
    write(c, text, w / 2, tall + 29, 22, warning ? (lit ? INK.white : '#e00000') : INK.black, 'center', 600)
  } })
  const each = 92, foot_ = y + h - 74
  return { clear: true, widgets: [ground, key(x + 6, foot_, each, 68, 'Close', shut, { size: 18 }),
    kind === 'terrain' ? key(x + (w - each) / 2, foot_, each, 68, 'Inhibit Terrain', () => { s.terrain.inhibited = true; shut() }, { size: 17 }) : key(x + (w - each) / 2, foot_, each, 68, 'Mute Alert', () => { hush(s, 'Traffic') }, { size: 17 }),
    key(x + w - each - 6, foot_, each, 68, kind === 'terrain' ? 'Go to Terrain' : 'Go to Traffic', () => { shut(); visit(u, kind) }, { size: 17 })] }
}
export function stepped(ranges: readonly number[], now: number, clicks: number): number { // a range so many steps on
  const at = ranges.findIndex((n) => n >= now * 0.999)
  return ranges[Math.min(ranges.length - 1, Math.max(0, (at < 0 ? ranges.length - 1 : at) + clicks))]
}
