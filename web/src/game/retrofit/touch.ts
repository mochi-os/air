// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the units' touch screens are made of. A page is laid out as a list of widgets,
// which is what is drawn and what a finger lands on, so the two cannot differ. Places
// are the unit's own dots. A finger is followed from where it lands: a tap presses, a
// drag scrolls the list under it or moves what it is on, and a long press holds.

import type { Context } from '../garmin/map'
import { box, clamp, fall, INK, face, frame, lamp, put, sign, width, within, write } from './paint'
import type { Figure } from './units'

export interface Widget {
  kind: 'key' | 'words' | 'panel' | 'frame' | 'sign' | 'slider' | 'tab' | 'zone'
  x: number
  y: number
  w: number
  h: number
  name?: string // what a finger holds it by, where its words change or repeat
  words?: string // lines apart by \n
  value?: Figure | string
  sign?: string
  lamp?: boolean // a bar that shows whether it is on
  off?: boolean // it cannot be used now
  chosen?: boolean
  bright?: boolean // edged in light: what the knob works
  ink?: string
  tint?: string // the value's colour, or a panel's ground
  size?: number
  large?: number // the value's own size
  weight?: number
  align?: 'left' | 'center' | 'right'
  share?: number // a slider's
  press?: () => void
  hold?: () => void // a long press, which then is not a tap
  slide?: (share: number) => void
  move?: (x: number, y: number) => void // dots dragged over a zone
  tap?: (x: number, y: number) => void // where in a zone
  paint?: (c: Context) => void // its own drawing over its ground, from its corner
}
// List is a part of a page that scrolls: its widgets are laid out from its own corner.
export interface List { name: string; x: number; y: number; w: number; h: number; high: number; widgets: Widget[] }
export interface Layout {
  widgets: Widget[]
  lists?: List[]
  over?: Layout | null // a window over it, which alone answers
  shut?: () => void // what a tap beside a window does
  clear?: boolean // the window leaves what is under it bright
}

export const key = (x: number, y: number, w: number, h: number, words: string, press?: (() => void) | null, more: Partial<Widget> = {}): Widget => ({ kind: 'key', x, y, w, h, words, press: press ?? undefined, off: press === null, ...more })
export const words = (x: number, y: number, text: string, size = 18, more: Partial<Widget> = {}): Widget => ({ kind: 'words', x, y, w: 0, h: 0, words: text, size, ...more })
export const panel = (x: number, y: number, w: number, h: number, more: Partial<Widget> = {}): Widget => ({ kind: 'panel', x, y, w, h, ...more })
export const group = (x: number, y: number, w: number, h: number, name = '', more: Partial<Widget> = {}): Widget => ({ kind: 'frame', x, y, w, h, words: name, ...more })
export const zone = (x: number, y: number, w: number, h: number, more: Partial<Widget> = {}): Widget => ({ kind: 'zone', x, y, w, h, ...more })
export const named = (w: Widget): string => w.name ?? `${w.kind} ${w.words ?? ''} ${w.sign ?? ''} ${Math.round(w.x)} ${Math.round(w.y)}`

// ---- drawing ----

// fitted is a widget's words cut to its width: broken where they will not go in one line, then made smaller.
export function fitted(c: Context, text: string, wide: number, size: number, most: number): { lines: string[]; size: number } {
  for (let s = size; ; s -= 1) {
    const out: string[] = []
    for (const part of text.split('\n')) {
      let now = ''
      for (const word of part.split(' ')) {
        const next = now ? `${now} ${word}` : word
        if (now && width(c, next, s) > wide) { out.push(now); now = word } else now = next
      }
      out.push(now)
    }
    if (s <= size * 0.55 || (out.length <= most && out.every((l) => width(c, l, s) <= wide))) return { lines: out, size: s }
  }
}
function labels(c: Context, w: Widget): void { // a key's sign, words and value, one under another in what room it has
  const size = w.size ?? 18, ink = w.off ? INK.dim : (w.ink ?? INK.key), large = w.large ?? size * 1.1, left = w.align === 'left', foot = w.lamp === undefined ? 0 : 10
  const both = w.sign !== undefined && (w.words !== undefined && w.words !== '' || w.value !== undefined), high = w.sign === undefined ? 0 : both ? Math.min((w.h - foot) * 0.52, w.w * 0.6) : Math.min(w.h, w.w) * 0.62
  const text = w.words ? fitted(c, w.words, w.w - 12, size, Math.max(1, Math.floor((w.h - foot - high - (w.value === undefined ? 0 : large * 1.2)) / (size * 1.05)))) : { lines: [], size }
  const row = text.size * 1.12, all = high + text.lines.length * row + (w.value === undefined ? 0 : large * 1.2)
  let y = w.y + (w.h - foot - all) / 2
  if (w.sign !== undefined) { sign(c, w.sign, w.x + w.w / 2, y + high / 2, high * 0.92, w.off ? INK.dim : ink); y += high }
  const x = left ? w.x + 9 : w.x + w.w / 2, how = left ? 'left' : 'center'
  for (const l of text.lines) { write(c, l, x, y + row / 2, text.size, ink, how, w.weight ?? 500); y += row }
  if (w.value !== undefined) {
    const value: Figure = typeof w.value === 'string' ? { text: w.value, unit: '' } : w.value, one = fitted(c, value.text, w.w - 12, large, 1), tint = w.off ? '#2f6a69' : (w.tint ?? INK.cyan)
    if (value.unit || one.lines.length < 2) put(c, value, x, y + large * 0.6, one.lines.length < 2 ? one.size : large * 0.7, tint, how)
    else one.lines.forEach((l, i) => write(c, l, x, y + (i + 0.5) * one.size, one.size, tint, how))
  }
}
export function paint(c: Context, w: Widget, pressed: boolean): void {
  const { x, y, h } = w
  switch (w.kind) {
    case 'words':
      (w.words ?? '').split('\n').forEach((t, i) => write(c, t, x, y + i * (w.size ?? 18) * 1.25, w.size ?? 18, w.off ? INK.dim : (w.ink ?? INK.white), w.align ?? 'left', w.weight ?? 500))
      if (w.value !== undefined) put(c, typeof w.value === 'string' ? { text: w.value, unit: '' } : w.value, x, y, w.size ?? 18, w.tint ?? INK.white, w.align ?? 'left')
      break
    case 'panel': box(c, x, y, w.w, h, 6, w.tint ?? INK.panel, w.bright ? INK.cyan : INK.edge, w.bright ? 2 : 1.4); break
    case 'frame': frame(c, x, y, w.w, h, w.words ?? '', w.size ?? 14); break
    case 'sign': sign(c, w.sign ?? '', x, y, w.size ?? 24, w.off ? INK.dim : (w.ink ?? INK.white)); break
    case 'slider': {
      const share = clamp(w.share ?? 0, 0, 1)
      box(c, x, y + h * 0.36, w.w, h * 0.28, 4, '#11161b', INK.edge, 1.2)
      if (share > 0) box(c, x + 2, y + h * 0.36 + 2, (w.w - 4) * share, h * 0.28 - 4, 3, w.off ? '#33383d' : fall(c, y + h * 0.36, h * 0.28, '#6fe0f2', '#0f6f9c'))
      face(c, x + (w.w - h * 0.6) * share, y, h * 0.6, h, { pressed, off: w.off })
      break
    }
    case 'tab':
      box(c, x, y, w.w, h, 6, w.chosen ? fall(c, y, h, '#3a4a5c', '#10161d') : '#0a0d11', w.bright ? INK.cyan : INK.edge, 1.4)
      labels(c, { ...w, ink: w.chosen ? INK.white : INK.grey })
      break
    case 'key':
      face(c, x, y, w.w, h, { pressed: pressed && !w.off, chosen: w.chosen && !w.off, off: w.off, bright: w.bright && !w.off })
      labels(c, w.chosen || pressed ? { ...w, ink: w.off ? INK.dim : INK.white } : w)
      if (w.lamp !== undefined) lamp(c, x + w.w / 2, y + h - 11, Math.min(70, w.w * 0.5), w.lamp, w.off)
      break
    case 'zone': break
  }
  if (w.paint) {
    c.save()
    c.translate(x, y)
    w.paint(c)
    c.restore()
  }
}
export const furthest = (l: List): number => Math.max(0, l.high - l.h)
export const scrolled = (t: Touching, l: List): number => clamp(t.scroll[l.name] ?? 0, 0, furthest(l))
// draw is a page from its corner. A window over it dims what lies beneath.
export function draw(c: Context, l: Layout, t: Touching, wide: number, high: number): void {
  const held = (w: Widget, list: string) => t.finger !== null && !t.finger.dragged && t.finger.list === list && t.finger.name === named(w)
  for (const w of l.widgets) paint(c, w, held(w, ''))
  for (const s of l.lists ?? []) {
    const at = scrolled(t, s)
    within(c, s.x, s.y, s.w, s.h, () => {
      c.translate(s.x, s.y - at)
      for (const w of s.widgets) if (w.y + Math.max(w.h, 40) > at - 20 && w.y < at + s.h + 20) paint(c, w, held(w, s.name))
    })
    if (furthest(s) > 0) {
      const run = s.h - 8
      box(c, s.x + s.w - 5, s.y + 4, 4, run, 2, '#1c2127')
      box(c, s.x + s.w - 5, s.y + 4 + (run * at) / s.high, 4, (run * s.h) / s.high, 2, '#8d9aa8')
    }
  }
  if (!l.over) return
  if (!l.over.clear) {
    c.fillStyle = 'rgba(0,0,0,0.6)'
    c.fillRect(0, 0, wide, high)
  }
  draw(c, l.over, t, wide, high)
}

// ---- touching ----

export interface Finger { name: string; list: string; x: number; y: number; from: { x: number; y: number }; since: number; dragged: boolean; held: boolean }
export interface Touching { finger: Finger | null; scroll: Record<string, number> }
export const touching = (): Touching => ({ finger: null, scroll: {} })
const SLOP = 9 // dots a finger may slip and still be tapping
export const HOLD = 0.5 // s

export const top = (l: Layout): Layout => (l.over ? top(l.over) : l)
const has = (w: { x: number; y: number; w: number; h: number }, x: number, y: number) => x >= w.x && x <= w.x + w.w && y >= w.y && y <= w.y + w.h
const answers = (w: Widget) => !w.off && !!(w.press || w.hold || w.slide || w.move || w.tap)
interface Hit { widget: Widget | null; list: List | null; x: number; y: number } // x and y within the widget
export function find(l: Layout, t: Touching, x: number, y: number): Hit {
  const front = top(l), list = [...(front.lists ?? [])].reverse().find((s) => has(s, x, y)) ?? null
  const u = list ? x - list.x : x, v = list ? y - list.y + scrolled(t, list) : y
  const widget = [...(list ? list.widgets : front.widgets)].reverse().find((w) => answers(w) && has(w, u, v)) ?? null
  return { widget, list, x: widget ? u - widget.x : u, y: widget ? v - widget.y : v }
}
// again is the thing a finger is on as the page stands now: it may outlast a frame, or what it pressed may have gone.
function again(l: Layout, f: Finger): { widget: Widget | null; list: List | null } {
  const front = top(l), list = (front.lists ?? []).find((s) => s.name === f.list) ?? null
  return { widget: (list ? list.widgets : f.list ? [] : front.widgets).find((w) => named(w) === f.name) ?? null, list }
}
const slid = (w: Widget, x: number) => clamp((x - w.x - w.h * 0.3) / Math.max(1, w.w - w.h * 0.6), 0, 1)

// touch is what a finger does on a page. layout answers the page as it stands, since each step may change it.
export function touch(t: Touching, layout: () => Layout, x: number, y: number, phase: 'down' | 'move' | 'up' | 'wheel', way: number, now: number): void {
  if (phase === 'wheel') {
    const list = find(layout(), t, x, y).list
    if (list) t.scroll[list.name] = clamp(scrolled(t, list) + way * 40, 0, furthest(list))
    return
  }
  if (phase === 'down') {
    const l = layout(), hit = find(l, t, x, y), front = top(l)
    t.finger = { name: hit.widget ? named(hit.widget) : '', list: hit.list?.name ?? '', x, y, from: { x, y }, since: now, dragged: false, held: false }
    if (hit.widget?.slide) hit.widget.slide(slid(hit.widget, hit.x + hit.widget.x))
    else if (!hit.widget && !hit.list && front !== l && front.shut && !front.widgets.some((w) => (w.kind === 'panel' || w.kind === 'key') && has(w, x, y))) {
      t.finger = null
      front.shut()
    }
    return
  }
  const f = t.finger
  if (!f) return
  const { widget, list } = again(layout(), f)
  if (phase === 'move') {
    const dx = x - f.x, dy = y - f.y
    if (!f.dragged && Math.hypot(x - f.from.x, y - f.from.y) < SLOP) return
    if (widget?.slide) widget.slide(slid(widget, x - (list?.x ?? 0)))
    else if (widget?.move) widget.move(dx, dy)
    else if (list) t.scroll[list.name] = clamp(scrolled(t, list) - dy, 0, furthest(list))
    f.dragged = true
    f.x = x
    f.y = y
    return
  }
  t.finger = null
  if (f.dragged || f.held || !widget || widget.off || widget.slide) return
  const u = f.from.x - (list?.x ?? 0) - widget.x, v = f.from.y - (list ? list.y - scrolled(t, list) : 0) - widget.y
  if (widget.tap) widget.tap(u, v)
  else widget.press?.()
}
// holding is called each frame: a finger kept still long enough on what has a long press.
export function holding(t: Touching, layout: () => Layout, now: number): void {
  const f = t.finger
  if (!f || f.dragged || f.held || now - f.since < HOLD) return
  const { widget } = again(layout(), f)
  if (!widget?.hold || widget.off) return
  f.held = true
  widget.hold()
}
