// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// How the GI 275's menus look and are worked (8 to 11): a list of large keys with the
// Back key at its left and the scroll arrows at its right, a slider, a keypad of figures
// or letters, or a page of words. The large knob moves the highlight, the small one
// changes a value, and a push of it presses. What each menu holds is in options.ts and
// system.ts, which make it afresh from the unit each time it is asked for.

import { box, clamp, type Context, fall, INK, line, shape, write } from '../paint'
import { fitted, furthest, type Layout, type List, scrolled, type Widget, zone } from '../touch'
import type { Figure } from '../units'
import { look, MIDDLE, press, TONE } from './glass'
import { type At, back, type Sheet, sheet, type Unit } from './state'

// Item is one key of a list. Without act it only tells; with null it cannot be used here.
export interface Item {
  name: string
  value?: Figure | string
  lamp?: boolean
  sign?: string
  act?: (() => void) | null
  turn?: (clicks: number) => void
  chosen?: boolean
  swatch?: string
  beside?: Figure | string // a value in a box of its own, at its right
  ink?: string
  tint?: string // the value's
  left?: boolean
  over?: (c: Context) => void // drawn on the key, in dots from its corner
}
// Pad is a keypad: figures, those a transponder can use, or letters too.
export interface Pad {
  kind: 'figures' | 'octal' | 'letters'
  most: number
  now: string // what stands until something is typed
  signed?: boolean
  small?: boolean // small letters too
  enter: (text: string) => boolean // false where it will not do
  more?: { name: string; act: (text: string) => boolean }[]
}
export interface Slide { words: string; share: number; set: (share: number) => void; step: number; upright?: readonly string[]; mark?: () => string }
export interface Menu {
  title: string
  items?: Item[]
  pad?: Pad
  slide?: Slide
  text?: string
  start?: number
  paint?: (c: Context) => void // a page of its own
  extra?: Widget[]
}

const LEFT = 108, WIDE = 258, HIGH = 92, PITCH = 95, TOP = 57, SHOWN = 4
const height = (m: Menu): number => m.items!.length * PITCH
// choice is a list of which one is taken, and which shuts when it is.
export const choice = <T>(u: Unit, title: string, all: readonly T[], now: T, set: (value: T) => void, words: (value: T) => string = String): Menu => ({ title, items: all.map((v) => ({ name: words(v), chosen: v === now, act: () => { set(v); back(u) } })) })
export const lamp = (name: string, lit: boolean, flip: () => void): Item => ({ name, lamp: lit, act: flip })
export const row = (name: string, value: Figure | string): Item => ({ name, value })

// first is where the highlight starts: on what is chosen now, else on the first that can be pressed.
const first = (m: Menu): number => { const chosen = m.items?.findIndex((i) => i.chosen) ?? -1; return m.start ?? (chosen >= 0 ? chosen : Math.max(0, m.items?.findIndex((i) => i.act) ?? 0)) }
export function settle(u: Unit, menu: (name: string) => Menu): void {
  const s = sheet(u)
  if (!s) return
  const m = menu(s.name)
  if (s.at < 0) { s.at = first(m); reveal(u, s, m) }
  if (m.items && s.at >= m.items.length) s.at = Math.max(0, m.items.length - 1) // the list has grown shorter
}
function reveal(u: Unit, s: Sheet, m: Menu): void { // the highlight is always in sight
  if (!m.items) return
  const now = Math.round((u.touching.scroll[s.name] ?? 0) / PITCH), at = s.at < now ? s.at : s.at > now + SHOWN - 1 ? s.at - SHOWN + 1 : now
  u.touching.scroll[s.name] = clamp(at * PITCH, 0, Math.max(0, height(m) - (434 - 56)))
}
function select(u: Unit, s: Sheet, m: Menu, at: number): void { s.at = clamp(at, 0, Math.max(0, (m.items?.length ?? 1) - 1)); reveal(u, s, m) }

// ---- laying it out ----

function item(s: Sheet, i: Item, k: number): Widget[] {
  const y = k * PITCH + 1, bright = s.at === k, bare = i.act === undefined && !i.turn, act = i.act ? () => { s.at = k; i.act!() } : null
  if (i.beside !== undefined) return [
    press(`${i.name} key`, 0, y, 82, HIGH, { label: i.name, lamp: i.lamp, size: 24, bright }, act),
    press(i.name, 86, y, WIDE - 86, HIGH, { value: i.beside, large: 27, bare: !i.turn, bright: bright && !!i.turn }, i.turn ? () => { s.at = k } : null), // a touch puts the small knob on it
  ]
  const long = i.name.length > 34, size = i.value === undefined && !i.lamp ? (long ? 20 : 27) : i.name.length > 18 ? 21 : 25, key = press(i.name, 0, y, WIDE, HIGH, { label: i.name, value: i.value, sign: i.sign, lamp: i.lamp, size, large: i.value === undefined ? undefined : typeof i.value === 'string' && i.value.length > 15 ? 20 : 27, tint: i.tint, bright, chosen: i.chosen, bare, swatch: i.swatch, left: i.left ?? !!i.swatch, ink: i.ink ?? (i.chosen ? INK.white : undefined), off: i.act === null }, act), paint = key.paint
  return [i.over ? { ...key, paint: (c) => { paint?.(c); i.over!(c) } } : key]
}
const returning = (u: Unit, y = 180, bright = false): Widget => press('Back', 12, y, 90, 126, { label: 'Back', sign: 'back', over: true, size: 28, ink: INK.white, curved: true, bright }, () => back(u), { hold: () => { u.sheets = [] } })
const arrow = (name: 'up' | 'down', y: number, act: (() => void) | null): Widget => zone(380, y, 98, 88, { name, off: act === null, press: act ?? undefined, paint: (c) => {
  look(c, 0, 0, 98, 88, { off: act === null })
  const way = name === 'up' ? -1 : 1, x = 44, m = 44
  shape(c, [[x - 25, m - way * 17], [x + 25, m - way * 17], [x, m + way * 21]], act ? fall(c, m - 21, 42, '#9fe6f5', '#1d86a8') : '#1d4a58')
} })
// hint is what the knob does here, under the Back key (31).
function hint(c: Context): void {
  write(c, 'Scroll', 66, 322, 18, TONE.label, 'center')
  c.save()
  c.translate(66, 342)
  line(c, [[-7, 6], [-7, 0], [0, -6], [7, 0], [7, 6]], TONE.label, 2.2)
  line(c, [[0, -4], [0, 9]], TONE.label, 3.4)
  c.restore()
  write(c, 'PSH', 73, 362, 18, TONE.label, 'center')
  write(c, 'SEL', 82, 381, 18, TONE.label, 'center')
}
const heading = (title: string): Widget => zone(0, 0, 0, 0, { name: 'title', words: title, paint: (c) => { const f = fitted(c, title, 230, 27, 1); write(c, f.lines.join(' '), MIDDLE, 31, f.size, TONE.label, 'center') } })

export function layout(x: At, m: Menu): Layout {
  const { u } = x, s = sheet(u)!, widgets: Widget[] = [heading(m.title), returning(u, 180, !m.pad && !m.slide && !m.items?.some((i) => i.act || i.turn))]
  if (m.paint) widgets.push(zone(0, 0, 0, 0, { name: 'page', paint: m.paint }))
  if (m.extra) widgets.push(...m.extra)
  if (m.pad) return { widgets: [...widgets.slice(0, 1), ...pad(u, s, m.pad)] }
  if (m.slide) return { widgets: [...widgets, ...slider(m.slide)] }
  widgets.push(zone(0, 0, 0, 0, { name: 'hint', paint: hint }))
  if (m.text !== undefined) {
    const lines = Math.ceil(m.text.length / 19) + m.text.split('\n').length, high = Math.max(376, lines * 27 + 16), list: List = { name: s.name, x: LEFT, y: TOP - 1, w: WIDE + 12, h: 377, high, widgets: [zone(0, 0, WIDE, high, { name: 'text', words: m.text, paint: (c) => fitted(c, m.text!, WIDE - 8, 22, 99).lines.forEach((l, k) => write(c, l, 2, 18 + k * 27, 22, INK.white)) })] }
    if (furthest(list) > 0) widgets.push(...[-1, 1].map((way) => { const at = scrolled(u.touching, list), next = clamp(at + way * 120, 0, furthest(list)); return arrow(way < 0 ? 'up' : 'down', way < 0 ? 150 : 246, next === at ? null : () => { u.touching.scroll[s.name] = next }) }))
    return { widgets, lists: [list] }
  }
  const items = m.items ?? [], few = items.length < SHOWN, y = few ? TOP + ((SHOWN - items.length) * PITCH) / 2 : TOP
  if (items.length > SHOWN) widgets.push(arrow('up', 150, s.at > 0 ? () => select(u, s, m, s.at - 1) : null), arrow('down', 246, s.at < items.length - 1 ? () => select(u, s, m, s.at + 1) : null))
  if (!items.length) return { widgets: [...widgets, zone(0, 0, 0, 0, { name: 'none', words: 'None', paint: (c) => write(c, 'None', MIDDLE, 240, 27, TONE.label, 'center') })] }
  return { widgets, lists: [{ name: s.name, x: LEFT, y: y - 1, w: WIDE + 12, h: few ? items.length * PITCH : 434 - 56, high: height(m), widgets: items.flatMap((i, k) => item(s, i, k)) }] }
}
// bar is the scroll bar, white and close by the keys.
export function bar(c: Context, u: Unit, l: Layout): void {
  for (const list of l.lists ?? []) if (furthest(list) > 0) {
    const at = scrolled(u.touching, list), long = (list.h * list.h) / list.high
    c.fillStyle = INK.black
    c.fillRect(list.x + list.w - 6, list.y, 8, list.h)
    line(c, [[list.x + list.w - 3, list.y + (at * list.h) / list.high], [list.x + list.w - 3, list.y + (at * list.h) / list.high + long]], INK.white, 3)
  }
}

// ---- the sliders ----

function slider(l: Slide): Widget[] {
  if (l.upright) { // the levels of a map's detail, one over another
    const top = 96, high = 230, all = l.upright, at = Math.round((1 - l.share) * (all.length - 1))
    return [
      zone(178, top, 124, high, { name: 'slider', words: l.mark?.(), tap: (_, y) => l.set(1 - clamp(Math.floor((y / high) * all.length), 0, all.length - 1) / (all.length - 1)), paint: (c) => {
        box(c, 0, 0, 124, high, 5, '#0a1114', TONE.edge, 2)
        const each = high / all.length
        for (let k = all.length - 1; k >= at; k--) box(c, 5, k * each + 4, 114, each - 6, 3, fall(c, k * each, each, '#a4e3ea', '#54a6b4'))
        all.forEach((t, k) => write(c, t, 62, (k + 0.5) * each, 22, k >= at ? INK.black : INK.white, 'center'))
      } }),
      press('less', 144, 340, 92, 74, { sign: 'down', size: 30 }, l.share > 0 ? () => l.set(clamp(l.share - l.step, 0, 1)) : null),
      press('more', 244, 340, 92, 74, { sign: 'up', size: 30 }, l.share < 1 ? () => l.set(clamp(l.share + l.step, 0, 1)) : null),
    ]
  }
  return [
    { ...zone(114, 110, 252, 116, { name: 'slider', words: l.words, slide: (share) => l.set(share), tap: undefined }), h: 116, paint: (c) => {
      box(c, 0, 0, 252, 116, 4, '#0a1114', TONE.edge, 2)
      shape(c, [[8, 108], [244, 24], [244, 108]], '#5b656c')
      const at = 8 + 236 * l.share
      if (l.share > 0) shape(c, [[8, 108], [at, 108 - 84 * l.share], [at, 108]], '#3f9fdc')
      write(c, l.words, 50, 32, 31, TONE.value, 'center')
    } },
    press('less', 114, 236, 124, 88, { sign: 'left', size: 34 }, l.share > 0 ? () => l.set(clamp(l.share - l.step, 0, 1)) : null),
    press('more', 242, 236, 124, 88, { sign: 'right', size: 34 }, l.share < 1 ? () => l.set(clamp(l.share + l.step, 0, 1)) : null),
  ]
}

// ---- the keypads ----

const alphabet = (p: Pad): string => (p.kind === 'octal' ? '01234567' : p.kind === 'figures' ? '0123456789' : `ABCDEFGHIJKLMNOPQRSTUVWXYZ${p.small ? 'abcdefghijklmnopqrstuvwxyz' : ''}0123456789`)
const bare = (text: string): string => text.replace('-', '')
export function type(s: Sheet, p: Pad, letter: string): void {
  const now = s.text ?? ''
  if (letter === '±') { const t = s.text ?? p.now; s.text = t.startsWith('-') ? t.slice(1) : `-${t}`; return }
  if (bare(now).length >= p.most) return
  s.text = now + letter
  s.place = bare(s.text).length
}
const rub = (s: Sheet): void => { s.text = s.text === null ? '' : s.text.slice(0, -1); s.place = bare(s.text).length }
function commit(u: Unit, act: (text: string) => boolean, text: string): void {
  const s = u.sheets.pop()!
  if (!act(text)) u.sheets.push(s)
}
function pad(u: Unit, s: Sheet, p: Pad): Widget[] {
  const letters = p.kind === 'letters', text = s.text ?? p.now, out: Widget[] = [], key = (name: string, x: number, y: number, w: number, h: number, size: number) => out.push(press(name, x, y, w, h, { label: name, size, ink: INK.white }, () => type(s, p, name))), y = letters ? 66 : 57
  const field = letters ? { x: 62, w: 224, h: 54 } : { x: 121, w: 139, h: 76 }
  out.push(zone(field.x, y, field.w, field.h, { name: 'typed', words: text, paint: (c) => {
    box(c, 0, 0, field.w, field.h, 0, '#767c80')
    const f = fitted(c, text || ' ', field.w - 16, letters ? 32 : 42, 1), shown = letters ? text : s.text === null ? text : text.padEnd(p.kind === 'octal' ? p.most : 0, '_')
    c.fillStyle = '#5cc6e8'
    if (s.text === null || letters) c.fillRect(6, 8, letters ? field.w - 12 : field.w - 12, field.h - 16)
    write(c, `${shown}${letters && text.length < p.most ? '_' : ''}`, letters ? 10 : field.w - 10, field.h / 2 + 1, f.size, s.text === null || letters ? INK.black : INK.white, letters ? 'left' : 'right')
  } }))
  out.push(press('BKSP', letters ? 292 : 265, y + 2, letters ? 74 : 86, field.h - 4, { label: 'BKSP', sign: 'erase', size: letters ? 18 : 25, ink: INK.white }, text ? () => rub(s) : null))
  const done = s.text === null ? p.now !== '' : bare(s.text).length > 0 && (p.kind !== 'octal' || s.text.length === p.most)
  const enter = (x: number, up: number, w: number, h: number) => press('Enter', x, up, w, h, { label: 'Enter', sign: 'enter', size: letters ? 20 : 27, ink: INK.white, curved: !letters }, done ? () => commit(u, p.enter, s.text ?? p.now) : null)
  if (letters) {
    '1234567890'.split('').forEach((l, k) => key(l, 23 + k * 43.4, 166, 41, 41, 32))
    ;['QWERTYUIOP', 'ASDFGHJKL', 'ZXCVBNM'].forEach((r, n) => r.split('').forEach((l, k) => key(p.small && u.small ? l.toLowerCase() : l, [23, 44, 88][n] + k * 43.4, 210 + n * 44, 41, 41, 32)))
    if (p.small) out.push(press('case', 334, 348, 60, 64, { label: u.small ? 'ABC' : 'abc', size: 22, ink: INK.white }, () => { u.small = !u.small }))
    out.push(press('Back', 146, 348, 86, 64, { label: 'Back', sign: 'back', over: true, size: 21, ink: INK.white }, () => back(u), { hold: () => { u.sheets = [] } }), enter(240, 348, 86, 64))
    return out
  }
  out.push(returning(u), enter(378, 180, 92, 126))
  '123456789'.split('').forEach((l, k) => { if (p.kind === 'figures' || Number(l) < 8) key(l, 104 + (k % 3) * 92, 139 + Math.floor(k / 3) * 73, 87, 69, 38) })
  if (p.kind === 'octal') key('0', 288, 285, 87, 69, 38)
  else { key('0', 196, 358, 87, 69, 38); if (p.signed) out.push(press('±', 104, 358, 87, 69, { label: '+/−', size: 30, ink: INK.white }, () => type(s, p, '±'))) }
  p.more?.forEach((m, k) => out.push(press(m.name, 104 + k * 138, 361, 133, 67, { label: m.name, size: 27, ink: INK.white }, m.name === 'ENT + ID' && !done ? null : () => commit(u, m.act, s.text ?? p.now))))
  return out
}

// ---- the knobs ----

// outer moves the highlight, or the place of the next letter.
export function outer(u: Unit, m: Menu, clicks: number): void {
  const s = sheet(u)!
  if (m.pad) { s.text ??= m.pad.now; s.place = clamp(s.place + clicks, 0, Math.min(m.pad.most - 1, bare(s.text).length)) }
  else if (m.text !== undefined) u.touching.scroll[s.name] = Math.max(0, (u.touching.scroll[s.name] ?? 0) + clicks * 54)
  else if (m.slide) m.slide.set(clamp(m.slide.share + clicks * m.slide.step, 0, 1))
  else select(u, s, m, s.at + clicks)
}
// inner changes the value under the highlight, or the letter; on a key without one it scrolls as the large knob does.
export function inner(u: Unit, m: Menu, clicks: number): void {
  const s = sheet(u)!, i = m.items?.[s.at]
  if (m.pad) {
    if (s.text === null) { s.text = m.pad.now; s.place = 0 }
    const less = s.text.startsWith('-'), text = bare(s.text).split(''), all = alphabet(m.pad), at = all.indexOf(text[s.place] ?? ''), next = at < 0 ? (clicks > 0 ? 0 : all.length - 1) : (((at + clicks) % all.length) + all.length) % all.length
    text[s.place] = all[next]
    s.text = `${less ? '-' : ''}${text.join('')}`
  } else if (m.slide) m.slide.set(clamp(m.slide.share + clicks * m.slide.step, 0, 1))
  else if (i?.turn) i.turn(clicks)
  else outer(u, m, clicks)
}
export function push(u: Unit, m: Menu): void {
  const s = sheet(u)!
  if (m.pad) { const text = s.text ?? m.pad.now; if (bare(text) && (m.pad.kind !== 'octal' || text.length === m.pad.most)) commit(u, m.pad.enter, text) }
  else if (m.items?.[s.at]?.act) m.items[s.at].act!()
  else if (m.slide || m.text !== undefined || !m.items?.some((i) => i.act || i.turn)) back(u)
}
