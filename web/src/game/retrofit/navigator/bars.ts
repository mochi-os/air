// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What stands round every page: the strip on the left with the volume knob's label and
// the Menu, MSG and Back keys, the one on the right with the radio's windows, the
// transponder's and the keys that go up and down or in and out, and the annunciator bar
// along the foot with the locater bar in it (1-8 to 1-18, 2-49, 2-62, 2-107).

import { read } from '../../garmin/guidance'
import { signed } from '../../garmin/path'
import { shown } from '../channel'
import { box, type Context, D, decimals, fall, INK, line, MILE, plate, shape, write } from '../paint'
import { awareness, here, identify, identifying, lookup, messages, needle, replying, type Set, squawk, swap, tells, unread } from '../suite'
import { key, type Layout, top as front, type Widget, zone } from '../touch'
import { angle } from '../units'
import { type Datum, field } from './fields'
import { HIGH, type Sheet, WIDE } from './frame'
import { icon, picture } from './icons'
import { slot, slots } from './places'
import { signal } from './signal'
import { type Desk, leave, open, top } from './state'

const LEFT = 132, RIGHT = 950, FOOT = 486
const ground = (w: number, h: number) => (c: Context): void => { c.fillStyle = fall(c, 0, h, '#2f3541', INK.bar); c.fillRect(0, 0, w, h) }

// ---- the left strip ----

function left(d: Desk, sheet: Sheet): Widget[] {
  const { u, s } = d, nav = u.knob.mode === 'nav', out: Widget[] = [
    zone(0, 0, LEFT, FOOT, { name: 'strip', paint: ground(LEFT, FOOT) }),
    zone(0, 0, LEFT, 70, { name: 'volume', paint: (c) => {
      const loud = s.time - u.loud < 3
      write(c, nav ? 'Nav Vol' : 'Com Vol', LEFT / 2, 21, 23, INK.label, 'center')
      write(c, loud ? `${Math.round(s.radio.volume[nav ? 'nav1' : 'com1'] * 100)}%` : nav ? 'Psh ID' : 'Psh Sq', LEFT / 2, 50, 23, loud ? INK.cyan : INK.label, 'center')
    } }),
  ]
  const slotted = (n: number) => ({ x: 4, y: 72 + n * 142, w: LEFT - 10, h: n === 2 ? 128 : 128 })
  if (sheet.first) { const a = slotted(0), f = sheet.first; out.push(icon(a.x, a.y, a.w, a.h, f.words, f.sign, f.press, { size: 26, lamp: f.lamp })) }
  else if (sheet.menu) { const a = slotted(0); out.push(key(a.x, a.y, a.w, a.h, 'Menu', sheet.over?.shut ?? sheet.menu, { sign: 'menu', size: 26 })) }
  if (messages(s, 'navigator').length) {
    const a = slotted(1), fresh = unread(s, 'navigator'), on = top(u).name === 'messages'
    out.push(key(a.x, a.y, a.w, a.h, 'MSG', () => (on ? leave(d) : open(d, 'messages')), { sign: 'message', size: 26, chosen: on || (fresh && Math.floor(s.time * 2) % 2 === 0) }))
  }
  if (u.stack.length > 1 || sheet.back || sheet.over) { const a = slotted(2); out.push(key(a.x, a.y, a.w, a.h, 'Back', () => retreat(d, sheet), { sign: 'back', size: 26 })) }
  return out
}
// retreat is the Back key: it shuts the window that is up, then leaves the page.
export function retreat(d: Desk, sheet: Sheet): void {
  if (sheet.over?.shut) sheet.over.shut()
  else if (sheet.back) sheet.back()
  else leave(d)
}

// ---- the right strip ----

export const cross = (c: Context, w: number, h: number): void => { for (const k of [1, -1]) line(c, [[4, k > 0 ? 4 : h - 4], [w - 4, k > 0 ? h - 4 : 4]], INK.red, 3) }
function radio(d: Desk): Widget[] {
  const { u, s } = d, nav = u.knob.mode === 'nav' || top(u).name === 'nav', which: Set = nav ? 'nav1' : 'com1', t = s.radio.tuned[which], w = WIDE - RIGHT - 4, x = RIGHT + 2, band = nav ? 'nav' : 'com'
  const on = top(u).name === (nav ? 'nav' : 'com'), focus = u.knob.mode === band, heard = nav ? s.heard.nav1 : null
  const name = (frequency: number) => { const found = u.settings.lookup ? lookup(s, d.w, band, frequency) : null; return found ? `${found.name} ${found.use}` : '' }
  const window = (y: number, h: number, active: boolean): Widget => zone(x, y, w, h, {
    name: active ? 'active' : 'standby', press: active ? () => swap(s, which) : () => (on ? leave(d) : open(d, nav ? 'nav' : 'com')),
    paint: (c) => {
      const lit = !active && on, turning = !active && focus && s.time - u.knob.turned < 3, dip = 26, half = 40, middle = w / 2
      // the two windows meet in a dip that holds the arrow between them
      const edge: [number, number][] = active ? [[2, 2], [w - 2, 2], [w - 2, h], [middle + half, h], [middle + half - 16, h + dip - 6], [middle - half + 16, h + dip - 6], [middle - half, h], [2, h]] : [[2, 2], [middle - half, 2], [middle - half + 16, dip], [middle + half - 16, dip], [middle + half, 2], [w - 2, 2], [w - 2, h - 2], [2, h - 2]]
      shape(c, edge, lit ? fall(c, 0, h, '#2b9be0', '#0b3a5c') : turning ? '#1fa3ad' : INK.black, lit || (focus && !active) ? INK.cyan : INK.edge, 2) // the knob's own window: filled as it turns, then edged (2-52)
      write(c, active ? (nav ? 'NAV' : 'COM') : 'STBY', 10, 17, 20, INK.label)
      const under = name(active ? t.active : t.standby), above = active && nav && heard && s.time - s.heard.time < 5 ? heard.identifier : ''
      write(c, shown(band, active ? t.active : t.standby, s.radio.spacing), middle, h * (active ? 0.48 : 0.52) + (under ? 0 : 6), 42, active ? INK.green : turning && !lit ? INK.black : focus && !lit ? INK.cyan : INK.white, 'center')
      if (under) write(c, under, 10, h - (active ? 20 : 14), 18, INK.white)
      if (above) write(c, above, 70, 17, 20, INK.white)
      if (active) {
        if (!nav && !s.radio.squelch.com1) write(c, 'SQ', w - 12, 17, 20, INK.green, 'right')
        if (nav && s.radio.morse.nav1) write(c, 'ID', w - 12, 17, 20, INK.green, 'right')
      } else if (!nav && u.monitor) write(c, 'MON', w - 12, 17, 20, INK.green, 'right')
    },
  })
  return [window(122, 108, false), window(0, 116, true), zone(x + w / 2 - 12, 110, 24, 30, { paint: (c) => picture(c, 'swap', 12, 14, 24, INK.white) })]
}
function transponder(d: Desk): Widget {
  const { s, u } = d, t = s.transponder, on = top(u).name === 'squawk', w = WIDE - RIGHT - 4
  return zone(RIGHT + 2, 236, w, 112, {
    name: 'transponder', press: () => { if (on) squawked(d); else open(d, 'squawk') }, // on its own page a tap identifies (2-78)
    paint: (c) => {
      box(c, 1, 1, w - 2, 110, 6, on ? fall(c, 0, 110, '#2b9be0', '#0b3a5c') : INK.black, on ? INK.cyan : INK.edge, 2)
      write(c, 'XPDR', 10, 18, 20, INK.label)
      write(c, t.mode === 'standby' ? 'STBY' : t.mode === 'on' ? 'ON' : 'ALT', w - 12, 18, 20, t.mode === 'standby' ? INK.white : INK.green, 'right')
      if (identifying(s) || (on && t.mode !== 'standby')) write(c, 'IDENT', w / 2, 82, 38, identifying(s) ? INK.green : INK.white, 'center')
      write(c, t.code, w / 2 - (replying(s) ? 6 : 0), identifying(s) || (on && t.mode !== 'standby') ? 46 : 64, identifying(s) || (on && t.mode !== 'standby') ? 28 : 46, t.mode === 'standby' ? INK.white : INK.green, 'center')
      if (replying(s)) write(c, 'R', w - 20, 62, 22, INK.green, 'center')
    },
  })
}
function squawked(d: Desk): void {
  squawk(d.s, d.u.typed.text)
  identify(d.s)
}
// up and down go by most of the pane at a time; a flick or a drag does the rest.
export function scroll(d: Desk, layout: Layout, by: number): void {
  const l = front(layout).lists?.[0]
  if (l) d.u.touching.scroll[l.name] = Math.max(0, Math.min(Math.max(0, l.high - l.h), (d.u.touching.scroll[l.name] ?? 0) + by * l.h * 0.7))
}
function right(d: Desk, sheet: Sheet): Widget[] {
  const w = WIDE - RIGHT, x = RIGHT + 3, out: Widget[] = [zone(RIGHT, 0, w, FOOT, { name: 'side', paint: ground(w, FOOT) }), ...radio(d), transponder(d)]
  const body: Layout = sheet.over ?? { widgets: sheet.widgets, lists: sheet.lists }, l = front(body).lists?.[0], more = l ? Math.max(0, l.high - l.h) : 0, at = l ? Math.max(0, Math.min(more, d.u.touching.scroll[l.name] ?? 0)) : 0, half = (w - 8) / 2, y = 354, h = 128
  if (sheet.zoom && !sheet.over) out.push(key(x, y, half, h, 'In', () => sheet.zoom!(-1), { sign: 'in', size: 26 }), key(x + half + 2, y, half, h, 'Out', () => sheet.zoom!(1), { sign: 'out', size: 26 }))
  else if (l) out.push(key(x, y, half, h, 'Up', at > 0 ? () => scroll(d, body, -1) : null, { sign: 'up', size: 26 }), key(x + half + 2, y, half, h, 'Down', at < more - 1 ? () => scroll(d, body, 1) : null, { sign: 'down', size: 26 }))
  else if (!d.u.settings.side.includes(' ')) out.push(zone(RIGHT, y, w, h, { paint: (c) => field(c, d, d.u.settings.side as Datum, w / 2, 36, w - 20, 40, 0, INK.label) }))
  return out
}

// ---- the annunciator bar ----

// phase is the flight's, or the scale the pilot has set in its place (2-87, 3-150).
export function phase(d: Desk): { text: string; ink: string } {
  const n = d.s.navigator, a = n.plan.approach, held = n.unit.width, got = signal(d)
  if (!got.position || got.doubtful) return { text: !got.position && ['enroute', 'oceanic'].includes(n.phase) ? 'DR' : 'LOI', ink: INK.yellow }
  if (n.active === null && n.unit.width === null) return { text: n.phase === 'oceanic' ? 'OCN' : 'ENR', ink: INK.green }
  if (n.phase === 'approach' && a) return { text: a.guidance === 'visual' ? 'VISUAL' : a.guidance === 'gps' && a.vertical && got.vertical ? 'LPV' : a.slope !== null && a.guidance === 'gps' ? 'LNAV+V' : 'LNAV', ink: INK.green }
  if (held !== null && n.scale >= held - 1) return { text: `${decimals(held / MILE, 2)} NM`, ink: INK.green }
  return { text: { departure: 'DPRT', terminal: 'TERM', enroute: 'ENR', oceanic: 'OCN', approach: 'LNAV', missed: 'MAPR' }[n.phase], ink: INK.green }
}
export interface Alarm { tag: string; level: 'warning' | 'caution' | 'advisory' }
// alarm is what the alert field shows, the worst of what there is (2-107).
export function alarm(d: Desk): Alarm | null {
  const worst = d.s.alerts[0], state = awareness(d.s, d.w)
  if (worst && worst.level === 'warning') return { tag: tells(worst).tag, level: 'warning' }
  if (worst) return { tag: tells(worst).tag, level: 'caution' }
  if (d.s.contacts.some((c) => c.level === 'advisory')) return { tag: 'TRAFFIC', level: 'caution' }
  return state ? { tag: state, level: 'advisory' } : null
}
const COLOURS = { warning: [INK.white, INK.red], caution: [INK.black, INK.yellow], advisory: [INK.black, INK.white] } as const
export function stamp(c: Context, a: Alarm, x: number, y: number, size: number, bright = true): void {
  const [ink, under] = COLOURS[a.level]
  if (bright) plate(c, a.tag, x, y, size, ink, under)
  else plate(c, a.tag, x, y, size, under, INK.black)
}
function bar(d: Desk, sheet: Sheet): Widget {
  const { s, u } = d
  return zone(0, FOOT, WIDE, HIGH - FOOT, {
    name: 'bar', paint: (c) => {
      const h = HIGH - FOOT, y = h / 2 + 1, n = s.navigator, state = needle(s), a = alarm(d), p = phase(d)
      ground(WIDE, h)(c)
      line(c, [[0, 0], [WIDE, 0]], '#727c88', 2)
      for (const x of [190, 369, 464, 620, 764]) line(c, [[x, 2], [x, h]], '#727c88', 2)
      if (a) stamp(c, a, 95, y, 25, s.time - u.alarm.since > 5 || Math.floor(s.time * 2) % 2 === 0)
      write(c, p.text, 280, y, 28, p.ink, 'center')
      if (u.demo) write(c, 'DEMO', 416, y, 25, INK.yellow, 'center') // 10-3
      write(c, s.source === 'gps' ? 'GPS' : 'VLOC', 542, y, 28, s.source === 'gps' ? INK.magenta : INK.green, 'center')
      if (n.observed !== null) write(c, 'OBS', 692, y, 28, INK.magenta, 'center')
      else if (n.suspended && n.active !== null) write(c, 'SUSP', 692, y, 28, INK.magenta, 'center')
      else if (state.source === 'gps') { const r = ahead(d); if (r) write(c, r, 692, y, 17, INK.magenta, 'center') }
      knob(c, d, sheet, h)
    },
  })
}
// ahead is the turn about to begin, as the bar counts it down.
function ahead(d: Desk): string | null {
  const r = read(d.s.navigator, here(d.s)), t = r?.turn
  if (!r || !t || d.s.flight.speed < 10) return null
  const time = t.distance / d.s.flight.speed
  if (time > 10 || Math.abs(signed(t.course - r.course)) < 5 * D) return null
  const words = `${signed(t.course - r.course) < 0 ? 'Left' : 'Right'} to ${angle(t.course, d.s.variation, d.u.settings.units).text}°`
  return time < 1 ? words : `${words} ${Math.ceil(time)}s`
}
const PUSH = { page: '', com: 'Com Freq / Psh Nav', nav: 'Nav Freq / Psh Pages' }
function knob(c: Context, d: Desk, sheet: Sheet, h: number): void {
  const { u, s } = d, y = h / 2 + 1, end = WIDE - 10
  const text = s.time - u.camera < 2 ? 'Screenshot Failed' : u.held.knob && !u.held.knob.done && s.time - u.held.knob.since > 0.15 && u.knob.mode !== 'page' ? 'Hold for Flip-Flop' : (sheet.hint && u.knob.mode === 'page' ? sheet.hint : PUSH[u.knob.mode])
  if (text) {
    write(c, text, end - 26, y, 24, INK.label, 'right')
    return shape(c, [[end, y], [end - 20, y - 10], [end - 20, y + 10]], '#cfd6dd')
  }
  // the locater bar: three of the shortcuts, the page that is open among them lit (1-15)
  const all = slots(d), on = slot(d), at = Math.max(0, Math.min(Math.max(0, all.length - 3), (on < 0 ? u.knob.slot : on) - 1)), x = 782, wide = 82, high = h - 10
  const count = Math.min(3, all.length)
  shape(c, [[x - (at > 0 ? 14 : 0), h / 2], [x, 5], [x + count * wide, 5], [x + count * wide + (at + 3 < all.length ? 14 : 0), h / 2], [x + count * wide, h - 5], [x, h - 5]], INK.cyan)
  for (let k = 0; k < count; k++) {
    const i = at + k
    if (i !== on) { c.fillStyle = '#20262f'; c.fillRect(x + k * wide + 1.5, 7.5, wide - 3, high - 5) }
    write(c, all[i], x + (k + 0.5) * wide, y, 22, i === on ? INK.black : INK.white, 'center', 600)
  }
  const middle = 1066
  c.beginPath(); c.arc(middle, h / 2, 11, 0, 7); c.fillStyle = '#5b6670'; c.fill(); c.strokeStyle = '#cfd6dd'; c.lineWidth = 1.6; c.stroke()
  c.beginPath(); c.arc(middle, h / 2, 5, 0, 7); c.fillStyle = '#dfe5ea'; c.fill()
  write(c, 'PshCom', end, y, 22, INK.label, 'right')
}

// around puts the strips and the bar over a page. They answer over a window too, as the unit's do.
export function around(d: Desk, sheet: Sheet): Layout {
  const strips = [...left(d, sheet), ...(sheet.wide ? [] : right(d, sheet)), bar(d, sheet)]
  const over = (l: Layout): Layout => (l.over ? { ...l, over: over(l.over) } : { ...l, widgets: [...l.widgets, ...strips] })
  return { widgets: [...sheet.widgets, ...strips], lists: sheet.lists, over: sheet.over ? over(sheet.over) : null }
}
