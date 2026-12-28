// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the GI 275's pages share: its keys, cut by the edge of the round glass, its
// compass card, and the flags that every page carries (13, 15, 186).

import { box, type Context, craft, D, fall, FOOT, INK, line, plate, put, shape, sign, width, write } from '../paint'
import { awareness, unread } from '../suite'
import { fitted, type Widget, zone } from '../touch'
import type { Figure } from '../units'
import { type At, DOTS, FLOOR, LASTS } from './state'

export const MIDDLE = DOTS / 2
export const TONE = { label: '#b9d2f0', value: '#3fd6ec', edge: '#97a3ad', bright: '#46d8ea', teal: '#0b7f80', magenta: '#e85af0', green: '#3fe04a', grey: '#5a636c', dark: '#0b1014', sky: '#0b57dc', haze: '#5f9bf5', soil: '#96601f', earth: '#3d2509', yellow: '#ffee00', red: '#ff1f1f', mist: 'rgba(8, 10, 40, 0.42)' } as const
export const tone = (source: string): string => (source === 'gps' ? TONE.magenta : TONE.green)

// rounded leaves only the glass: a circle, flat at its foot.
export function rounded(c: Context, radius = MIDDLE): void {
  const half = Math.asin(Math.min(1, (FLOOR - MIDDLE) / radius))
  c.beginPath()
  c.arc(MIDDLE, MIDDLE, radius, Math.PI - half, 2 * Math.PI + half)
  c.closePath()
}
// Key is what a key of this unit has on it, one line under another.
export interface Key {
  label?: string
  value?: Figure | string
  sign?: string
  over?: boolean // the sign above the words
  lamp?: boolean
  size?: number
  large?: number // the value's
  ink?: string
  tint?: string
  off?: boolean
  bright?: boolean // the knob is on it
  chosen?: boolean // the knob turns it
  bare?: boolean // it tells and cannot be pressed
  left?: boolean
  high?: boolean // the label at its top, the value under it
  curved?: boolean // its edge follows the glass's
  swatch?: string
}
// lines writes a key's words, sign and lamp in the middle of a box of this size.
export function lines(c: Context, k: Key, w: number, h: number): void {
  const size = k.size ?? 27, large = k.large ?? size, off = k.off, ink = off ? TONE.grey : (k.ink ?? (k.bare ? INK.white : TONE.label)), tint = off ? '#1d5f69' : (k.tint ?? (k.bare ? INK.white : TONE.value))
  const foot = k.lamp === undefined ? 0 : 22, wide = w - 14, left = k.left ?? false, x = left ? 9 : w / 2, how = left ? 'left' : 'center'
  const label = k.label ? fitted(c, k.label, k.swatch ? wide * 0.6 : wide, size, Math.max(1, Math.floor((h - foot - (k.value === undefined ? 0 : large)) / (size * 1.02)))) : { lines: [], size }
  const row = label.size * 1.1, value = k.value === undefined ? null : typeof k.value === 'string' ? fitted(c, k.value, wide, large, Math.max(1, Math.floor((h - label.lines.length * row) / large))) : null
  const low = k.value === undefined ? 0 : value ? value.lines.length * value.size * 1.1 : large * 1.1, mark = k.sign ? Math.min(h - foot - label.lines.length * row - 6, 34) : 0
  let y = (h - foot - label.lines.length * row - low - mark) / 2 + (foot ? 2 : 0)
  const drawn = () => { if (k.sign) { sign(c, k.sign, w / 2, y + mark / 2, mark * 0.9, off ? INK.dim : INK.white); y += mark } }
  if (k.over) drawn()
  for (const l of label.lines) { write(c, l, x, y + row / 2, label.size, ink, how); y += row }
  if (!k.over) drawn()
  if (value) for (const l of value.lines) { write(c, l, x, y + value.size * 0.55, value.size, tint, how); y += value.size * 1.1 }
  else if (k.value !== undefined && typeof k.value !== 'string') put(c, k.value, x, y + large * 0.55, large, tint, how)
  if (k.lamp !== undefined) box(c, w / 2 - Math.min(60, w * 0.36), h - 21, Math.min(120, w * 0.72), 9, 4, off ? '#23282d' : k.lamp ? fall(c, h - 21, 9, '#8dff52', '#2f9a12') : fall(c, h - 21, 9, '#8d949b', '#4b5157'), '#15181b', 1)
  if (k.swatch) box(c, w - 98, 4, 88, h - 8, 0, k.swatch, INK.white, 1.2)
}
// look is a key as it stands on the glass.
export function look(c: Context, x: number, y: number, w: number, h: number, k: Key): void {
  const edge = k.off ? '#3c444c' : k.bright || k.chosen ? TONE.bright : TONE.edge
  c.save()
  if (k.curved) { rounded(c, MIDDLE - 7); c.clip() }
  if (k.bare) box(c, x, y, w, h, 0, 'rgba(4, 6, 8, 0.86)', k.bright ? INK.white : '#8a959e', k.bright ? 2.4 : 1.2)
  else {
    box(c, x + 1, y + 1, w - 2, h - 2, 7, k.chosen ? fall(c, y, h, '#12a3a0', '#06504f') : TONE.dark, edge, k.bright ? 2.6 : 1.8)
    if (!k.chosen) box(c, x + 3, y + 3, w - 6, Math.min(15, h * 0.4), 5, fall(c, y + 3, Math.min(15, h * 0.4), k.off ? 'rgba(90, 100, 110, 0.35)' : 'rgba(150, 165, 178, 0.75)', 'rgba(20, 26, 32, 0)'))
  }
  if (k.curved && !k.bare) {
    c.beginPath()
    c.rect(x, y, w, h)
    c.clip()
    rounded(c, MIDDLE - 8)
    c.strokeStyle = edge
    c.lineWidth = 2.4
    c.stroke()
  }
  c.translate(x, y)
  lines(c, k, w, h)
  c.restore()
}
// press is a key to lay on a page. One with nothing to do is grey, and one that only tells is a box.
export const press = (name: string, x: number, y: number, w: number, h: number, k: Key, act: (() => void) | null = null, more: Partial<Widget> = {}): Widget =>
  zone(x, y, w, h, { name, words: k.label, value: k.value, off: act === null, press: act ?? undefined, paint: (c) => {
    const shown = { ...k, off: k.off ?? (act === null && !k.bare) }
    if (!k.curved) { look(c, 0, 0, w, h, shown); return }
    c.save()
    c.translate(-x, -y) // its edge is the glass's own
    look(c, x, y, w, h, shown)
    c.restore()
  }, ...more })

// ---- the compass ----

const NAMED: Record<number, string> = { 0: 'N', 90: 'E', 180: 'S', 270: 'W' }
export const cardinal = (degrees: number): string => { const n = ((Math.round(degrees) % 360) + 360) % 360; return NAMED[n] ?? String(n / 10) }
// round is the compass card: its marks inward from its edge, and its letters turned with it.
export function round(c: Context, up: number, edge: number, inner: number, size: number, colour: string = INK.white): void {
  for (let n = 0; n < 72; n++) {
    const angle = n * 5 * D - up, sin = Math.sin(angle), cos = -Math.cos(angle), long = n % 2 ? 11 : 19
    line(c, [[MIDDLE + edge * sin, MIDDLE + edge * cos], [MIDDLE + (edge - long) * sin, MIDDLE + (edge - long) * cos]], colour, n % 2 ? 2 : 2.6)
    if (n % 6 || !size) continue
    c.save()
    c.translate(MIDDLE + inner * sin, MIDDLE + inner * cos)
    c.rotate(angle)
    write(c, cardinal(n * 5), 0, 0, size, colour, 'center', 500)
    c.restore()
  }
}
// at is a drawing turned about the middle, with up along a bearing of the card.
export function about(c: Context, angle: number, f: () => void): void {
  c.save()
  c.translate(MIDDLE, MIDDLE)
  c.rotate(angle)
  f()
  c.restore()
}
// lubber is the heading at the top in its box, or the track where there is no heading (16).
export function lubber(c: Context, f: Figure, heading: boolean, y: number): void {
  if (heading) shape(c, [[MIDDLE, y - 58], [MIDDLE + 11, y - 40], [MIDDLE + 11, y - 18], [MIDDLE - 11, y - 18], [MIDDLE - 11, y - 40]], INK.white, INK.black, 1)
  const wide = heading ? 90 : 142
  box(c, MIDDLE - wide / 2, y - 19, wide, 38, 5, fall(c, y - 19, 38, '#5d656c', '#30363b'), INK.white, 2)
  if (!heading) write(c, 'TRK', MIDDLE - wide / 2 + 7, y + 3, 22, INK.white)
  put(c, f, heading ? MIDDLE : MIDDLE + 28, y, 34, heading ? INK.white : TONE.magenta, 'center', 600)
}
export const bug = (c: Context, r: number, high = 15): void => shape(c, [[-19, -r], [19, -r], [19, -r + high], [9, -r + high], [0, -r + 2], [-9, -r + high], [-19, -r + high]], TONE.value, INK.black, 1)
export const diamond = (c: Context, r: number): void => shape(c, [[0, -r - 10], [8, -r], [0, -r + 10], [-8, -r]], TONE.magenta, INK.black, 1)
export function own(c: Context, rotor: boolean, x = MIDDLE, y = MIDDLE, size = 34): void {
  c.save()
  c.translate(x, y)
  craft(c, size, rotor)
  c.restore()
}
// upward is the mark of what the page has at its top (120): an arrow to true north and the word.
export function upward(c: Context, x: number, y: number, north: number, word: string): void {
  c.save()
  c.translate(x, y)
  c.rotate(north)
  shape(c, [[0, -20], [14, 17], [0, 9], [-14, 17]], '#eef2f5', INK.black, 1.2)
  write(c, 'N', 0, 2, 14, INK.black, 'center', 700)
  c.restore()
  tag(c, `${word} ↑`, x, y + 39, 17)
}
export function tag(c: Context, words: string, x: number, y: number, size: number, ink: string = INK.white): void {
  const wide = width(c, words, size) + 12
  box(c, x - wide / 2, y - size * 0.64, wide, size * 1.28, 2, INK.black, '#9aa4ac', 1.2)
  write(c, words, x, y, size, ink, 'center')
}

// ---- the flags ----

// warning is the triangle that flashes while there is a message not yet read (13).
export function warning(c: Context, x: number, y: number, size: number, lit: boolean): void {
  shape(c, [[x, y - size * 0.62], [x + size * 0.68, y + size * 0.5], [x - size * 0.68, y + size * 0.5]], INK.black, lit ? INK.white : '#6b7278', 2)
  write(c, '!', x, y + size * 0.13, size * 0.82, lit ? INK.white : '#6b7278', 'center', 700)
}
// cell is the battery: green with an hour or more left, yellow under it and red under a quarter (15).
export function cell(c: Context, x: number, y: number, charge: number, filling: boolean): void {
  const colour = charge >= LASTS * 0.99 ? TONE.green : charge >= 900 ? TONE.yellow : TONE.red
  box(c, x - 12, y - 7, 22, 14, 2, INK.black, colour, 2)
  c.fillStyle = colour
  c.fillRect(x + 10, y - 3, 3, 6)
  c.fillRect(x - 10, y - 5, 18 * Math.max(0.08, charge / LASTS), 10)
  if (filling) shape(c, [[x + 2, y - 7], [x - 6, y + 1], [x - 1, y + 1], [x - 4, y + 7], [x + 5, y - 1], [x, y - 1]], INK.white, INK.black, 0.8)
}
// flags are the words that stand on every page: the terrain's, the traffic's, the messages' and the battery's.
export function flags(c: Context, x: At, page: string): void {
  const { u, s, w } = x, alert = s.alerts[0], state = u.failed.position ? 'TER N/A' : awareness(s, w), advised = s.contacts.some((n) => n.level === 'advisory')
  const there = (words: string, across: number, down: number, ink: string, ground: string, struck = false) => {
    plate(c, words, across, down, 17, ink, ground)
    if (struck) line(c, [[across - 18, down], [across + 18, down]], INK.black, 2.2)
  }
  if (page !== 'XPDR' && page !== 'MFD Data') {
    if (alert && !u.failed.position) there('TER', 379, 70, alert.level === 'warning' ? INK.white : INK.black, alert.level === 'warning' ? TONE.red : TONE.yellow)
    else if (state && state !== 'RP MODE') there('TER', 379, 70, INK.black, TONE.yellow, true)
    if (advised && s.receiving) there('TFC', state || alert ? 402 : 379, state || alert ? 97 : 70, INK.black, TONE.yellow)
  }
  if (unread(s, 'standby') || s.messages.some((m) => m.from === 'standby')) warning(c, 116, 50, 20, unread(s, 'standby') ? Math.floor(s.time * 2) % 2 === 0 : false)
  if (!u.supplied || u.charge < LASTS * 0.98) cell(c, 95, 72, u.charge, u.supplied)
}
export const feet = (metres: number, unit: 'feet' | 'metres'): number => (unit === 'feet' ? metres / FOOT : metres)
