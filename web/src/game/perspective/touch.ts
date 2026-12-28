// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a touch controller's screens are made of. A screen is laid out as a
// list of widgets, which is what is drawn and what a finger lands on, so the
// two cannot differ. Places are the controller's own dots, 800 by 480: the
// screen to 616, the button bar to 708 and the label bar beyond (figure 1-7
// of the pilot's guide, 190-02955-03 Rev A).

import type { Context } from '../garmin/map'
import { box, clamp, D, fall, INK, line, shape, width, within, write } from './paint'

export const WIDE = 800, HIGH = 480, SCREEN = 616, BAR = 708

export interface Widget {
  kind: 'key' | 'round' | 'tab' | 'words' | 'panel' | 'slider' | 'pad' | 'mark' | 'path'
  x: number
  y: number
  w: number
  h: number
  words?: string // lines apart by \n
  value?: string
  under?: string // small, below the value
  lamp?: boolean
  off?: boolean
  chosen?: boolean
  bright?: boolean // edged in light: the thing to press
  icon?: string
  ink?: string
  tint?: string // the value's
  stands?: boolean // a slider that runs up and down
  size?: number
  large?: number // the value's own size
  points?: readonly (readonly [number, number])[] // a path's corners from its place, an arrow at the last
  align?: 'left' | 'center' | 'right'
  share?: number
  press?: () => void
  slide?: (share: number) => void
  move?: (x: number, y: number) => void // dots moved over a pad
}
// List is a part of a screen that scrolls: its widgets are laid out from its own corner.
export interface List { name: string; x: number; y: number; w: number; h: number; high: number; widgets: Widget[] }
export interface Layout {
  title: string
  widgets: Widget[]
  list?: List
  enter?: { words: string; press: (() => void) | null } // the button bar's last
  cancel?: boolean // the first button says so, for a value being entered
  over?: Layout // a window over it
}

export const key = (x: number, y: number, w: number, h: number, words: string, press?: (() => void) | null, more: Partial<Widget> = {}): Widget => ({ kind: 'key', x, y, w, h, words, press: press ?? undefined, off: press === null, ...more })
export const words = (x: number, y: number, words_: string, size = 18, more: Partial<Widget> = {}): Widget => ({ kind: 'words', x, y, w: 0, h: 0, words: words_, size, ...more })
export const panel = (x: number, y: number, w: number, h: number, more: Partial<Widget> = {}): Widget => ({ kind: 'panel', x, y, w, h, ...more })
export const slider = (x: number, y: number, w: number, h: number, share: number, slide: (share: number) => void, more: Partial<Widget> = {}): Widget => ({ kind: 'slider', x, y, w, h, share, slide, ...more })
export const named = (w: Widget): string => `${w.kind} ${w.words ?? ''} ${w.icon ?? ''} ${Math.round(w.x)} ${Math.round(w.y)}`

// ---- drawing ----

const EDGE = '#6a7a80', DARK = '#15191b', TOP = '#33434b', LIT = '#1aa6cc', DEEP = '#0c6c8c'
function backing(c: Context, w: number, h: number): void {
  c.fillStyle = '#1c2022'
  c.fillRect(0, 0, w, h)
  c.fillStyle = '#23282a'
  for (let y = 0; y < h; y += 8) c.fillRect(0, y, w, 3)
  c.fillStyle = 'rgba(16,19,20,0.8)'
  for (let x = 0; x < w; x += 8) c.fillRect(x, 0, 2, h)
}
function title(c: Context, words_: string): void {
  const w = Math.max(240, width(c, words_, 20) + 90), x = SCREEN / 2 - w / 2
  shape(c, [[x, -1], [x + w, -1], [x + w - 22, 27], [x + 22, 27]], fall(c, 0, 27, '#0d3a55', '#141c21'), '#58707b', 1.2)
  write(c, words_, SCREEN / 2, 13, 20, INK.white, 'center')
}
// fitted is a widget's words cut to its width: broken where they will not go in one line, then made smaller.
function fitted(c: Context, text: string, wide: number, size: number, most: number): { lines: string[]; size: number } {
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
    if (s <= 11 || (out.length <= most && out.every((l) => width(c, l, s) <= wide))) return { lines: out, size: s }
  }
}
export function paint(c: Context, w: Widget, pressed: boolean): void {
  const { x, y, h } = w, ink = w.off ? INK.dim : (w.ink ?? INK.white), tint = w.off ? '#2f6a69' : (w.tint ?? INK.cyan)
  if (w.kind === 'words') {
    (w.words ?? '').split('\n').forEach((t, i) => write(c, t, x, y + i * (w.size ?? 18) * 1.25, w.size ?? 18, ink, w.align ?? 'left'))
    return
  }
  if (w.kind === 'panel') { box(c, x, y, w.w, h, 5, w.tint ?? '#1b2022', w.bright ? '#8fc4e4' : EDGE, w.bright ? 2 : 1.2); return }
  if (w.kind === 'path') {
    const p = (w.points ?? []).map(([a, b]) => [x + a, y + b] as const), [a, b] = p[p.length - 1]
    line(c, p, ink, 3)
    shape(c, [[a + 7, b], [a - 3, b - 6], [a - 3, b + 6]], ink)
    return
  }
  if (w.kind === 'mark') { icon(c, w.icon ?? '', x, y, w.size ?? 24, ink); return }
  if (w.kind === 'pad') {
    box(c, x, y, w.w, h, 10, '#191e20', '#8fa3ab', 1.4)
    within(c, x + 2, y + 2, w.w - 4, h - 4, () => { for (let i = x + 24; i < x + w.w; i += 24) line(c, [[i, y], [i, y + h]], '#272e31', 1); for (let i = y + 24; i < y + h; i += 24) line(c, [[x, i], [x + w.w, i]], '#272e31', 1) })
    write(c, w.words ?? '', x + w.w / 2, y + h * 0.3, 20, '#6f7a7e', 'center')
    return
  }
  if (w.kind === 'slider') {
    const share = clamp(w.share ?? 0, 0, 1)
    box(c, x, y, w.w, h, 3, fall(c, y, h, '#262d31', DARK), pressed ? INK.cyan : EDGE, 1.2)
    if (w.stands) {
      const right = x + w.w - 7, left = x + 7, head = y + 7, base = y + h - 7, level = base - (base - head) * share, edge = right - (right - left) * share
      shape(c, [[left, head], [right, head], [right, base]], '#4b5558')
      if (share > 0) shape(c, [[edge, level], [right, level], [right, base]], fall(c, head, h, '#5be0f2', '#0c5b76'))
      write(c, `${Math.round(share * 100)}%`, x + 8, base - 8, 17, INK.cyan)
      return
    }
    const a = x + 7, b = x + w.w - 7, top = y + 7, foot = y + h - 7, at = (s: number) => foot - (foot - top) * s
    shape(c, [[a, foot], [b, foot], [b, top]], '#4b5558')
    if (share > 0) { const g = c.createLinearGradient(a, 0, b, 0); g.addColorStop(0, '#0c5b76'); g.addColorStop(1, '#5be0f2'); shape(c, [[a, foot], [a + (b - a) * share, foot], [a + (b - a) * share, at(share)]], w.off ? '#4b5558' : g) }
    write(c, w.value ?? `${Math.round(share * 100)}%`, x + 9, y + 15, 14, w.off ? INK.dim : INK.cyan)
    return
  }
  const blue = pressed && !w.off
  if (w.kind === 'round') {
    const r = h / 2
    c.beginPath(); c.arc(x + r, y + r, r, 0, 7)
    c.fillStyle = blue ? LIT : fall(c, y, h, '#3a4246', '#0f1213'); c.fill()
    c.strokeStyle = w.off ? '#565f63' : '#c8d2d5'; c.lineWidth = 2; c.stroke()
    write(c, w.words ?? '', x + r, y + r, h * 0.5, ink, 'center')
    return
  }
  if (w.kind === 'tab') {
    box(c, x, y, w.w, h, 4, w.off ? '#33383a' : blue ? LIT : w.chosen ? '#dff0fb' : fall(c, y, h, '#8db4dc', '#5a83b0'), '#2b3a44', 1)
    const t = fitted(c, w.words ?? '', w.w - 6, 17, 3)
    t.lines.forEach((l, i) => write(c, l, x + w.w / 2, y + h / 2 + (i - (t.lines.length - 1) / 2) * t.size * 1.15, t.size, w.off ? '#5e6669' : '#10181c', 'center', 600))
    return
  }
  box(c, x, y, w.w, h, 4, blue || w.chosen ? fall(c, y, h, LIT, DEEP) : fall(c, y, h, TOP, DARK), w.bright && !w.off ? INK.cyan : EDGE, w.bright ? 2.4 : 1.4)
  if (!w.off && !blue && !w.chosen) box(c, x + 2, y + 2, w.w - 4, 7, 2, 'rgba(70,120,146,0.35)')
  const foot = w.lamp === undefined ? 0 : 11, top = w.icon ? Math.min(h * 0.56, 58) : 0
  if (w.icon) icon(c, w.icon, x + w.w / 2, w.words || w.value !== undefined ? y + top / 2 + 5 : y + h / 2, Math.min(top * 0.86, w.w * 0.5), ink)
  const size = w.size ?? 18, dark = w.chosen && !w.off ? '#06161c' : ink, left = w.align === 'left'
  const t = fitted(c, w.words ?? '', w.w - (left ? 16 : 8), size, w.value !== undefined ? 2 : 4), big = w.large ?? size * 1.12, value = w.value === undefined ? null : fitted(c, w.value, w.w - (left ? 16 : 8), big, 2)
  const step = t.size * 1.16, all = (t.lines[0] ? t.lines.length * step : 0) + (value ? value.lines.length * value.size * 1.2 : 0) + (w.under ? 15 : 0)
  let at = y + top + (h - top - foot - all) / 2
  const from = left ? x + 9 : x + w.w / 2, how = left ? 'left' : 'center'
  if (t.lines[0]) for (const l of t.lines) { write(c, l, from, at + step / 2, t.size, dark, how); at += step }
  if (value) for (const l of value.lines) { write(c, l, from, at + value.size * 0.6, value.size, w.chosen && !w.off ? '#06161c' : tint, how); at += value.size * 1.2 }
  if (w.under) write(c, w.under, from, at + 8, 13, dark, how)
  if (w.lamp !== undefined) box(c, x + w.w / 2 - Math.min(26, w.w * 0.3), y + h - 11, Math.min(52, w.w * 0.6), 5, 2, w.lamp && !w.off ? INK.bright : '#6d7376')
}

const GLYPHS: Record<string, (c: Context, r: number, ink: string) => void> = {
  home: (c, r) => { shape(c, [[0, -r], [r, 0], [-r, 0]], INK.cyan); c.fillStyle = INK.cyan; c.fillRect(-r * 0.68, 0, r * 1.36, r * 0.85); c.fillStyle = '#12313d'; c.fillRect(-r * 0.2, r * 0.25, r * 0.4, r * 0.6) },
  back: (c, r) => { c.beginPath(); c.arc(0, r * 0.3, r * 0.62, -Math.PI / 2, Math.PI / 2); c.strokeStyle = INK.cyan; c.lineWidth = r * 0.34; c.stroke(); line(c, [[0, -r * 0.32], [-r * 0.4, -r * 0.32]], INK.cyan, r * 0.34); shape(c, [[-r, -r * 0.32], [-r * 0.3, -r * 0.85], [-r * 0.3, r * 0.2]], INK.cyan) },
  cancel: (c, r) => { line(c, [[-r * 0.6, -r * 0.6], [r * 0.6, r * 0.6]], INK.cyan, r * 0.32); line(c, [[r * 0.6, -r * 0.6], [-r * 0.6, r * 0.6]], INK.cyan, r * 0.32) },
  message: (c, r) => { box(c, -r, -r, 2 * r, 2 * r, 3, '#dfeef2'); box(c, -r * 0.8, -r * 0.8, 1.6 * r, 1.6 * r, 2, '#0f6f8f'); write(c, 'M', 0, 0, r * 1.5, INK.white, 'center', 700) },
  full: (c, r) => { for (const [a, b] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) { line(c, [[a * r * 0.3, b * r * 0.3], [a * r * 0.85, b * r * 0.85]], INK.cyan, r * 0.18); shape(c, [[a * r, b * r], [a * r, b * r * 0.5], [a * r * 0.5, b * r]], INK.cyan) } },
  half: (c, r) => { for (const [a, b] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) { line(c, [[a * r * 0.5, b * r * 0.5], [a * r, b * r]], INK.cyan, r * 0.18); shape(c, [[a * r * 0.22, b * r * 0.22], [a * r * 0.22, b * r * 0.7], [a * r * 0.7, b * r * 0.22]], INK.cyan) } },
  up: (c, r, ink) => shape(c, [[0, -r * 0.7], [r, r * 0.6], [-r, r * 0.6]], ink === INK.dim ? ink : INK.cyan),
  down: (c, r, ink) => shape(c, [[0, r * 0.7], [r, -r * 0.6], [-r, -r * 0.6]], ink === INK.dim ? ink : INK.cyan),
  enter: (c, r, ink) => { const k = ink === INK.dim ? ink : INK.cyan; line(c, [[r, -r * 0.6], [r, r * 0.2], [-r * 0.4, r * 0.2]], k, r * 0.26); shape(c, [[-r, r * 0.2], [-r * 0.3, -r * 0.3], [-r * 0.3, r * 0.7]], k) },
  direct: (c, r, ink) => { write(c, 'D', -r * 0.1, 0, r * 1.7, ink, 'center', 700); line(c, [[-r * 1.2, 0], [r * 1.1, 0]], ink, r * 0.2); shape(c, [[r * 1.6, 0], [r * 0.95, -r * 0.45], [r * 0.95, r * 0.45]], ink) },
  find: (c, r) => { c.beginPath(); c.arc(-r * 0.15, -r * 0.15, r * 0.6, 0, 7); c.strokeStyle = INK.cyan; c.lineWidth = r * 0.22; c.stroke(); line(c, [[r * 0.3, r * 0.3], [r * 0.95, r * 0.95]], INK.white, r * 0.3) },
  erase: (c, r, ink) => { line(c, [[r, 0], [-r * 0.4, 0]], ink, r * 0.3); shape(c, [[-r, 0], [-r * 0.3, -r * 0.55], [-r * 0.3, r * 0.55]], ink) },
  play: (c, r) => shape(c, [[-r * 0.6, -r * 0.8], [r * 0.8, 0], [-r * 0.6, r * 0.8]], INK.cyan),
  swap: (c, r, ink) => { line(c, [[0, -r * 0.5], [0, r * 0.5]], ink, r * 0.22); shape(c, [[0, -r], [r * 0.5, -r * 0.35], [-r * 0.5, -r * 0.35]], ink); shape(c, [[0, r], [r * 0.5, r * 0.35], [-r * 0.5, r * 0.35]], ink) },
  speech: (c, r, ink) => { shape(c, [[0, -r * 0.8], [r * 0.9, r * 0.75], [-r * 0.9, r * 0.75]], ink === INK.white ? INK.bright : ink); write(c, '!', 0, r * 0.18, r * 1.1, INK.black, 'center', 700) },
  microphone: (c, r, ink) => { const k = ink === INK.dim ? '#9aa4a8' : '#d6dee1'; box(c, -r * 0.36, -r * 0.95, r * 0.72, r * 1.15, r * 0.34, k); for (let i = 0; i < 4; i++) line(c, [[-r * 0.3, (i * 0.22 - 0.7) * r], [r * 0.3, (i * 0.22 - 0.7) * r]], '#3a4347', r * 0.05); c.beginPath(); c.arc(0, -r * 0.1, r * 0.56, 0, Math.PI); c.strokeStyle = k; c.lineWidth = r * 0.12; c.stroke(); line(c, [[0, r * 0.45], [0, r * 0.85]], k, r * 0.14); line(c, [[-r * 0.4, r * 0.88], [r * 0.4, r * 0.88]], k, r * 0.14) },
  map: (c, r) => { shape(c, [[-r, -r * 0.7], [-r * 0.33, -r], [r * 0.33, -r * 0.7], [r, -r], [r, r * 0.7], [r * 0.33, r], [-r * 0.33, r * 0.7], [-r, r]], '#7fae6b', '#d7e3da'); shape(c, [[-r * 0.1, -r * 0.84], [r * 0.33, -r * 0.7], [r, -r], [r, r * 0.1], [r * 0.2, r * 0.3]], '#4b83d3'); line(c, [[-r * 0.8, r * 0.6], [-r * 0.2, 0], [r * 0.7, -r * 0.3]], '#f4e9a0', r * 0.14) },
  traffic: (c, r) => { shape(c, [[-r * 0.4, -r * 0.8], [r * 0.05, -r * 0.3], [-r * 0.4, r * 0.2], [-r * 0.85, -r * 0.3]], INK.white); shape(c, [[r * 0.5, 0], [r * 0.95, r * 0.45], [r * 0.5, r * 0.9], [r * 0.05, r * 0.45]], null, INK.white, r * 0.14); write(c, '-20', r * 0.35, -r * 0.55, r * 0.55, INK.white) },
  weather: (c, r) => { c.fillStyle = '#c8d6da'; for (const [x, y, s] of [[-0.4, 0, 0.45], [0.1, -0.25, 0.55], [0.5, 0.05, 0.4]]) { c.beginPath(); c.arc(x * r, y * r, s * r, 0, 7); c.fill() } shape(c, [[r * 0.1, r * 0.2], [-r * 0.25, r * 0.7], [0, r * 0.65], [-r * 0.15, r * 1.05], [r * 0.4, r * 0.5], [r * 0.12, r * 0.55]], INK.yellow) },
  terrain: (c, r) => { shape(c, [[-r, r * 0.8], [-r * 0.3, -r * 0.3], [r * 0.05, r * 0.2], [r * 0.4, -r * 0.8], [r, r * 0.8]], '#c4572c'); shape(c, [[r * 0.4, -r * 0.8], [r * 0.66, -r * 0.1], [r * 0.4, 0], [r * 0.16, -r * 0.2]], INK.yellow) },
  plan: (c, r) => { line(c, [[-r * 0.9, r * 0.7], [-r * 0.2, -r * 0.5], [r * 0.4, r * 0.1], [r * 0.9, -r * 0.7]], INK.magenta, r * 0.16); for (const [x, y] of [[-0.9, 0.7], [-0.2, -0.5], [0.4, 0.1], [0.9, -0.7]]) { c.fillStyle = INK.white; c.beginPath(); c.arc(x * r, y * r, r * 0.17, 0, 7); c.fill() } },
  times: (c, r) => { for (let i = 0; i < 3; i++) line(c, [[-r, (i - 1) * r * 0.5], [r * 0.1, (i - 1) * r * 0.5]], INK.magenta, r * 0.14); c.beginPath(); c.arc(r * 0.6, 0, r * 0.42, 0, 7); c.strokeStyle = INK.white; c.lineWidth = r * 0.12; c.stroke(); line(c, [[r * 0.6, -r * 0.25], [r * 0.6, 0], [r * 0.8, r * 0.1]], INK.white, r * 0.12) },
  procedure: (c, r) => { line(c, [[-r * 0.9, -r * 0.7], [-r * 0.2, -r * 0.7], [r * 0.5, r * 0.4]], INK.magenta, r * 0.16); shape(c, [[r * 0.25, r * 0.3], [r * 0.6, r * 0.15], [r, r * 0.9], [r * 0.7, r]], '#cfd8da') },
  chart: (c, r, ink) => { box(c, -r * 0.7, -r, r * 1.4, 2 * r, 2, null, ink, r * 0.12); for (let i = 0; i < 4; i++) line(c, [[-r * 0.4, (i - 1.5) * r * 0.4], [r * 0.4, (i - 1.5) * r * 0.4]], ink, r * 0.1) },
  systems: (c, r) => { gear(c, -r * 0.35, -r * 0.2, r * 0.5); box(c, r * 0.1, 0, r * 0.85, r * 0.7, 2, '#4b83d3', INK.white); write(c, '+ -', r * 0.52, r * 0.35, r * 0.5, INK.white, 'center') },
  checklist: (c, r) => { box(c, -r * 0.75, -r * 0.8, r * 1.5, r * 1.8, 3, '#e6ecec', '#8a5a2a', 2); c.fillStyle = '#8f9396'; c.fillRect(-r * 0.3, -r, r * 0.6, r * 0.3); for (let i = 0; i < 3; i++) { line(c, [[-r * 0.5, (i - 0.6) * r * 0.5], [-r * 0.36, (i - 0.4) * r * 0.5], [-r * 0.12, (i - 0.9) * r * 0.5]], '#2f8f3a', r * 0.12); line(c, [[0, (i - 0.6) * r * 0.5], [r * 0.5, (i - 0.6) * r * 0.5]], '#33393b', r * 0.1) } },
  services: (c, r) => { for (const s of [0.35, 0.65, 0.95]) { c.beginPath(); c.arc(-r * 0.3, r * 0.4, s * r, -Math.PI * 0.42, -0.1); c.strokeStyle = INK.cyan; c.lineWidth = r * 0.14; c.stroke() } write(c, '♪', r * 0.62, r * 0.35, r * 1.1, INK.cyan, 'center') },
  tools: (c, r) => { gear(c, r * 0.3, r * 0.25, r * 0.55); line(c, [[-r * 0.8, r * 0.8], [r * 0.1, -r * 0.6]], '#e8a33a', r * 0.24) },
  performance: (c, r) => { line(c, [[-r, r * 0.7], [-r * 0.6, r * 0.7], [-r * 0.2, -r * 0.5], [r * 0.4, -r * 0.5], [r, r * 0.7]], INK.white, r * 0.12); shape(c, [[r * 0.1, -r * 0.9], [r * 0.5, -r * 0.5], [r * 0.1, -r * 0.1]], INK.magenta) },
  waypoint: (c, r) => { shape(c, [[-r * 0.65, -r * 0.3], [-r * 0.35, 0], [-r * 0.65, r * 0.3], [-r * 0.95, 0]], INK.magenta); shape(c, [0, 1, 2, 3, 4, 5].map((k) => [r * 0.3 * Math.cos(k * 60 * D), r * 0.3 * Math.sin(k * 60 * D)] as const), '#4b83d3'); shape(c, [[r * 0.68, -r * 0.3], [r, r * 0.27], [r * 0.36, r * 0.27]], INK.cyan) },
  nearest: (c, r) => { line(c, [[-r * 0.8, r * 0.6], [r * 0.3, -r * 0.3]], INK.magenta, r * 0.12); shape(c, [[-r * 0.8, r * 0.25], [-r * 0.45, r * 0.6], [-r * 0.8, r * 0.95], [-r * 1.15, r * 0.6]], INK.magenta); plane(c, r * 0.45, -r * 0.4, r * 0.6, 50 * D) },
  bugs: (c, r) => { box(c, -r * 0.5, -r, r, 2 * r, 2, '#2c3236', INK.white); for (const [y, k] of [[-0.6, INK.green], [0, INK.cyan], [0.6, INK.cyan]] as const) shape(c, [[-r * 0.3, y * r], [r * 0.1, y * r - r * 0.24], [r * 0.4, y * r - r * 0.24], [r * 0.4, y * r + r * 0.24], [r * 0.1, y * r + r * 0.24]], k) },
  timer: (c, r) => { c.beginPath(); c.arc(0, r * 0.12, r * 0.8, 0, 7); c.fillStyle = INK.white; c.fill(); c.strokeStyle = '#e8a33a'; c.lineWidth = r * 0.16; c.stroke(); line(c, [[0, -r * 0.4], [0, r * 0.12], [r * 0.35, r * 0.3]], INK.black, r * 0.12) },
  minimums: (c, r) => { box(c, -r * 0.7, -r, r * 1.4, 2 * r, 2, '#cfd8da'); line(c, [[-r * 0.5, -r * 0.6], [r * 0.4, r * 0.5]], '#33393b', r * 0.12); line(c, [[-r * 0.5, r * 0.5], [r * 0.5, r * 0.5]], '#c4572c', r * 0.16) },
  rose: (c, r) => { c.beginPath(); c.arc(0, 0, r * 0.85, 0, 7); c.strokeStyle = INK.white; c.lineWidth = r * 0.12; c.stroke(); plane(c, 0, 0, r * 0.5, 0) },
  sensors: (c, r) => { plane(c, -r * 0.2, -r * 0.1, r * 0.8, 90 * D); c.beginPath(); c.arc(r * 0.6, r * 0.5, r * 0.36, 0, 7); c.fillStyle = '#4b83d3'; c.fill() },
  display: (c, r) => { c.fillStyle = '#3f7fc6'; c.fillRect(-r, -r * 0.75, 2 * r, r * 0.75); c.fillStyle = '#9a5a2c'; c.fillRect(-r, 0, 2 * r, r * 0.75); line(c, [[-r * 0.5, 0], [-r * 0.15, 0], [0, r * 0.18], [r * 0.15, 0], [r * 0.5, 0]], INK.yellow, r * 0.12); gear(c, r * 0.6, r * 0.5, r * 0.4) },
  mapped: (c, r) => { GLYPHS.map(c, r * 0.9, INK.white); gear(c, r * 0.6, r * 0.5, r * 0.4) },
  bearing: (c, r) => { line(c, [[r, 0], [-r, 0]], INK.cyan, r * 0.12); line(c, [[-r * 0.6, -r * 0.35], [-r, 0], [-r * 0.6, r * 0.35]], INK.cyan, r * 0.12) },
  double: (c, r) => { shape(c, [[-r, 0], [-r * 0.6, -r * 0.42], [-r * 0.6, -r * 0.2], [r * 0.9, -r * 0.2], [r * 0.9, r * 0.2], [-r * 0.6, r * 0.2], [-r * 0.6, r * 0.42]], null, INK.cyan, r * 0.12) },
  person: (c, r) => { c.beginPath(); c.arc(0, -r * 0.4, r * 0.38, 0, 7); c.fillStyle = '#e4c3a2'; c.fill(); box(c, -r * 0.65, r * 0.05, r * 1.3, r * 0.8, r * 0.3, '#4b83d3') },
  star: (c, r) => shape(c, Array.from({ length: 10 }, (_, k) => [(k % 2 ? 0.42 : 1) * r * Math.sin(k * 36 * D), -(k % 2 ? 0.42 : 1) * r * Math.cos(k * 36 * D)] as const), INK.cyan),
  airport: (c, r) => { c.beginPath(); c.arc(0, 0, r * 0.7, 0, 7); c.fillStyle = '#4b83d3'; c.fill(); line(c, [[-r * 0.3, r * 0.4], [r * 0.3, -r * 0.4]], INK.white, r * 0.18); for (const [x, y] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) line(c, [[x * r * 0.6, y * r * 0.6], [x * r, y * r]], '#4b83d3', r * 0.3) },
  open: (c, r) => { c.beginPath(); c.arc(0, 0, r * 0.7, 0, 7); c.fillStyle = '#b14fb5'; c.fill(); line(c, [[-r * 0.3, r * 0.4], [r * 0.3, -r * 0.4]], INK.white, r * 0.18) },
  vor: (c, r) => shape(c, [0, 1, 2, 3, 4, 5].map((k) => [r * 0.8 * Math.cos(k * 60 * D), r * 0.8 * Math.sin(k * 60 * D)] as const), null, INK.cyan, r * 0.2),
  ndb: (c, r) => { for (const [s, n] of [[0.3, 6], [0.6, 11], [0.9, 16]]) for (let k = 0; k < n; k++) { c.beginPath(); c.arc(r * s * Math.cos((k * 2 * Math.PI) / n), r * s * Math.sin((k * 2 * Math.PI) / n), r * 0.09, 0, 7); c.fillStyle = '#b14fb5'; c.fill() } },
  fix: (c, r) => shape(c, [[0, -r * 0.7], [r * 0.75, r * 0.6], [-r * 0.75, r * 0.6]], INK.cyan),
  point: (c, r) => { c.fillStyle = '#e8862f'; c.fillRect(-r * 0.55, -r * 0.55, r * 1.1, r * 1.1) },
}
const gear = (c: Context, x: number, y: number, r: number): void => {
  for (let k = 0; k < 8; k++) line(c, [[x, y], [x + r * Math.cos(k * 45 * D), y + r * Math.sin(k * 45 * D)]], '#b9c4c8', r * 0.35)
  c.beginPath(); c.arc(x, y, r * 0.72, 0, 7); c.fillStyle = '#b9c4c8'; c.fill()
  c.beginPath(); c.arc(x, y, r * 0.3, 0, 7); c.fillStyle = '#2c3236'; c.fill()
}
const plane = (c: Context, x: number, y: number, r: number, turn: number): void => {
  c.save(); c.translate(x, y); c.rotate(turn)
  shape(c, [[0, -r], [r * 0.16, -r * 0.6], [r * 0.18, -r * 0.2], [r, 0], [r, r * 0.2], [r * 0.15, r * 0.14], [r * 0.1, r * 0.65], [r * 0.4, r * 0.8], [r * 0.4, r * 0.95], [-r * 0.4, r * 0.95], [-r * 0.4, r * 0.8], [-r * 0.1, r * 0.65], [-r * 0.15, r * 0.14], [-r, r * 0.2], [-r, 0], [-r * 0.18, -r * 0.2], [-r * 0.16, -r * 0.6]], INK.white)
  c.restore()
}
export function icon(c: Context, name: string, x: number, y: number, size: number, ink: string): void {
  const turning = name.startsWith('arrow:') ? Number(name.slice(6)) : null
  c.save()
  c.translate(x, y)
  if (ink === INK.dim) c.globalAlpha *= 0.4
  if (turning !== null) { c.rotate(turning); line(c, [[0, size / 2], [0, -size / 4]], INK.cyan, size * 0.13); shape(c, [[0, -size / 2], [size * 0.24, -size * 0.1], [-size * 0.24, -size * 0.1]], INK.cyan) }
  else GLYPHS[name]?.(c, size / 2, ink)
  c.restore()
}

export const furthest = (l: List): number => Math.max(0, l.high - l.h)
// draw is a screen's own part, without its bars. A window over it dims what lies beneath.
export function draw(c: Context, l: Layout, scroll: Record<string, number>, touched: string | null, under = false): void {
  if (!under) { backing(c, SCREEN, HIGH) }
  title(c, l.title)
  for (const w of l.widgets) paint(c, w, named(w) === touched)
  if (l.list) {
    const s = l.list, at = clamp(scroll[s.name] ?? 0, 0, furthest(s))
    within(c, s.x - 2, s.y, s.w + 4, s.h, () => {
      c.translate(s.x, s.y - at)
      for (const w of s.widgets) if (w.y + Math.max(w.h, 40) > at - 20 && w.y < at + s.h + 20) paint(c, w, `list ${named(w)}` === touched)
    })
    if (furthest(s) > 0) { const run = s.h - 8; box(c, s.x + s.w - 5, s.y + 4, 4, run, 2, '#33393b'); box(c, s.x + s.w - 5, s.y + 4 + (run * at) / s.high, 4, (run * s.h) / s.high, 2, '#cfe6ee') }
  }
  if (l.over) {
    c.fillStyle = 'rgba(8,11,13,0.72)'
    c.fillRect(0, 0, SCREEN, HIGH)
    draw(c, l.over, scroll, touched, true)
  }
}

// ---- touching ----

const has = (w: Widget, x: number, y: number) => x >= w.x && x <= w.x + w.w && y >= w.y && y <= w.y + w.h
export interface Hit { widget: Widget; name: string; x: number; y: number; list: List | null } // x and y within the widget
// find is what lies under a finger: the topmost thing that answers to one. A window keeps what it covers from being touched.
export function find(l: Layout, scroll: Record<string, number>, x: number, y: number): Hit | null {
  if (l.over) return find(l.over, scroll, x, y)
  const s = l.list
  if (s && x >= s.x && x <= s.x + s.w && y >= s.y && y <= s.y + s.h) {
    const u = x - s.x, v = y - s.y + clamp(scroll[s.name] ?? 0, 0, furthest(s))
    const widget = [...s.widgets].reverse().find((w) => (w.press || w.slide) && !w.off && has(w, u, v))
    return widget ? { widget, name: `list ${named(widget)}`, x: u - widget.x, y: v - widget.y, list: s } : null
  }
  const widget = [...l.widgets].reverse().find((w) => (w.press || w.slide || w.move) && !w.off && has(w, x, y))
  return widget ? { widget, name: named(widget), x: x - widget.x, y: y - widget.y, list: null } : null
}
// again is the same thing on the screen as it stands now: a finger may outlast a frame.
export function again(l: Layout, name: string): Widget | null {
  if (l.over) return again(l.over, name)
  return l.widgets.find((w) => named(w) === name) ?? l.list?.widgets.find((w) => `list ${named(w)}` === name) ?? null
}
export const top = (l: Layout): Layout => (l.over ? top(l.over) : l)
