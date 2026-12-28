// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The second radio's screen, 480 dots by 124 as its captures are. The soft keys' names
// stand at its left, the COM beside them, and the NAV or a page at the right; what the
// knobs do is told along the foot (190-02766-02 Rev C, 1-6 to 1-18).

import { bearing, box, type Context, D, fall, line, put, shape, width, within, write } from '../paint'
import type { Suite, World } from '../suite'
import { distance, north } from '../units'
import { brief } from './find'
import { around, flashing, type Page, page, type Row, soft } from './pages'
import { count, decoded, external, idle, off, sending, type Unit, written } from './state'

export const WIDE = 480, HIGH = 124
const INK = { white: '#ffffff', label: '#c3cfe2', green: '#1ee81e', cyan: '#19e0ea', bright: '#2ae6cf', magenta: '#ff46ff', grey: '#8b9096', dim: '#5a5f64', edge: '#a4a9ae', side: '#232323', bar: '#333333', red: '#ff1010', teal: '#1f8480' }
const FOOT = 104 // where the bar of legends begins
const wedge = (c: Context, x: number, y: number, w: number, h: number, share: number, mark?: number): void => { // a level, filled as far as it is up
  shape(c, [[x, y + h], [x + w, y], [x + w, y + h]], '#3a3d40')
  within(c, x, y, w * share, h, () => { const g = c.createLinearGradient(x, 0, x + w * share, 0); g.addColorStop(0, '#0d4fc0'); g.addColorStop(1, '#34d6ff'); shape(c, [[x, y + h], [x + w, y], [x + w, y + h]], g) })
  if (mark !== undefined) line(c, [[x + w * mark, y - 1], [x + w * mark, y + h]], INK.green, 1.5)
}
const rule = (c: Context, x: number, y: number): void => { const g = c.createLinearGradient(x, 0, x + 60, 0); g.addColorStop(0, INK.edge); g.addColorStop(1, '#000000'); c.fillStyle = g; c.fillRect(x, y - 0.75, 60, 1.5) }
const lines = (c: Context, words: string, x: number, y: number, size: number, colour: string, align: 'left' | 'center' | 'right' = 'left', gap = size * 1.1): void => { const all = words.split('\n'); all.forEach((t, i) => write(c, t, x, y + (i - (all.length - 1) / 2) * gap, size, colour, align)) }
// fit is a line made small enough for its room.
const fit = (c: Context, words: string, x: number, y: number, size: number, most: number, colour: string, align: 'left' | 'center' | 'right' = 'left'): void => { const wide = width(c, words, size); write(c, words, x, y, wide > most ? (size * most) / wide : size, colour, align) }

export function paint(c: Context, u: Unit, s: Suite, w: World, starting: boolean, leave: number): void {
  c.save()
  c.fillStyle = '#000000'
  c.fillRect(0, 0, WIDE, HIGH)
  if (!u.powered) { c.restore(); return }
  if (starting) splash(c)
  else {
    const p = page(u, s, w), narrow = p !== null
    // the bar shows for a while after a knob is worked, and always beside a page; without it there is room for whose each frequency is
    const bar = narrow || s.time - u.used < 5
    com(c, u, s, bar, narrow ? 162 : 208)
    if (p) right(c, p, u, s)
    else nav(c, u, s, bar)
    side(c, u, s, w)
    if (bar) legend(c, u, s, p)
    pressed(c, u, s)
    if (p?.kind === 'window') popup(c, p, u.sheets[u.sheets.length - 1].at)
  }
  if (u.leaving !== null) { veil(c); frame(c, 115, 14, 250, 96); write(c, 'Unit powering off in:', 240, 42, 20, INK.white, 'center'); write(c, String(Math.max(1, Math.ceil(leave - (s.time - u.leaving)))), 240, 82, 20, INK.white, 'center') }
  c.restore()
}
function splash(c: Context): void {
  write(c, 'GARMIN', 240, 56, 48, INK.white, 'center', 700)
  shape(c, [[335, 12], [348, 34], [322, 34]], INK.white)
  write(c, 'GNC 215', 240, 91, 15, INK.white, 'center')
  write(c, '© Garmin Ltd or subs', 240, 109, 15, INK.white, 'center')
}
const veil = (c: Context): void => { c.fillStyle = 'rgba(0,0,0,0.65)'; c.fillRect(0, 0, WIDE, HIGH) }
const frame = (c: Context, x: number, y: number, w: number, h: number, edge: string = INK.edge, thick = 1.2, fill: string | CanvasGradient = '#000000'): void => box(c, x + 0.5, y + 0.5, w - 1, h - 1, 4, fill, edge, thick)
// failed is a radio that has gone: darkened red with a cross over each of its windows (3-27).
function failed(c: Context, x: number, w: number, h: number): void {
  c.fillStyle = 'rgba(70,0,0,0.72)'
  c.fillRect(x, 0, w, h)
  for (const [y, high] of [[1, 61], [63, h - 64]] as const) { c.strokeStyle = INK.red; c.lineWidth = 2.4; c.strokeRect(x + 1, y, w - 2, high); line(c, [[x + 1, y], [x + w - 1, y + high]], INK.red, 2.4); line(c, [[x + w - 1, y], [x + 1, y + high]], INK.red, 2.4) }
}

// ---- the two radios ----

const called = (x: { name: string; use: string }): string => (x.use === 'USER' ? x.name : `${x.name} ${brief(x.use)}`)
function com(c: Context, u: Unit, s: Suite, bar: boolean, w: number): void {
  const x = 61, h = bar ? FOOT - 1 : HIGH, narrow = w < 200, large = narrow ? 29 : 37, small = narrow ? 29 : 33, edge = x + w - 6, t = s.radio.tuned.com2, home = !u.sheets.length
  frame(c, x, 0, w, h)
  write(c, 'COM', x + 4, 12, 17, INK.label)
  write(c, written('com', t.active), edge, narrow ? 17 : 20, large, INK.green, 'right')
  const state = sending(u, s) ? 'TX' : u.incoming.active ? 'RX' : ''
  if (state) write(c, state, x + 12, 29, 15, INK.green)
  if (!s.radio.squelch.com2) write(c, 'SQ', x + 12, 45, 15, INK.green)
  const name = u.names[`com ${t.active}`]
  if (name) fit(c, called(name), edge, 48, 18, w - 50, INK.white, 'right')
  rule(c, x, 62)
  if (s.time - u.louder < 3) { // its volume in place of the standby (3-6)
    lines(c, 'COM\nVOL', x + 4, 79, 15, INK.label, 'left', 15)
    write(c, `${Math.round(s.radio.volume.com2 * 100)}%`, x + 48, 72, 17, INK.white)
    wedge(c, x + 52, 68, w - 60, h - 72, s.radio.volume.com2)
  } else {
    const ink = standby(c, x, w, h, home && u.focus === 'com', s.time - u.turned < 3)
    write(c, 'STBY', x + 4, 75, 17, ink === '#000000' ? '#15403b' : INK.label)
    if (u.monitor.com) write(c, 'MON', x + 9, 92, 15, ink === '#000000' ? '#000000' : u.incoming.standby && !u.incoming.active ? INK.green : INK.white)
    write(c, written('com', t.standby), edge, bar ? 83 : 81, small, ink, 'right')
    const other = u.names[`com ${t.standby}`]
    if (other && !bar) fit(c, called(other), edge, 110, 18, w - 14, INK.white, 'right')
  }
  if (u.failed.com) failed(c, x, w, h)
}
// standby is the ground of a standby window, and what colour is written on it: filled while it is being tuned, edged while the knob is on it (3-9).
function standby(c: Context, x: number, w: number, h: number, chosen: boolean, tuning: boolean): string {
  if (chosen && tuning) { box(c, x + 1, 64, w - 2, h - 65, 3, INK.bright); return '#000000' }
  if (chosen) { box(c, x + 1, 63, w - 2, h - 64, 4, '#000000', INK.cyan, 2.4); return INK.cyan }
  return INK.white
}
function nav(c: Context, u: Unit, s: Suite, bar: boolean): void {
  const x = 276, w = 203, h = bar ? FOOT - 1 : HIGH, edge = x + w - 6, t = s.radio.tuned.nav2, heard = s.heard.nav2, name = u.names[`nav ${t.active}`]
  frame(c, x, 0, w, h)
  write(c, 'NAV', x + 4, 12, 17, INK.label)
  if (s.radio.morse.nav2) { write(c, 'ID', x + 42, 12, 16, u.monitor.nav ? INK.grey : INK.green); if (u.monitor.nav) line(c, [[x + 40, 13], [x + 60, 11]], INK.white, 1.4) }
  write(c, written('nav', t.active), edge, 20, 37, INK.green, 'right')
  if (heard && decoded(u, s)) fit(c, heard.identifier, edge, 48, 18, 86, INK.green, 'right')
  else if (name) fit(c, `${name.name} ${brief(name.use)}`, edge, 48, 18, 92, INK.white, 'right')
  if (u.info !== 'off') radial(c, u, s, x)
  rule(c, x, 62)
  const focus = u.focus
  if (focus === 'volume') { // (4-2)
    lines(c, 'NAV\nVOL', x + 4, 83, 16, INK.label, 'left', 16)
    frame(c, x + 48, 70, 62, 24, INK.cyan, 2)
    write(c, `${Math.round(s.radio.volume.nav2 * 100)}%`, x + 79, 82, 17, INK.cyan, 'center')
    wedge(c, x + 114, 70, 82, 24, s.radio.volume.nav2)
  } else if (u.shows === 'timer' && focus !== 'nav') timer(c, u, s, x, w)
  else if (u.shows === 'course' && focus !== 'nav') course(c, u, s, x)
  else {
    const ink = standby(c, x, w, h, focus === 'nav', s.time - u.turned < 3), other = u.names[`nav ${t.standby}`]
    write(c, 'STBY', x + 4, 75, 17, ink === '#000000' ? '#15403b' : INK.label)
    write(c, written('nav', t.standby), edge, bar ? 83 : 81, 33, ink, 'right')
    if (u.other?.kind === 'VOR') { put(c, { text: bearing(u.other.radial - north(u.other.variation, u.units)), unit: '°' }, x + 44, 93, 16, INK.green, 'right'); write(c, 'FR', x + 45, 94, 13, ink === '#000000' ? '#000000' : INK.white) }
    if (other && !bar) fit(c, `${other.name} ${brief(other.use)}`, edge, 110, 18, w - 14, INK.white, 'right')
  }
  if (u.failed.nav) failed(c, x, w, h)
}
// radial is the way to or from the station and how far it is, the first by the radio and the second by the satellites (4-9).
function radial(c: Context, u: Unit, s: Suite, x: number): void {
  const h = s.heard.nav2
  if (h?.kind === 'LOC') return
  const to = u.info === 'to', angle = h ? h.radial + (to ? Math.PI : 0) - north(h.variation, u.units) : null
  put(c, { text: angle === null ? '___' : bearing(angle), unit: '°' }, x + 44, 31, 17, INK.green, 'right')
  write(c, to ? 'TO' : 'FR', x + 46, 32, 14, INK.label)
  if (h) put(c, distance(h.distance, u.units), x + 70, 50, 17, INK.magenta, 'right')
}
function timer(c: Context, u: Unit, s: Suite, x: number, w: number): void {
  const t = u.timer, n = count(t), all = Math.abs(n < 0 ? Math.ceil(n) : t.down ? Math.ceil(n) : Math.floor(n)), chosen = u.focus === 'timer', ink = chosen ? INK.cyan : idle(t) ? INK.dim : INK.white
  if (chosen) box(c, x + 1, 63, w - 2, FOOT - 66, 4, '#000000', INK.cyan, 2.4)
  lines(c, `CNT\n${t.down ? 'DN' : 'UP'}`, x + 5, 83, 14, chosen ? INK.cyan : INK.label, 'left', 13)
  const parts = [Math.floor(all / 3600), Math.floor(all / 60) % 60, all % 60].map((v) => String(v).padStart(2, '0'))
  if (t.told && Math.abs(n) < 5 && s.time % 1 < 0.5) return // it flashes as it comes to nought (5-4)
  const words = `${n <= -1 ? '-' : ''}${parts.join(':')}`
  if (t.digits !== null) { const two = width(c, '00', 31), dots = width(c, ':', 31), left = x + w - 6 - two * 3 - dots * 2 + t.digits * (two + dots); c.fillStyle = INK.cyan; c.fillRect(left - 1, 68, two + 2, 30) }
  write(c, words, x + w - 6, 83, 31, ink, 'right')
  if (t.digits !== null) { const two = width(c, '00', 31), dots = width(c, ':', 31), left = x + w - 6 - two * 3 - dots * 2 + t.digits * (two + dots); write(c, parts[t.digits], left, 83, 31, '#000000') }
}
// course is the scale: a circle each five degrees and a full eleven, the station's side shown by a pointer that stands on the course (4-10).
function course(c: Context, u: Unit, s: Suite, x: number): void {
  const o = off(s), middle = x + 110, gap = 42, y = 70
  const beyond = o !== null && Math.abs(o.angle) > o.full, to = o ? -Math.sign(o.angle) : 0
  for (const k of [-2, -1, 1, 2]) {
    if (beyond && k === to) continue // how far stands in its place
    c.beginPath()
    c.arc(middle + k * gap, y, 5.6, 0, 7)
    c.strokeStyle = INK.white
    c.lineWidth = 1.5
    c.stroke()
  }
  line(c, [[middle, y - 9], [middle, y + 9]], INK.white, 2.4)
  if (o) {
    const share = -o.angle / o.full, at = beyond ? (to < 0 ? x + 2 : x + 201) : middle + share * 2.2 * gap, way = o.from ? 1 : -1
    within(c, x + 2, 56, 200, 30, () => shape(c, [[at, y + way * 10], [at + 8, y - way * 10], [at - 8, y - way * 10]], INK.green))
    if (beyond) { const degrees = `${Math.min(99, Math.round(Math.abs(o.angle) / D))}°`; write(c, to < 0 ? `←${degrees}` : `${degrees}→`, middle + to * gap, y, 16, INK.green, 'center') }
    write(c, o.kind, x + 8, 93, 19, INK.green)
  }
  const chosen = u.focus === 'course', words = `${bearing(s.course.nav2)}°`
  if (s.heard.nav2?.kind === 'LOC') return
  write(c, 'OBS', x + 109, 95, 13, INK.label)
  if (chosen) frame(c, x + 141, 82, 58, 21, INK.cyan, 2)
  write(c, words, x + 195, 93, 18, chosen ? INK.cyan : external(s) ? INK.white : INK.cyan, 'right')
}

// ---- the sides ----

function side(c: Context, u: Unit, s: Suite, w: World): void {
  c.fillStyle = INK.side
  c.fillRect(0, 0, 60, HIGH)
  soft(u, s, w).forEach((k, i) => {
    if (!k) return
    const y = i ? 92 : 30
    if (k.words !== 'MSG') { lines(c, k.words, 2, y, 16.5, INK.white, 'left', 17); return }
    if (flashing(s)) return
    box(c, 3, y - 12, 50, 24, 3, '#ffffff')
    write(c, 'MSG', 28, y, 17, '#000000', 'center', 600)
  })
}
const mark = (c: Context, x: number, y: number, dual: boolean): void => { // a knob from its side, with its ring where it has one
  line(c, [[x, y], [x + (dual ? 19 : 14), y]], INK.edge, 2.2)
  if (dual) { shape(c, [[x + 5, y], [x + 12, y - 5], [x + 12, y + 5]], INK.edge); box(c, x + 11, y - 5, 4, 10, 1, INK.edge) } else box(c, x, y - 3, 7, 6, 2, INK.edge)
}
function legend(c: Context, u: Unit, s: Suite, p: Page | null): void {
  const y = 114, size = 15.2
  c.fillStyle = INK.bar
  c.fillRect(61, FOOT, p ? 168 : WIDE - 61, HIGH - FOOT)
  const order = around(u, s), bars = !p && order.length > 2, right = p ? 226 : bars ? 451 : 476
  const next = { com: 'COM', nav: 'NAV', timer: 'TMR', course: 'OBS', volume: '' }[order[(order.indexOf(u.focus) + 1) % order.length]]
  const [outer, inner] = p ? p.legend : u.focus === 'volume' ? ['NAV VOL', 'Push ID'] : u.focus === 'timer' ? (u.timer.digits !== null ? ['Field', 'Adjust | Push Enter'] : ['Timer Type', `Edit | Push ${next}`]) : u.focus === 'course' ? ['OBS', `Adjust | Push ${next}`] : ['Freq', `Push ${next}`]
  if (inner || outer) {
    write(c, inner, right, y, size, INK.white, 'right')
    const x = right - width(c, inner, size) - 21
    mark(c, x, y, true)
    write(c, outer, x - 3, y, size, INK.white, 'right')
    if (!p && u.focus !== 'volume' && x - 3 - width(c, outer, size) > 252) { mark(c, 66, y, false); write(c, 'COM VOL | Push SQ', 83, y, size, INK.white) }
  }
  if (bars) order.forEach((f, i) => { const on = f === u.focus; box(c, 455 + i * 8.5, 106, 6.5, 16, 2, on ? INK.cyan : '#000000', on ? INK.cyan : INK.edge, 1) })
}
// pressed tells what a key kept down is about to do (1-14, 1-15).
function pressed(c: Context, u: Unit, s: Suite): void {
  for (const [key, p] of Object.entries(u.pressed)) {
    if (p.used || s.time - p.since < 0.3) continue
    const left = key === 'volume', words = left || key === 'transfer' ? 'Hold for 121.50' : key === 'knob' ? 'Hold for Find' : ''
    if (!words) continue
    const wide = width(c, words, 20) + 16, x = left ? -8 : WIDE - wide + 8
    box(c, x, 95, wide, 28, 13, '#000000', INK.white, 3)
    write(c, words, left ? 3 : x + 9, 109, 20, INK.white)
  }
}

// ---- the pages ----

const LEFT = 230, ROOM = WIDE - LEFT
const teal = (c: Context, y: number, h: number): CanvasGradient => fall(c, y, h, '#2f9d98', '#125d5a')
function right(c: Context, p: Page, u: Unit, s: Suite): void {
  const at = Math.min(u.sheets[u.sheets.length - 1].at, Math.max(0, p.rows.length - 1))
  c.fillStyle = p.kind === 'window' ? '#000000' : '#1e1e1e'
  c.fillRect(LEFT, 0, ROOM, HIGH)
  switch (p.kind) {
    case 'menu': case 'display': case 'record': tabbed(c, p, u.sheets[u.sheets.length - 1].tab, at); break
    case 'list': titled(c, p.title); listed(c, p.rows, at); break
    case 'find': found(c, p, u, s); break
    case 'form': form(c, p, u, at); break
    case 'ask': asked(c, p, at); break
    case 'intercom': intercom(c, p.rows, at); break
    case 'wireless': titled(c, p.title); row(c, p.rows[0], 18, 33, at === 0); lines(c, p.category ?? '', LEFT + ROOM / 2, 72, 16, INK.white, 'center', 18); if (p.rows[1]) button(c, p.rows[1], LEFT + 50, 92, 150, 26, at === 1); break
    case 'notes': {
      titled(c, p.title)
      let y = 30
      for (const one of p.rows.slice(at)) { for (const t of broken(c, one.words ?? '', 18, ROOM - 16)) { if (y < HIGH) write(c, t, LEFT + 5, y, 18, INK.white); y += 23 } line(c, [[LEFT + 5, y - 8], [WIDE - 12, y - 8]], '#4a4a4a', 1); y += 6 }
      if (!p.rows.length) write(c, 'No messages', LEFT + ROOM / 2, 66, 18, INK.white, 'center')
      slide(c, at, 1, p.rows.length, 18, HIGH - 18)
      break
    }
  }
}
// broken is words cut into lines that fit.
function broken(c: Context, words: string, size: number, wide: number): string[] {
  const out: string[] = []
  let now = ''
  for (const word of words.split(' ')) { const next = now ? `${now} ${word}` : word; if (now && width(c, next, size) > wide) { out.push(now); now = word } else now = next }
  return [...out, now]
}
const titled = (c: Context, words: string): void => { c.fillStyle = '#000000'; c.fillRect(LEFT, 0, ROOM, 18); write(c, words, LEFT + 2, 9, 15.5, INK.white) }
function button(c: Context, r: Row, x: number, y: number, w: number, h: number, on: boolean, size = 15.5): void {
  frame(c, x, y, w, h, on ? INK.cyan : INK.edge, on ? 2.4 : 1.2, r.chosen ? teal(c, y, h) : '#000000')
  fit(c, r.name, x + w / 2, y + h / 2, size, w - 8, r.off ? INK.dim : INK.white, 'center')
}
const slide = (c: Context, first: number, shown: number, all: number, y: number, h: number): void => { if (all <= shown) return; c.fillStyle = '#3c3c3c'; c.fillRect(WIDE - 4, y, 4, h); c.fillStyle = '#e0e0e0'; c.fillRect(WIDE - 4, y + (h * first) / all, 4, (h * shown) / all) }
// row is a setting: its name, and its value in a box.
function row(c: Context, r: Row, y: number, h: number, on: boolean, wide = 108): void {
  const x = WIDE - 7 - wide, middle = y + h / 2
  line(c, [[LEFT, y + h], [WIDE - 5, y + h]], '#0c0c0c', 1.5)
  fit(c, r.name, LEFT + 4, middle, 15.5, ROOM - wide - 14, INK.label)
  if (r.kind === 'text') { fit(c, r.words ?? '', WIDE - 14, middle, 15.5, 140, INK.white, 'right'); return }
  frame(c, x, y + 3, wide, h - 6, on ? INK.cyan : INK.edge, on ? 2.4 : 1.2)
  if (r.share !== undefined) { write(c, r.words ?? '', x + 8, middle - 3, 14.5, INK.cyan); wedge(c, x + 42, middle - 7, wide - 50, 15, Math.max(0, Math.min(1, r.share)), r.mark); return }
  fit(c, r.words ?? '', x + wide / 2, middle, 15, wide - 20, INK.cyan, 'center')
  if (on && r.before) shape(c, [[x + 5, middle], [x + 9, middle - 4], [x + 9, middle + 4]], INK.cyan)
  if (on && r.after) shape(c, [[x + wide - 5, middle], [x + wide - 9, middle - 4], [x + wide - 9, middle + 4]], INK.cyan)
}
function listed(c: Context, rows: readonly Row[], at: number): void {
  const few = rows.length <= 2 && rows[0]?.kind !== 'text', high = few ? 51 : 34, shown = few ? 2 : Math.min(3, rows.length), first = Math.max(0, Math.min(at - 1, rows.length - shown)), wide = few ? 146 : 108
  rows.slice(first, first + shown).forEach((r, i) => row(c, r, 19 + i * high, high, first + i === at, wide))
  slide(c, first, shown, rows.length, 18, HIGH - 18)
}
function tabbed(c: Context, p: Page, tab: number, at: number): void {
  const record = p.kind === 'record', top = record ? 18 : 0, high = (HIGH - top) / 3, x = LEFT + 62
  if (record) titled(c, p.title)
  ;(p.tabs ?? []).forEach((t, i) => { box(c, LEFT, top + i * high, 66, high - 1, [6, 0, 0, 6], i === tab ? '#e4f6ff' : fall(c, top + i * high, high, '#9fb4d2', '#7990b4'), '#2f6fb5', 1.4); write(c, t, LEFT + 32, top + (i + 0.5) * high, 15.5, '#000000', 'center') })
  box(c, x, top + 1, WIDE - x - 1, HIGH - top - 2, 4, '#000000', '#e4f6ff', 2.4)
  if (p.kind === 'display') {
    for (const [i, name] of ['VOR Info', 'Function'].entries()) {
      const y = 11 + i * 58
      box(c, x + 6, y, 172, 48, 4, '#2a2a2a', INK.edge, 1.2)
      const wide = width(c, name, 13.5)
      c.fillStyle = '#000000'
      c.fillRect(x + 92 - wide / 2 - 3, y - 7, wide + 6, 14)
      write(c, name, x + 92, y, 13.5, INK.white, 'center')
      p.rows.slice(i * 3, i * 3 + 3).forEach((r, k) => button(c, r, x + 11 + k * 55, y + 10, 51, 32, i * 3 + k === at, 15))
    }
    return
  }
  if (record) {
    shape(c, [[x + 10, 23], [x + 16, 29], [x + 10, 35], [x + 4, 29]], INK.magenta)
    write(c, 'Navigation', x + 20, 29, 15, INK.label)
    if (tab === 2) { button(c, p.rows[0], x + 6, 40, 172, 24, true); return }
    const shown = 5, first = Math.max(0, Math.min(at, p.rows.length - shown))
    p.rows.slice(first, first + shown).forEach((r, i) => { const y = 46 + i * 17; if (r.name) { write(c, r.name, x + 5, y, 15, INK.white); write(c, r.words ?? '', WIDE - 9, y, 15, INK.white, 'right') } else fit(c, r.words ?? '', x + 92, y, 15, 170, INK.white, 'center') })
    slide(c, first, shown, p.rows.length, 20, HIGH - 22)
    return
  }
  const shown = 4, first = Math.max(0, Math.min(at - 1, p.rows.length - shown)), step = (HIGH - 8) / shown
  p.rows.slice(first, first + shown).forEach((r, i) => button(c, r, x + 5, 4 + i * step, 174, step - 1, first + i === at))
  slide(c, first, shown, p.rows.length, 3, HIGH - 6)
}
function found(c: Context, p: Page, u: Unit, s: Suite): void {
  write(c, p.title, LEFT + 6, 10, 14.5, INK.label)
  if (p.count) write(c, p.count, WIDE - 6, 10, 14, INK.label, 'right')
  const x = LEFT + 16, w = 218, middle = x + w / 2, i = p.item, one = i?.stations[0], picking = !p.category
  const arrow = (side: number, y: number) => shape(c, [[side < 0 ? x - 11 : x + w + 11, y], [side < 0 ? x - 4 : x + w + 4, y - 9], [side < 0 ? x - 4 : x + w + 4, y + 9]], INK.cyan)
  if (picking) write(c, i?.title ?? '', middle, 32, 21, INK.white, 'center')
  else { c.fillStyle = teal(c, 20, 26); c.fillRect(x, 20, w, 26); write(c, p.category ?? '', middle, 33, 20.5, INK.white, 'center'); if (p.before) arrow(-1, 33); if (p.after) arrow(1, 33) }
  frame(c, x, 50, w, 71, p.error ? INK.edge : INK.cyan, p.error ? 1.2 : 2.6)
  if (!p.error && !p.rows.length) { const [n, all] = (p.count ?? '').split(' of ').map(Number); if (n > 1) arrow(-1, 85); if (n < all) arrow(1, 85) }
  if (p.error) { lines(c, p.error, middle, 85, 20, INK.white, 'center', 27); return }
  if (p.rows.length) { // an identifier being written
    const e = u.sheets[u.sheets.length - 1].entry, letters = (p.rows[0].words ?? '').padEnd(5, ' ')
    for (let k = 0; k < 5; k++) { const on = e !== null && e.place === k; if (on) { c.fillStyle = INK.cyan; c.fillRect(x + 48 + k * 27, 55, 25, 32) } else line(c, [[x + 50 + k * 27, 86], [x + 71 + k * 27, 86]], INK.dim, 1.5); write(c, letters[k], x + 60.5 + k * 27, 71, 26, on ? '#000000' : INK.cyan, 'center') }
    fit(c, i ? i.words : e ? (e.words ? 'No match' : '') : 'Push to enter', middle, 106, 16, w - 12, i ? INK.white : INK.grey, 'center')
    return
  }
  if (!i || !one) { const user = p.category === 'User'; write(c, user ? 'New frequency' : 'None', middle, user ? 73 : 85, 21, INK.white, 'center'); if (user) write(c, 'Push to add', middle, 102, 16, INK.grey, 'center'); return }
  if (i.distance === null || picking) { write(c, written(one.band, one.frequency), middle, 74, 39, INK.cyan, 'center'); fit(c, picking ? one.name : i.title, middle, 108, 19, w - 12, INK.white, 'center'); return }
  // one near: its name, how far and which way, by the satellites
  write(c, i.title, x + 6, 74, 28, INK.cyan)
  put(c, distance(i.distance, u.units), x + w - 5, 64, 17, INK.magenta, 'right')
  const to = `${bearing((i.bearing ?? 0) - (north(s.variation, u.units)))}°`
  write(c, 'TO', x + w - 5, 85, 12.5, INK.white, 'right')
  write(c, to, x + w - 23, 84, 17, INK.magenta, 'right')
  fit(c, i.stations.length === 1 ? `${i.words} ${written(one.band, one.frequency)}`.trim() : i.words, x + 6, 108, 17, w - 12, INK.white)
}
function form(c: Context, p: Page, u: Unit, at: number): void {
  write(c, p.title, LEFT + 6, 10, 14.5, INK.label)
  const [whole, rest, name, ...keys] = p.rows, e = u.sheets[u.sheets.length - 1].entry
  const field = (r: Row, x: number, w: number, on: boolean) => { frame(c, x, 21, w, 29, on ? INK.cyan : INK.edge, on ? 2.4 : 1.2); write(c, r.words ?? '', x + w / 2, 35.5, 22, INK.cyan, 'center') }
  field(whole, LEFT + 68, 50, at === 0)
  write(c, '.', LEFT + 121, 35.5, 22, INK.white, 'center')
  field(rest, LEFT + 124, 52, at === 1)
  frame(c, LEFT + 22, 53, 206, 31, at === 2 ? INK.cyan : INK.edge, at === 2 ? 2.4 : 1.2)
  if (e?.place !== null && e) { const letters = (name.words ?? '').padEnd(10, ' '); for (let k = 0; k < 10; k++) { const on = k === e.place; if (on) { c.fillStyle = INK.cyan; c.fillRect(LEFT + 27 + k * 19.6, 56, 19, 25) } write(c, letters[k], LEFT + 36.5 + k * 19.6, 69, 19, on ? '#000000' : INK.cyan, 'center') } } else write(c, name.words || '__________', LEFT + 125, 68.5, 20, INK.cyan, 'center')
  if (keys.length === 1) button(c, keys[0], LEFT + 22, 88, 206, 29, at === 3)
  else keys.forEach((k, i) => button(c, k, LEFT + 22 + i * 126, 88, 80, 29, at === 3 + i))
}
function asked(c: Context, p: Page, at: number): void {
  write(c, p.title, LEFT + 6, 10, 14.5, INK.label)
  c.fillStyle = INK.white
  c.fillRect(LEFT + 9, 21, 232, 30)
  write(c, p.category ?? '', LEFT + 125, 36, 24, '#1d1d1d', 'center')
  button(c, p.rows[0], LEFT + 9, 56, 102, 28, at === 0)
  button(c, p.rows[1], LEFT + 138, 56, 102, 28, at === 1)
  button(c, p.rows[2], LEFT + 9, 89, 232, 28, at === 2)
}
function popup(c: Context, p: Page, at: number): void {
  veil(c)
  frame(c, 102, 4, 336, 113)
  fit(c, p.title, 270, 38, 19, 316, INK.white, 'center')
  button(c, p.rows[0], 144, 75, 86, 29, at === 0)
  button(c, p.rows[1], 312, 75, 86, 29, at === 1)
}
function intercom(c: Context, rows: readonly Row[], at: number): void { // (7-4)
  frame(c, LEFT + 2, 0, ROOM - 4, HIGH)
  write(c, 'Intercom', LEFT + 6, 12, 17, INK.label)
  write(c, 'Pilot', LEFT + 118, 12, 17.5, INK.label, 'center')
  write(c, 'CoPilot', LEFT + 202, 12, 17.5, INK.label, 'center')
  const field = (r: Row, x: number, y: number, w: number, on: boolean) => { frame(c, x, y, w, 28, on ? INK.cyan : INK.edge, on ? 2.4 : 1.2); write(c, r.words ?? '', x + w / 2, y + 14, 15, INK.cyan, 'center') }
  write(c, 'Volume', LEFT + 6, 38, 15, INK.label)
  field(rows[0], LEFT + 73, 24, 170, at === 0)
  write(c, 'Squelch', LEFT + 6, 68, 15, INK.label)
  field(rows[1], LEFT + 73, 54, 83, at === 1)
  field(rows[2], LEFT + 160, 54, 83, at === 2)
  frame(c, LEFT + 73, 86, 83, 34, at === 3 ? INK.cyan : INK.edge, at === 3 ? 2.4 : 1.2)
  write(c, 'NAV', LEFT + 114, 99, 16, INK.white, 'center')
  box(c, LEFT + 94, 111, 42, 5, 1, rows[3].lit ? '#1fd21f' : '#3a3a3a', '#000000', 1)
}
