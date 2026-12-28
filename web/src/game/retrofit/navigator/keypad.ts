// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The keypads (1-12, 1-13): letters on three sets of keys, on a typewriter's or on the
// slider, as the pilot has chosen; and round keys for figures. What is typed is kept in
// the unit's state; the inner ring changes the character the outer one has gone to, and
// a push of the knob enters it.

import { box, type Context, D, decimals, fall, INK, line, width, write } from '../paint'
import { key, type Widget, zone } from '../touch'
import { FULL, heading, type Item, PAGE, plain, pop, type Sheet } from './frame'
import type { Desk } from './state'

const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', WORDS = `${LETTERS} -./'`
// put types a character: over the whole where nothing has been typed yet.
export function put(d: Desk, character: string, most: number): void {
  const t = d.u.typed
  t.text = t.fresh ? character : (t.text.slice(0, t.at) + character + t.text.slice(t.at)).slice(0, most)
  t.at = t.fresh ? character.length : Math.min(most, t.at + 1)
  t.fresh = false
}
export function rub(d: Desk): void {
  const t = d.u.typed
  if (t.fresh) t.text = ''
  else t.text = t.text.slice(0, Math.max(0, t.at - 1)) + t.text.slice(t.at)
  t.at = t.fresh ? 0 : Math.max(0, t.at - 1)
  t.fresh = false
}
const dial = (d: Desk, set: string, most: number) => (ring: 'outer' | 'inner', clicks: number): void => {
  const t = d.u.typed, way = Math.sign(clicks)
  if (ring === 'outer') { t.fresh = false; t.at = Math.max(0, Math.min(Math.min(most - 1, t.text.length), t.at + way)); return }
  if (t.fresh) { t.fresh = false; t.at = 0 }
  const at = Math.min(t.at, most - 1), now = t.text[at], next = set[((now === undefined ? (way > 0 ? -1 : 0) : set.indexOf(now)) + clicks + set.length * 8) % set.length]
  t.text = t.text.slice(0, at) + next + t.text.slice(at + 1)
  t.at = at
}
// wrong is the window that says why an entry will not do.
export const wrong = (d: Desk): Sheet['over'] => (d.u.typed.wrong ? pop('', 640, 230, (x, y, w, h) => ({
  widgets: [...d.u.typed.wrong.split('\n').map((r, i): Widget => ({ kind: 'words', x: x + w / 2, y: y + 24 + i * 34, w: 0, h: 0, words: r, size: 25, align: 'center' })), key(x + w / 2 - 95, y + h - 74, 190, 68, 'OK', () => { d.u.typed.wrong = '' }, { size: 26 })],
}), () => { d.u.typed.wrong = '' }) : null)

const cap = (d: Desk, x: number, y: number, w: number, h: number, c: string, most: number): Widget => key(x, y, w, h, c === ' ' ? 'Space' : c, () => put(d, c, most), { size: c === ' ' ? 24 : 50, weight: 500, name: `letter ${c}` })
const erase = (d: Desk, x: number, y: number, w: number, h: number, words = 'BKSP'): Widget => key(x, y, w, h, words, () => rub(d), { sign: 'erase', size: 20 })
// entry is the grey field, what is typed dark on cyan, what the unit has filled in after it cyan.
export const entry = (x: number, y: number, w: number, h: number, text: string, fill: string, at: number, whole: boolean, size: number, now: number, right?: (c: Context) => void, align: 'left' | 'center' = 'left', muted: string = INK.cyan): Widget => zone(x, y, w, h, {
  name: 'entry', paint: (c) => {
    box(c, 0, 0, w, h, 4, fall(c, 0, h, '#5a636d', '#868f98'), '#a9b2bb', 1.4)
    const all = width(c, text + fill, size), from = align === 'center' ? (w - all) / 2 : 12, typed = width(c, text, size)
    if (text && whole) { c.fillStyle = INK.cyan; c.fillRect(from - 3, 4, typed + 6, h - 8) }
    write(c, text, from, h / 2, size, whole ? INK.black : INK.white)
    write(c, fill, from + typed, h / 2, size, muted)
    if (!whole && Math.floor(now * 2) % 2 === 0) { const to = from + width(c, text.slice(0, at), size); line(c, [[to + 1, 6], [to + 1, h - 6]], INK.cyan, 3) }
    right?.(c)
  },
})

export interface Letters {
  title: string
  most: number
  done: (text: string) => void
  words?: boolean // spaces and stops too
  fill?: string // what the unit has guessed the rest to be
  under?: string // the line beneath the field
  mark?: (c: Context, x: number, y: number) => void // the kind of waypoint, at the field's right end
  quick?: Widget | null // FastFind's key, laid where the keypad has room for it
}
// letters is the keypad of the pilot's choice with its field over it.
export function letters(d: Desk, o: Letters): Sheet {
  const { u, s } = d, t = u.typed, how = u.settings.keyboard, slider = how === 'slider', p = slider ? PAGE : FULL, enter = (): void => o.done(t.text), out: Widget[] = []
  const head = 116, quick = o.quick === undefined ? null : o.quick, far = how === 'alphabet' ? 220 : 0, room = p.w - 16 - 104 - (quick ? 232 : 0) - far
  out.push(zone(p.x, p.y, p.w, p.h, { name: 'keypad', paint: (c) => { plain(c, 0, 0, p.w, p.h); write(c, o.title, 14 + room / 2, 16, 20, INK.label, 'center'); if (o.under) write(c, o.under, 14, 98, 22, INK.white) } }))
  out.push(entry(p.x + 8, 30, room - 8, 52, t.text, o.fill ?? '', t.at, t.fresh, 38, s.time, o.mark && ((c) => o.mark!(c, room - 34, 26))))
  out.push(erase(d, p.x + 8 + room, 8, 96, head - 12))
  if (quick) out.push({ ...quick, x: p.x + 112 + room, y: 8, w: 224, h: head - 12 })
  const x = p.x + 4, w = p.w - 8
  if (how === 'typewriter') {
    const marks = t.keys === 'marks', rows = marks ? ['1234567890', "-./'"] : ['1234567890', 'QWERTYUIOP', 'ASDFGHJKL', 'ZXCVBNM'], high = 72, wide = w / 10
    rows.forEach((r, k) => [...r].forEach((c, i) => out.push(cap(d, x + (i + (10 - r.length) / 2) * wide + 2, head + k * high + 2, wide - 4, high - 4, c, o.most))))
    const y = head + 4 * high + 2, h = p.h - y - 4
    if (o.words) out.push(key(x + 2 * wide, y, 4 * wide - 4, h, 'Space', () => put(d, ' ', o.most), { size: 24, name: 'letter  ' }), key(x, y, 2 * wide - 4, h, marks ? 'ABC' : '#+=', () => { t.keys = marks ? 'first' : 'marks' }, { size: 26 }))
    out.push(key(x + 7 * wide, y, 3 * wide, h, 'Enter', enter, { size: 28 }))
  } else if (slider) {
    const set = o.words ? WORDS : LETTERS, at = Math.max(0, Math.min(set.length - 5, t.slide)), wide = w / 5, long = PAGE.w - 28
    ;[...set.slice(at, at + 5)].forEach((c, i) => out.push(cap(d, x + i * wide + 3, head + 6, wide - 6, 138, c, o.most)))
    out.push(zone(p.x + 14, 274, long, 92, { name: 'selector', slide: (share) => { t.slide = Math.round(share * set.length - 2.5); t.slide = Math.max(0, Math.min(set.length - 5, t.slide)) }, paint: (c) => {
      const each = long / set.length
      box(c, 0, 0, long, 92, 5, INK.black, INK.edge, 2)
      c.fillStyle = 'rgba(31,169,184,0.75)'
      c.fillRect(at * each, 2, each * 5, 88)
      ;[...set].forEach((l, i) => write(c, l === ' ' ? '␣' : l, (i + 0.5) * each, 46, 25, INK.white, 'center'))
    } }), key(x + w - 260, 378, 256, 100, 'Enter', enter, { sign: 'enter', size: 28 }))
  } else {
    const set = t.keys === 'second' ? 'NOPQRSTUVWXYZ' : t.keys === 'figures' || t.keys === 'marks' ? (o.words ? "1234567890-./'" : '1234567890') : 'ABCDEFGHIJKLM', wide = w / 8, high = (p.h - head - 34) / 2, y = head + 4
    ;(['first', 'second'] as const).forEach((k, i) => out.push(key(p.x + p.w - 216 + i * 108, 8, 102, head - 12, i ? 'N–Z' : 'A–M', () => { t.keys = k }, { size: 28, chosen: t.keys === k })))
    ;[...set].slice(0, 7).forEach((c, i) => out.push(cap(d, x + i * wide + 2, y, wide - 4, high - 4, c, o.most)))
    out.push(key(x + 7 * wide + 2, y, wide - 4, high - 4, '123', () => { t.keys = 'figures' }, { size: 32, chosen: t.keys === 'figures' }))
    const rest = [...set].slice(7), figures = t.keys === 'figures' && o.words
    rest.slice(0, figures ? 4 : 6).forEach((c, i) => out.push(cap(d, x + i * wide + 2, y + high, wide - 4, high - 4, c, o.most)))
    if (figures) rest.slice(4).forEach((c, i) => out.push({ ...cap(d, x + (4 + i * 0.5) * wide + 2, y + high, wide / 2 - 4, high - 4, c, o.most), size: 34 }))
    if (o.words) out.push(key(x + 6 * wide + 2, y + high, wide - 4, high - 4, 'Space', () => put(d, ' ', o.most), { size: 24, name: 'letter  ' }), key(x + 7 * wide + 2, y + high, wide - 4, high - 4, 'Enter', enter, { size: 26, sign: 'enter' }))
    else out.push(key(x + 6 * wide + 2, y + high, wide * 2 - 4, high - 4, 'Enter', enter, { size: 28, sign: 'enter' }))
    out.push(zone(p.x + p.w / 2 - 80, p.h - 26, 160, 24, { name: 'sets', paint: (c) => ['first', 'second', 'figures'].forEach((k, i) => { c.beginPath(); c.arc(56 + i * 24, 12, 7, 0, 7); c.fillStyle = t.keys === k ? INK.cyan : INK.white; c.fill() }) }))
  }
  return { ground: 'black', widgets: out, wide: !slider, over: wrong(d), turn: dial(d, o.words ? WORDS : LETTERS, o.most), push: enter, hint: 'Psh Enter' }
}

export interface Figures {
  title: string
  most: number // figures
  show: (digits: string) => string // how the figures typed are written
  unit?: string
  done: (digits: string) => void // puts why it will not do in typed.wrong, or takes it and shuts the keypad
  digits?: string // those that may be typed
  keys?: Item[] // others beside them: a value the unit knows, a sign, another unit
  under?: string
  sign?: Widget
}
// round is a figure's own key.
export const round = (x: number, y: number, r: number, figure: string, press: (() => void) | null): Widget => zone(x - r, y - r, r * 2, r * 2, {
  name: `figure ${figure}`, words: figure, press: press ?? undefined, off: press === null,
  paint: (c) => {
    c.beginPath(); c.arc(r, r, r - 2, 0, 7)
    c.fillStyle = fall(c, 0, r * 2, press ? '#47525e' : '#22272d', '#05070a'); c.fill()
    c.strokeStyle = press ? '#8d9aa6' : '#3a4149'; c.lineWidth = 2; c.stroke()
    write(c, figure, r, r + 1, r * 1.1, press ? INK.white : INK.dim, 'center', 500)
  },
})
export function figures(d: Desk, o: Figures): Sheet {
  const { u, s } = d, t = u.typed, enter = (): void => o.done(t.text), may = o.digits ?? '0123456789', x = PAGE.x, r = 48, extra = o.keys ?? [], shown = o.show(t.text) + (o.unit ? ` ${o.unit}` : '')
  return {
    ground: 'black', over: wrong(d), turn: dial(d, may, o.most), push: enter, hint: 'Num Entry / Psh Enter',
    widgets: [
      zone(PAGE.x, 0, PAGE.w, PAGE.h, { name: 'keypad', paint: (c) => { plain(c, 0, 0, PAGE.w, PAGE.h); heading(c, o.title, undefined, 0, PAGE.w, 22); if (o.under) write(c, o.under, PAGE.w / 2 - 60, 122, 21, INK.white, 'center') } }),
      entry(x + 140, 48, 410, 58, shown, '', 0, true, 38, s.time, undefined, 'center'), erase(d, x + 572, 46, 130, 62, ''),
      ...['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'].map((f, i) => round(x + 62 + (i % 5) * 118, 196 + Math.floor(i / 5) * 116, r, f, may.includes(f) ? () => put(d, f, o.most) : null)),
      ...extra.map(({ words: text, press, ...e }, i) => key(x + 10 + (i % 3) * 206, 378 + Math.floor(i / 3) * 54, 198, extra.length > 3 ? 48 : 98, text, press, { size: 24, ...e })),
      key(x + PAGE.w - 178, 150, 168, 200, 'Enter', enter, { size: 30, sign: 'enter' }),
    ].filter(Boolean) as Widget[],
  }
}

export interface Number { title: string; unit?: string; places?: number; most?: number; least?: number; top?: number; negative?: boolean; keys?: Item[]; under?: string; done: (value: number) => void; shut: () => void }
// number asks for a value: the figures come in from the right, behind a fixed point (a guess: the guide does not say).
export function number(d: Desk, o: Number): Sheet {
  const places = o.places ?? 0, most = o.most ?? 5, t = d.u.typed, minus = t.keys === 'marks', read = (digits: string): number => ((minus ? -1 : 1) * Number(digits || 0)) / 10 ** places
  const shown = (digits: string): string => {
    if (!digits) return places ? `${'_'.repeat(Math.max(1, most - places))}.${'_'.repeat(places)}` : '_'.repeat(most)
    const n = digits.replace(/^0+(?=\d)/, '').padStart(places + 1, '0')
    return (minus ? '−' : '') + (places ? `${n.slice(0, -places)}.${n.slice(-places)}` : n)
  }
  const keys = [...(o.negative ? [{ words: '+/−', press: () => { t.keys = minus ? 'first' : 'marks'; t.fresh = false } }] : []), ...(o.keys ?? [])]
  return figures(d, {
    title: o.title, most, show: shown, unit: o.unit, keys, under: o.under,
    done: (digits) => {
      const value = read(digits), least = o.least ?? 0, top = o.top ?? Infinity
      if (!digits || value < least - 1e-9 || value > top + 1e-9) { t.wrong = `Invalid value.${o.top === undefined ? '' : `\nEnter ${decimals(least, places)} to ${decimals(top, places)}${o.unit ? ` ${o.unit}` : ''}.`}`; return }
      o.shut()
      o.done(value)
    },
  })
}
// digits is the text a value already set starts the keypad with.
export const digits = (value: number, places = 0): string => String(Math.round(Math.abs(value) * 10 ** places))
// clock asks for hours and minutes, and seconds where they count.
export function clock(d: Desk, o: { title: string; seconds?: boolean; day?: boolean; done: (seconds: number) => void; shut: () => void; keys?: Item[] }): Sheet {
  const most = o.seconds ? 6 : 4
  return figures(d, {
    title: o.title, most, keys: o.keys, show: (text) => { const all = text.padStart(most, '_'); return (all.match(/../g) ?? []).join(':') },
    done: (text) => {
      const all = text.padStart(most, '0'), [hours, minutes, seconds] = [all.slice(0, 2), all.slice(2, 4), all.slice(4) || '0'].map(Number)
      if (minutes > 59 || seconds > 59 || (o.day && hours > 23)) { d.u.typed.wrong = 'Invalid time.'; return }
      o.shut()
      o.done(hours * 3600 + minutes * 60 + seconds)
    },
  })
}
// date asks for a day, as the unit writes one: day, month and year.
export function date(d: Desk, o: { title: string; done: (day: { year: number; month: number; day: number }) => void; shut: () => void }): Sheet {
  return figures(d, {
    title: o.title, most: 6, under: 'MM/DD/YY', show: (text) => { const all = text.padEnd(6, '_'); return `${all.slice(0, 2)}/${all.slice(2, 4)}/${all.slice(4)}` },
    done: (text) => {
      const [month, day, year] = [text.slice(0, 2), text.slice(2, 4), text.slice(4, 6)].map(Number), long = [31, year % 4 ? 28 : 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1] ?? 0
      if (text.length < 6 || day < 1 || day > long) { d.u.typed.wrong = 'Invalid date.'; return }
      o.shut()
      o.done({ year: 2000 + year, month, day })
    },
  })
}
// coordinate asks for a latitude and a longitude together, in degrees and minutes; the letters are keys of their own.
export function coordinates(d: Desk, o: { title: string; done: (latitude: number, longitude: number) => void; shut: () => void }): Sheet {
  const t = d.u.typed, south = t.query.name === 'S', west = t.query.city !== 'E'
  return figures(d, {
    title: o.title, most: 15, show: (text) => { const a = text.padEnd(15, '_'); return `${south ? 'S' : 'N'} ${a.slice(0, 2)}°${a.slice(2, 4)}.${a.slice(4, 7)}' ${west ? 'W' : 'E'} ${a.slice(7, 10)}°${a.slice(10, 12)}.${a.slice(12, 15)}'` },
    keys: [{ words: 'N / S', press: () => { t.query.name = south ? '' : 'S' } }, { words: 'E / W', press: () => { t.query.city = west ? 'E' : '' } }],
    done: (text) => {
      const n = (from: number, to: number): number => Number(text.slice(from, to)), latitude = n(0, 2) + n(2, 7) / 60000, longitude = n(7, 10) + n(10, 15) / 60000
      if (text.length < 15 || n(2, 4) > 59 || n(10, 12) > 59 || latitude > 90 || longitude > 180) { t.wrong = 'Invalid position.'; return }
      o.shut()
      o.done(latitude * D * (south ? -1 : 1), longitude * D * (west ? -1 : 1))
    },
  })
}
