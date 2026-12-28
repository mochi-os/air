// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The windows that open over a page: menus that slide over it, lists to choose from,
// questions and the keypads. Each is named in the pane's state and laid out afresh, so
// that what it does is always done to things as they stand.
// (190-01717-10 Rev U, 1-18 to 1-20.)

import { box, clamp, type Context, fall, INK, put, sign, width, write } from '../paint'
import { clear, type Half, open, type Room, shut, type Unit, visit } from './state'
import { key, type Layout, type List, panel, type Widget, words, zone } from '../touch'
import type { Figure } from '../units'

// Choice is a list with the value now set lit; more keys may stand under it.
export interface Choice { title: string; items: { words: string; value?: Figure | string; chosen?: boolean; off?: boolean; pick: () => void }[]; stay?: boolean; empty?: string }
// Entry is what a keypad fills in. accept answers false for what cannot be.
export interface Entry {
  title: string
  kind: 'number' | 'letters'
  now: string // what it holds before a figure is entered
  unit?: string
  most?: number // figures or letters
  places?: number // of its figures stand after the point
  signed?: boolean
  hint?: (text: string) => { text: string; words: string } // letters filled in ahead of the pilot, and what they name
  accept: (text: string) => boolean | void
  beside?: Widget[] // its own keys
  stay?: boolean // its accept says where to go next
}
export interface Question { title: string; words: string; keys: { words: string; press: () => void }[] }
export type Choices = Record<string, (r: Room, detail: string) => Choice>
export type Entries = Record<string, (r: Room, detail: string) => Entry>
export type Questions = Record<string, (r: Room, detail: string) => Question>
export type Menus = Record<string, (r: Room, detail: string) => Layout>

export const half = (r: Room): Half => (r.p === r.u.map ? 'map' : 'flight')
export const FOOTER = 655 // where the map side's row of keys stands
export const STRIP = 738 // and the bar under it that says what the knob does

// sheet is a window's ground, with its title across the top.
export const sheet = (x: number, y: number, w: number, h: number, title: string, mark?: string): Widget => panel(x, y, w, h, {
  tint: '#050709', name: `sheet ${title}`,
  paint: (c) => {
    box(c, 1.5, 1.5, w - 3, 34, [6, 6, 0, 0], fall(c, 0, 36, '#4a4f56', '#0a0c0f'))
    write(c, title, w / 2 + (mark ? 13 : 0), 19, 19, INK.white, 'center')
    if (mark) sign(c, mark, w / 2 - width(c, title, 19) / 2 - 8, 19, 22)
  },
})
// toggle is a key with a lamp that shows whether it is on.
export const toggle = (x: number, y: number, w: number, h: number, text: string, on: boolean, press: (() => void) | null, more: Partial<Widget> = {}): Widget => key(x, y, w, h, text, press, { lamp: on, size: 19, ...more })
// setting is a key with its value under its name.
export const setting = (x: number, y: number, w: number, h: number, text: string, value: Figure | string, press: (() => void) | null, more: Partial<Widget> = {}): Widget => key(x, y, w, h, text, press, { value, size: 18, large: 21, ...more })
export const returns = (r: Room, x: number, y: number, w = 72, h = 77): Widget => key(x, y, w, h, 'Back', () => shut(r.p), { sign: 'back', size: 17 })
export const homes = (r: Room, x: number, y: number, w = 72, h = 77): Widget => key(x, y, w, h, 'Home', () => visit(r.u, 'home'), { sign: 'home', size: 17 })
export const opens = (r: Room, name: string) => (): void => open(r.u, r.p, name)

// menu slides over the foot of a page. Its own keys are laid out from its corner.
export function menu(r: Room, title: string, high: number, widgets: Widget[], more: { mark?: string; wide?: number; lists?: List[]; x?: number } = {}): Layout {
  const map = half(r) === 'map', w = more.wide ?? Math.min(r.wide, 512), x = more.x ?? 0, foot = map ? STRIP : 768, y = foot - high
  const low = foot - 82 - y
  return {
    clear: true, shut: () => clear(r.p),
    widgets: [sheet(x, y, w, high, title, more.mark), ...widgets.map((k) => ({ ...k, x: k.x + x, y: k.y + y })), returns(r, x + 5, y + low), ...(map ? [homes(r, x + 80, y + low)] : [])],
    lists: more.lists?.map((l) => ({ ...l, x: l.x + x, y: l.y + y })),
  }
}

// ---- lists to choose from ----

export function choice(r: Room, c: Choice): Layout {
  const w = Math.min(320, r.wide - 60), row = 74, shown = Math.min(c.items.length || 1, 7), h = 44 + shown * row, x = (r.wide - w) / 2, y = Math.max(20, (700 - h) / 2), chosen = c.items.findIndex((i) => i.chosen), name = `choice ${c.title}`
  if (r.p.touching.scroll[name] === undefined && chosen >= 0) r.p.touching.scroll[name] = Math.max(0, (chosen - (shown - 1) / 2) * row) // it opens at the value set (1-18)
  return {
    shut: () => { delete r.p.touching.scroll[name]; shut(r.p) },
    widgets: [sheet(x, y, w, h, c.title), ...(c.items.length ? [] : [words(x + w / 2, y + 44 + row / 2, c.empty ?? 'None', 19, { align: 'center', ink: INK.grey })])],
    lists: [{ name, x: x + 6, y: y + 40, w: w - 12, h: h - 46, high: c.items.length * row, widgets: c.items.map((i, k) => key(2, k * row + 2, w - 24, row - 4, i.words, i.off ? null : () => { delete r.p.touching.scroll[name]; if (!c.stay) shut(r.p); i.pick() }, { name: `${k} ${i.words}`, chosen: i.chosen, value: i.value, size: 20, tint: i.chosen ? INK.white : undefined })) }],
  }
}

// ---- questions ----

export function question(r: Room, q: Question): Layout {
  const w = Math.min(430, r.wide - 50), lines = wrapped(q.words, 40), h = 170 + lines.length * 25, x = (r.wide - w) / 2, y = Math.max(20, 330 - h / 2), each = (w - 20 - (q.keys.length - 1) * 8) / q.keys.length
  return { widgets: [sheet(x, y, w, h, q.title), words(x + w / 2, y + 64, lines.join('\n'), 19, { align: 'center' }), ...q.keys.map((k, i) => key(x + 10 + i * (each + 8), y + h - 84, each, 74, k.words, () => { shut(r.p); k.press() }, { size: 20 }))] }
}
export function wrapped(text: string, letters: number): string[] {
  return text.split('\n').flatMap((part) => {
    const out: string[] = []
    let now = ''
    for (const word of part.split(' ')) {
      if (now && now.length + word.length >= letters) { out.push(now); now = word } else now = now ? `${now} ${word}` : word
    }
    return [...out, now]
  })
}

// ---- keypads ----

const FIGURES = '0123456789', LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', BOARD = ['QWERTYUIOP', 'ASDFGHJKL', 'ZXCVBNM']
// written is an entry as its field shows it: figures filled in from the right, with their point.
export function written(e: Entry, text: string, begun: boolean): string {
  if (!begun) return e.now
  if (e.kind === 'letters') return text
  const minus = text.startsWith('-'), figures = minus ? text.slice(1) : text
  if (!e.places) return `${minus ? '-' : ''}${figures || '0'}`
  const all = figures.padStart(e.places + 1, '0')
  return `${minus ? '-' : ''}${all.slice(0, -e.places)}.${all.slice(-e.places)}`
}
export function type(u: Unit, e: Entry, letter: string): void {
  const t = u.entry, before = t.begun ? t.text : ''
  if (letter === '-') { t.text = before.startsWith('-') ? before.slice(1) : `-${before}`; t.begun = true; return }
  if (before.replace('-', '').length >= (e.most ?? 12)) return
  const at = e.kind === 'letters' ? (t.begun ? t.at : 0) : before.length
  t.text = before.slice(0, at) + (t.shift ? letter.toLowerCase() : letter) + before.slice(at)
  t.at = at + 1
  t.begun = true
}
export function erase(u: Unit, e: Entry): void {
  const t = u.entry
  if (!t.begun) { t.text = e.kind === 'letters' ? e.now.slice(0, -1) : ''; t.begun = true; t.at = t.text.length; return }
  const at = e.kind === 'letters' ? t.at : t.text.length
  t.text = t.text.slice(0, Math.max(0, at - 1)) + t.text.slice(at)
  t.at = Math.max(0, at - 1)
}
export function accept(r: Room, e: Entry): void {
  const t = r.u.entry, filled = t.begun && e.hint ? e.hint(t.text).text : t.text, text = !t.begun ? e.now : e.kind === 'letters' ? filled : written(e, t.text, true)
  if (!e.stay) shut(r.p)
  if (e.accept(text) === false) {
    if (!e.stay) r.p.windows = [...r.p.windows, `question:refused/${e.title}`]
    t.text = ''; t.begun = false; t.at = 0
  }
}
// turns is the knobs on an open keypad: the outer moves along it, the inner changes the letter there (1-21).
export function turns(u: Unit, e: Entry, outer: boolean, clicks: number): void {
  const t = u.entry
  if (!t.begun) { t.text = e.kind === 'letters' ? '' : e.now.replace(/[^0-9]/g, ''); t.begun = true; t.at = e.kind === 'letters' ? 0 : Math.max(0, t.text.length - 1) }
  if (outer) { t.at = clamp(t.at + clicks, 0, e.kind === 'letters' ? Math.min(t.text.length, (e.most ?? 12) - 1) : Math.max(0, t.text.length - 1)); return }
  const set = e.kind === 'letters' ? `${LETTERS}${FIGURES} ` : FIGURES, own = t.text[t.at]?.toUpperCase(), from = own === undefined ? (clicks > 0 ? -1 : 0) : set.indexOf(own), next = set[(((from + clicks) % set.length) + set.length) % set.length]
  t.text = t.text.slice(0, t.at) + next + t.text.slice(t.at + 1)
}
const round = (x: number, y: number, r: number, text: string, press: () => void): Widget => zone(x - r, y - r, 2 * r, 2 * r, {
  name: text, words: text, press,
  paint: (c) => {
    c.beginPath(); c.arc(r, r, r - 1.5, 0, 7)
    c.fillStyle = fall(c, 0, 2 * r, '#2b3947', '#020304'); c.fill()
    c.strokeStyle = INK.edge; c.lineWidth = 2; c.stroke()
    write(c, text, r, r, r * (text.length > 1 ? 0.8 : 1.05), INK.white, 'center')
  },
})
function field(c: Context, w: number, h: number, e: Entry, u: Unit): void { // what is entered, on a cyan ground as it is selected
  const t = u.entry, text = written(e, t.text, t.begun)
  box(c, 0, 0, w, h, 3, '#7d8388')
  if (e.kind === 'letters') {
    const ahead = t.begun && e.hint ? e.hint(t.text) : null
    if (!t.begun) box(c, 3, 3, w - 6, h - 6, 2, INK.cyan)
    let x = 10
    const all = `${ahead ? ahead.text : text}`, size = h * 0.56
    for (let i = 0; i < all.length; i++) {
      const wide = width(c, all[i], size)
      if (t.begun && i === t.at) box(c, x - 1, 4, wide + 2, h - 8, 1, INK.cyan)
      write(c, all[i], x, h / 2, size, i >= text.length ? '#00666c' : INK.black)
      x += wide + 1.5
    }
    if (t.begun && t.at >= all.length) box(c, x, h - 9, 12, 4, 1, INK.cyan)
    return
  }
  box(c, w * 0.1, 3, w * 0.8, h - 6, 2, INK.cyan)
  put(c, { text, unit: e.unit ?? '' }, w * 0.86, h / 2, h * 0.68, INK.black, 'right')
}
// keypad is the one of the side it opens on: small on the flight display, a page of its own on the map's (1-20, 3-42).
export function keypad(r: Room, e: Entry): Layout {
  const { u } = r, enter = () => accept(r, e), letter = (l: string) => () => type(u, e, l), away = () => { shut(r.p) }
  if (half(r) === 'flight') {
    const w = 392, x = Math.max(8, Math.min(r.wide - 500, (r.wide - 490) / 2)), y = 456
    return {
      clear: true, shut: away,
      widgets: [
        panel(x + w - 6, y + 206, 104, 96, { tint: '#050709' }), panel(x, y, w, 302, { tint: '#050709' }), words(x + 78, y + 20, e.title, 17, { align: 'center' }), zone(x + 14, y + 36, 128, 34, { paint: (c) => field(c, 128, 34, e, u) }),
        key(x + 26, y + 78, 106, 62, 'Backspace', () => erase(u, e), { size: 15, value: '←', large: 21, tint: INK.white }), ...[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => round(x + 192 + ((n - 1) % 3) * 73, y + 44 + Math.floor((n - 1) / 3) * 73, 32, String(n), letter(String(n)))),
        ...(e.signed ? [round(x + 192, y + 263, 32, '+/-', letter('-'))] : []), round(x + 265, y + 263, 32, '0', letter('0')), key(x + 4, y + 222, 74, 76, 'Back', away, { sign: 'back', size: 17 }), key(x + w + 6, y + 220, 86, 76, 'Enter', enter, { value: '↵', size: 18, large: 24, tint: INK.white }),
        ...(e.beside ?? []).map((b) => ({ ...b, x: b.x + x, y: b.y + y })),
      ],
    }
  }
  const w = r.wide, x = (w - 512) / 2, out: Widget[] = [zone(0, 0, w, STRIP, { paint: (c) => { c.fillStyle = '#030405'; c.fillRect(0, 0, w, STRIP) } }), words(w / 2, 20, e.title, 20, { align: 'center' })]
  const letters = e.kind === 'letters', t = u.entry
  out.push(zone(x + 10, 44, letters ? 250 : 270, 44, { paint: (c) => field(c, letters ? 250 : 270, 44, e, u) }), key(x + 388, 38, 118, 58, 'Backspace', () => erase(u, e), { size: 17, value: '←', large: 20, tint: INK.white }))
  if (letters) out.push(key(x + 268, 38, 56, 58, '', () => { t.at = Math.max(0, t.at - 1) }, { sign: 'left', name: 'before' }), key(x + 328, 38, 56, 58, '', () => { t.at = Math.min(t.text.length, t.at + 1) }, { sign: 'right', name: 'after' }))
  if (letters && e.hint) out.push(words(x + 16, 104, t.begun ? e.hint(t.text).words : '', 16, { ink: INK.label }))
  if (!letters) {
    for (let n = 1; n <= 9; n++) out.push(round(x + 146 + ((n - 1) % 3) * 110, 180 + Math.floor((n - 1) / 3) * 110, 46, String(n), letter(String(n))))
    out.push(round(x + 256, 510, 46, '0', letter('0')))
    if (e.signed) out.push(round(x + 146, 510, 46, '+/-', letter('-')))
  } else if (t.letters === 'alphabet') {
    LETTERS.split('').forEach((l, i) => { const last = i === 25; out.push(key(x + 6 + (last ? 0 : i % 5) * 63, 124 + Math.floor(i / 5) * 74, 60, 70, t.shift ? l.toLowerCase() : l, letter(l), { size: 27, name: l, ink: INK.white })) })
    for (let n = 0; n <= 9; n++) out.push(round(x + 358 + ((n || 11) - 1) % 3 * 62, 158 + Math.floor(((n || 11) - 1) / 3) * 74, 29, String(n), letter(String(n))))
  } else {
    FIGURES.split('').forEach((_, i) => { const n = String((i + 1) % 10); out.push(key(x + 4 + i * 50.6, 124, 47, 68, n, letter(n), { size: 25, ink: INK.white })) })
    BOARD.forEach((row, k) => row.split('').forEach((l, i) => out.push(key(x + 4 + (i + [0, 0.5, 1.5][k]) * 50.6, 196 + k * 72, 47, 68, t.shift ? l.toLowerCase() : l, letter(l), { size: 25, name: l, ink: INK.white }))))
  }
  if (letters) {
    out.push(key(x + 6, 572, 90, 66, 'Shift', () => { t.shift = !t.shift }, { sign: 'up', size: 16, chosen: t.shift }), key(x + 106, 572, 250, 66, 'Space', letter(' '), { size: 20 }))
    out.push(key(x + 366, 572, 140, 66, 'Layout', () => { t.letters = t.letters === 'alphabet' ? 'typewriter' : 'alphabet' }, { value: t.letters === 'alphabet' ? 'ABCDE' : 'QWERTY', size: 16, large: 18 }))
  }
  out.push(...(e.beside ?? []).map((b) => ({ ...b, x: b.x + x })), returns(r, 5, FOOTER), homes(r, 80, FOOTER), key(w - 100, FOOTER, 95, 77, 'Enter', enter, { value: '↵', size: 18, large: 24, tint: INK.white }))
  out.push(zone(0, STRIP, w, 30, { paint: (c) => { box(c, 0, 0, w, 30, 0, '#000'); write(c, `Push Enter   ◆   ${letters ? 'Text' : 'Numeric'} Entry`, 12, 15, 15, INK.white) } }))
  return { widgets: out }
}
