// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What every page of this unit is put together from: where a page lies between the two
// strips, its ground and its title, and the windows that come up over it - menus that
// slide in, lists to choose from, questions to confirm. All of it is laid out in the
// screen's own dots.

import { box, type Context, fall, INK, width, write } from '../paint'
import { fitted, furthest, group, key, type Layout, type List, panel, type Widget, words, zone } from '../touch'
import type { Figure } from '../units'
import { icon, mark, picture, way } from './icons'
import { type Desk, type Spot, top } from './state'
import * as units from '../units'
import { signed } from '../../garmin/path'

export const WIDE = 1182, HIGH = 524
export const PAGE = { x: 134, y: 0, w: 814, h: 485 } // between the strips
export const FULL = { x: 134, y: 0, w: 1048, h: 485 } // with the right strip covered, as the keypad does
export const HEAD = 44 // the title's height

// Sheet is what a page puts between the strips, and what it makes of the keys and the knob beside it.
export interface Sheet {
  title?: string
  sign?: string
  ground?: 'slate' | 'black' | 'none'
  picture?: (c: Context) => void // drawn first
  widgets: Widget[]
  lists?: List[]
  over?: Layout | null
  wide?: boolean // it covers the right strip
  menu?: (() => void) | null
  first?: { words: string; sign: string; press: (() => void) | null; lamp?: boolean } | null // a key in the Menu key's place
  zoom?: ((way: number) => void) | null
  turn?: (ring: 'outer' | 'inner', clicks: number) => void
  push?: () => void
  hint?: string // what the knob does, at the foot of the screen
  back?: () => void // what Back does, if not close the page
}

// slate is the pages' own ground: brushed grey, darker to its foot.
export function slate(c: Context, x: number, y: number, w: number, h: number): void {
  c.fillStyle = fall(c, y, h, '#3b414b', '#262a33')
  c.fillRect(x, y, w, h)
}
export const plain = (c: Context, x: number, y: number, w: number, h: number, colour: string = INK.black): void => { c.fillStyle = colour; c.fillRect(x, y, w, h) }
export function heading(c: Context, title: string, sign: string | undefined, x: number, w: number, y = HEAD / 2): void {
  const size = 26, wide = width(c, title, size) + (sign ? 40 : 0), from = x + (w - wide) / 2
  if (sign) picture(c, sign, from + 14, y, 28)
  write(c, title, from + (sign ? 40 : 0), y, size, INK.white)
}

// ---- parts of a page ----

export type Item = Omit<Partial<Widget>, 'press'> & { words: string; press: (() => void) | null }
// grid lays keys out in rows across a place.
export function grid(items: readonly Item[], x: number, y: number, w: number, columns: number, high: number, gap = 10): Widget[] {
  const wide = (w - gap * (columns - 1)) / columns
  return items.map((o, i) => {
    const at = [x + (i % columns) * (wide + gap), y + Math.floor(i / columns) * (high + gap)] as const
    const { words: text, press, sign, ...more } = o
    return sign ? icon(at[0], at[1], wide, high, text, sign, press, more) : key(at[0], at[1], wide, high, text, press, { size: 24, ...more })
  })
}
// setting is a key that names what it sets over what it is set to.
export const setting = (x: number, y: number, w: number, h: number, name: string, value: Figure | string, press: (() => void) | null, more: Partial<Widget> = {}): Widget => key(x, y, w, h, name, press, { value, size: 20, large: 26, ...more })
export const toggle = (x: number, y: number, w: number, h: number, name: string, lamp: boolean, press: (() => void) | null, more: Partial<Widget> = {}): Widget => key(x, y, w, h, name, press, { lamp, size: 23, ...more })
// label is a quiet name with its value after it, as an information page writes one.
export function label(x: number, y: number, name: string, value: Figure | string, wide: number, size = 22, tint: string = INK.white): Widget[] {
  return [words(x, y, name, size * 0.82, { ink: INK.label }), { ...words(x + wide, y, '', size), value, tint }]
}
export const list = (d: Desk, name: string, x: number, y: number, w: number, h: number, widgets: Widget[], high?: number): List => {
  const l: List = { name, x, y, w, h, high: high ?? Math.max(0, ...widgets.map((o) => o.y + o.h)) + 4, widgets }
  if ((d.u.touching.scroll[name] ?? 0) > furthest(l)) d.u.touching.scroll[name] = furthest(l)
  return l
}
// well is the black pane a page's text lies in.
export const well = (x: number, y: number, w: number, h: number): Widget => panel(x, y, w, h, { tint: INK.black })
// tabs are the panes' names down the sides of a page, the one that is open joined to its pane (1-12).
export function tabs(names: readonly { name: string; sign?: string; off?: boolean }[], chosen: string, set: (name: string) => void, x: number, y: number, w: number, h: number, side: 'left' | 'right' = 'left'): Widget[] {
  const high = h / names.length
  return names.map((t, i) => {
    const on = t.name === chosen
    return zone(x, y + i * high + 2, w, high - 4, {
      name: `tab ${t.name}`, words: t.name, off: t.off, press: t.off ? undefined : () => set(t.name),
      paint: (c) => {
        const from = side === 'left' && !on ? 0 : side === 'right' && on ? -8 : 0, wide = on ? w + 8 : w - 2, tall = high - 4
        box(c, from, 0, wide, tall, 7, on ? fall(c, 0, tall, '#f2f8ff', '#b9d3ee') : t.off ? '#3b444f' : fall(c, 0, tall, '#6f8bab', '#41597a'), on ? '#e6f2ff' : '#26364a', 1.4)
        const over = t.sign ? tall * 0.24 : 0, { lines: rows, size } = fitted(c, t.name, w - 14, 17, t.sign ? 1 : 3)
        if (t.sign) picture(c, t.sign, w / 2, tall * 0.34, Math.min(tall * 0.5, 36), t.off ? INK.dim : INK.white)
        rows.forEach((o, k) => write(c, o, w / 2, tall / 2 + over + (k - (rows.length - 1) / 2) * size * 1.1, size, t.off ? '#7d868f' : '#0a1420', 'center', 600))
      },
    })
  })
}
// pane is the light edge round what the open tab shows.
export const pane = (x: number, y: number, w: number, h: number): Widget => zone(x, y, w, h, { paint: (c) => box(c, 0, 0, w, h, 8, INK.black, '#b9d3ee', 5) })

// identity is a key that names a waypoint: its letters, its mark and its name beneath (3-62).
export function identity(d: Desk, x: number, y: number, w: number, h: number, p: Spot | null, press?: (() => void) | null, more: Partial<Widget> & { ink?: string; none?: string } = {}): Widget {
  const { ink, none, ...rest } = more
  return {
    ...(press === undefined ? panel(x, y, w, h, { tint: INK.black }) : key(x, y, w, h, '', press)), name: `spot ${p?.name ?? none ?? ''}`, ...rest,
    paint: (c) => {
      const size = Math.min(30, h * 0.42)
      if (!p) return write(c, none ?? '______', w / 2, h / 2, size * 0.85, press ? INK.key : INK.dim, 'center')
      write(c, p.name, 12, p.title ? h * 0.33 : h / 2, size, ink ?? (press ? INK.cyan : press === null ? INK.grey : INK.white))
      if (p.title) write(c, trimmed(p.title, (w - 20) / (size * 0.36)), 12, h * 0.74, size * 0.66, INK.white)
      mark(c, d, p, w - size * 0.8, h * 0.33, size * 0.8)
    },
  }
}
export const trimmed = (text: string, most: number): string => (text.length > most ? `${text.slice(0, Math.max(1, Math.floor(most) - 1)).trimEnd()}…` : text)
// off is how far away something lies and which way, written with an arrow from the nose.
export function off(d: Desk, x: number, y: number, distance: number, bearing: number, size = 22, apart = 118): Widget[] {
  const set = d.u.settings.units, turn = signed(bearing - d.s.flight.track)
  return [
    zone(x, y - size / 2, size, size, { paint: (c) => way(c, size / 2, size / 2, size * 1.1, turn) }),
    { ...words(x + size * 1.25, y, '', size), value: units.angle(bearing, d.s.variation, set) },
    { ...words(x + size * 1.25 + apart, y, '', size), value: units.distance(distance, set) },
  ]
}

// ---- windows ----

export const quit = (d: Desk) => (): void => { top(d.u).ask = '' }
// pop is a window in the middle of the page, with its title across the top.
export function pop(title: string, w: number, h: number, inside: (x: number, y: number, w: number, h: number) => { widgets: Widget[]; lists?: List[] }, shut?: () => void): Layout {
  const x = PAGE.x + (PAGE.w - w) / 2, y = (PAGE.h - h) / 2, head = title ? 46 : 0, body = inside(x + 12, y + head + 8, w - 24, h - head - 20)
  return {
    widgets: [
      panel(x, y, w, h, { tint: '#05070a', name: 'window', paint: (c) => { if (title) { box(c, 2, 2, w - 4, head, 5, fall(c, 0, head, '#39424e', '#0b0e13')); write(c, title, w / 2, head / 2 + 1, 25, INK.white, 'center') } } }),
      ...body.widgets,
    ],
    lists: body.lists, shut,
  }
}
// choose is a list to pick one thing from, open at the one that stands.
export function choose<T>(d: Desk, title: string, options: readonly (readonly [string, T])[], now: T | null, done: (value: T) => void, wide = 470, shut: () => void = quit(d)): Layout {
  const high = 60, gap = 6, all = options.length * (high + gap), room = Math.min(all, 6 * (high + gap) - 20), at = options.findIndex((o) => o[1] === now)
  return pop(title, wide, room + 78, (x, y, w) => {
    const keys = options.map(([name, value], i) => key(4, i * (high + gap), w - 16, high, name, () => { shut(); done(value) }, { name: `choice ${name}`, size: 25, chosen: i === at }))
    d.u.touching.scroll.choose ??= at < 0 ? 0 : Math.max(0, Math.min(all - room, at * (high + gap) - room / 2 + high / 2))
    return { widgets: [], lists: [{ name: 'choose', x, y, w, h: room, high: all, widgets: keys }] }
  }, shut)
}
// confirm is a question answered by OK; a tap beside it, or Back, leaves things as they were.
export function confirm(d: Desk, question: string, done: (() => void) | null, name = 'OK', title = ''): Layout {
  const rows = question.split('\n'), high = 150 + rows.length * 34 + (title ? 46 : 0)
  return pop(title, 620, Math.max(230, high), (x, y, w, h) => ({
    widgets: [...rows.map((r, i) => words(x + w / 2, y + 26 + i * 34, r, 25, { align: 'center' })), key(x + w / 2 - 95, y + h - 76, 190, 70, name, () => { quit(d)(); done?.() }, { size: 26 })],
  }), quit(d))
}
export const decide = (d: Desk, question: string, yes: () => void, no: () => void): Layout => pop('', 620, 250, (x, y, w, h) => ({ widgets: [...question.split('\n').map((r, i) => words(x + w / 2, y + 26 + i * 34, r, 25, { align: 'center' })), key(x + w / 2 - 200, y + h - 76, 180, 70, 'Yes', () => { quit(d)(); yes() }, { size: 26 }), key(x + w / 2 + 20, y + h - 76, 180, 70, 'No', () => { quit(d)(); no() }, { size: 26 })] }), quit(d))
export interface Part { name?: string; columns?: number; high?: number; items: Item[] }
// slide is a menu that comes up over the page (1-11): its keys in rows, those that belong together in a frame with their name. It is left open while its lamps are worked.
export function slide(d: Desk, title: string, parts: readonly Part[]): Layout {
  const x = PAGE.x + 6, w = PAGE.w - 12, head = 46, gap = 10
  let y = 8
  const inside: Widget[] = []
  for (const p of parts) {
    const columns = p.columns ?? Math.min(4, p.items.length), high = p.high ?? 78, rows = Math.ceil(p.items.length / columns), tall = rows * (high + gap) - gap
    if (p.name) {
      y += 10
      inside.push(group(8, y, w - 24, tall + 28, p.name, { size: 18 }), ...grid(p.items, 18, y + 16, w - 44, columns, high, gap))
      y += tall + 28 + 12
    } else {
      inside.push(...grid(p.items, 8, y, w - 24, columns, high, gap))
      y += tall + 12
    }
  }
  const h = Math.min(PAGE.h - 8, y + head + 8), from = PAGE.h - h
  return {
    widgets: [panel(x, from, w, h + 8, { tint: '#05070a', name: 'window', paint: (c) => { box(c, 2, 2, w - 4, head - 4, 6, fall(c, 0, head, '#39424e', '#0b0e13')); write(c, title, w / 2, head / 2, 26, INK.white, 'center') } })],
    lists: [list(d, `menu ${title}`, x, from + head, w, h - head, inside, y)], shut: quit(d),
  }
}
export const item = (text: string, press: (() => void) | null, more: Omit<Partial<Widget>, 'press'> = {}): Item => ({ words: text, press, ...more })

// spin is a value with an arrow either side of it.
export function spin(x: number, y: number, w: number, h: number, name: string, value: string, by: (way: number) => void, more: { share?: number } = {}): Widget[] {
  const side = h
  return [
    key(x, y, side, h, '', () => by(-1), { name: `${name} less`, sign: 'left' }), key(x + w - side, y, side, h, '', () => by(1), { name: `${name} more`, sign: 'right' }),
    panel(x + side + 4, y, w - side * 2 - 8, h, { tint: INK.black, paint: (c) => {
      const wide = w - side * 2 - 8
      write(c, name, wide / 2, h * 0.26, 18, INK.label, 'center')
      if (more.share !== undefined) {
        const from = wide * 0.45, run = wide * 0.48, shape = (share: number, ink: string) => { c.beginPath(); c.moveTo(from, h * 0.9); c.lineTo(from + run * share, h * 0.9); c.lineTo(from + run * share, h * (0.9 - 0.45 * share)); c.closePath(); c.fillStyle = ink; c.fill() }
        shape(1, '#3a3f46')
        shape(more.share, '#1fa9d0')
      }
      write(c, value, more.share === undefined ? wide / 2 : wide * 0.22, h * 0.68, 25, INK.cyan, 'center')
    } }),
  ]
}
