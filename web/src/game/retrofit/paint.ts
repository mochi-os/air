// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the units' pages share: their colours, their keys' look and their signs, with
// what every Garmin display draws with. Colours were read off the captures in the
// guides (190-01717-10 Rev U, 190-02327-03 Rev H).

import { box, D, fall, line, shape, width, within, write } from '../garmin/draw'
import type { Context } from '../garmin/map'
import type { Figure } from './units'

export * from '../garmin/draw'
export type { Context }

export const INK = {
  white: '#ffffff', key: '#c4d0e4', label: '#b4bfd0', grey: '#8b939c', dim: '#4d535a', black: '#000000',
  green: '#00e000', lamp: '#57e61c', cyan: '#00f4ff', magenta: '#ff2cff', yellow: '#ffff00', amber: '#ffb000', red: '#ff1a1a', blue: '#1688d8',
  edge: '#5f6c7b', panel: '#0b0e13', bar: '#20242f', glass: 'rgba(6, 9, 16, 0.62)',
  sky: '#0033ff', haze: '#7f9ff2', soil: '#8a5600', earth: '#4a2f00',
} as const

// put writes a value with its unit smaller after it, and answers how wide the two came out.
export function put(c: Context, f: Figure, x: number, y: number, size: number, colour: string, align: 'left' | 'center' | 'right' = 'left', weight = 500): number {
  const small = f.unit === '°' ? size : size * 0.62, wide = width(c, f.text, size, weight), extra = f.unit ? width(c, f.unit, small, weight) + (f.unit === '°' ? 0 : size * 0.06) : 0
  const left = align === 'left' ? x : align === 'right' ? x - wide - extra : x - (wide + extra) / 2
  write(c, f.text, left, y, size, colour, 'left', weight)
  if (f.unit) write(c, f.unit, left + wide + extra, f.unit === '°' ? y : y + (size - small) * 0.36, small, colour, 'right', weight)
  return wide + extra
}

// face is a key: dark glass, lit from above, with a rounded edge.
export function face(c: Context, x: number, y: number, w: number, h: number, how: { pressed?: boolean; chosen?: boolean; off?: boolean; bright?: boolean } = {}): void {
  const round = Math.min(7, h * 0.12)
  box(c, x, y, w, h, round, '#05070a', '#1d232b', 1)
  const g = c.createLinearGradient(0, y, 0, y + h)
  if (how.pressed || how.chosen) {
    g.addColorStop(0, '#48c8f0')
    g.addColorStop(0.5, '#0f6f9c')
    g.addColorStop(1, '#0a4c70')
  } else {
    g.addColorStop(0, how.off ? '#20262d' : '#34475b')
    g.addColorStop(0.2, how.off ? '#14181d' : '#1c2833')
    g.addColorStop(0.45, '#080c10')
    g.addColorStop(1, '#000000')
  }
  box(c, x + 2, y + 2, w - 4, h - 4, round - 1, g, how.bright ? INK.cyan : how.off ? '#363d46' : INK.edge, how.bright ? 2.4 : 1.8)
}
// frame is a line round things that belong together, with their name set into its top.
export function frame(c: Context, x: number, y: number, w: number, h: number, name = '', size = 14): void {
  c.save()
  if (name) {
    const wide = width(c, name, size) + 12
    c.beginPath()
    c.rect(x - 4, y - size, (w - wide) / 2 + 4, h + size + 8)
    c.rect(x + (w + wide) / 2, y - size, (w - wide) / 2 + 4, h + size + 8)
    c.rect(x - 4, y + size * 0.7, w + 8, h + 8)
    c.clip()
  }
  box(c, x, y, w, h, 8, null, INK.edge, 1.4)
  c.restore()
  if (name) write(c, name, x + w / 2, y, size, INK.label, 'center')
}
export const lamp = (c: Context, x: number, y: number, w: number, on: boolean, off = false): void => box(c, x - w / 2, y, w, 5, 2, on && !off ? INK.lamp : '#33383d', on && !off ? '#2c8a08' : '#15181b', 1)
// plate is words on a coloured ground, as an alert is written.
export function plate(c: Context, words: string, x: number, y: number, size: number, ink: string, ground: string, align: 'left' | 'center' | 'right' = 'center', edge: string | null = null): number {
  const wide = width(c, words, size, 600) + size * 0.5, left = align === 'left' ? x : align === 'right' ? x - wide : x - wide / 2
  box(c, left, y - size * 0.64, wide, size * 1.28, 2, ground, edge, 1.2)
  write(c, words, left + wide / 2, y, size, ink, 'center', 600)
  return wide
}

// ---- signs ----

const ring = (c: Context, x: number, y: number, r: number, fill: string | CanvasGradient | null, edge: string | null = null, thick = 1): void => {
  c.beginPath()
  c.arc(x, y, r, 0, 7)
  if (fill) { c.fillStyle = fill; c.fill() }
  if (edge) { c.strokeStyle = edge; c.lineWidth = thick; c.stroke() }
}
const cog = (c: Context, x: number, y: number, r: number, ink = '#aeb9c4'): void => {
  for (let k = 0; k < 8; k++) line(c, [[x, y], [x + r * Math.cos(k * 45 * D), y + r * Math.sin(k * 45 * D)]], ink, r * 0.36)
  ring(c, x, y, r * 0.72, ink)
  ring(c, x, y, r * 0.3, '#10151b')
}
const spanner = (c: Context, x: number, y: number, r: number): void => {
  c.save()
  c.translate(x, y)
  c.rotate(40 * D)
  box(c, -r * 0.13, -r * 0.5, r * 0.26, r * 1.4, r * 0.1, '#d5dae0', '#767f89', 1)
  ring(c, 0, -r * 0.66, r * 0.36, '#d5dae0', '#767f89', 1)
  shape(c, [[-r * 0.13, -r * 1.1], [r * 0.13, -r * 1.1], [r * 0.13, -r * 0.62], [-r * 0.13, -r * 0.62]], '#10151b')
  ring(c, 0, r * 0.86, r * 0.22, '#d5dae0', '#767f89', 1)
  c.restore()
}
// craft is this aircraft from above, nose up: a helicopter with its rotor, or an aeroplane.
export function craft(c: Context, size: number, rotor: boolean, colour: string = INK.white, edge: string = INK.black): void {
  const s = size / 2
  if (rotor) {
    shape(c, [[0, -s * 0.72], [s * 0.2, -s * 0.58], [s * 0.3, -s * 0.25], [s * 0.26, s * 0.12], [s * 0.09, s * 0.36], [s * 0.07, s * 0.92], [s * 0.24, s * 0.92], [s * 0.24, s * 1.02], [-s * 0.24, s * 1.02], [-s * 0.24, s * 0.92], [-s * 0.07, s * 0.92], [-s * 0.09, s * 0.36], [-s * 0.26, s * 0.12], [-s * 0.3, -s * 0.25], [-s * 0.2, -s * 0.58]], colour, edge, 1)
    for (const way of [45, 135]) {
      const x = Math.cos(way * D) * s, y = Math.sin(way * D) * s
      line(c, [[-x, -y - s * 0.12], [x, y - s * 0.12]], edge, s * 0.23)
      line(c, [[-x * 0.96, -y * 0.96 - s * 0.12], [x * 0.96, y * 0.96 - s * 0.12]], colour, s * 0.13)
    }
    return
  }
  shape(c, [[0, -s], [s * 0.15, -s * 0.7], [s * 0.16, -s * 0.3], [s, -s * 0.12], [s, s * 0.08], [s * 0.15, s * 0.14], [s * 0.09, s * 0.62], [s * 0.38, s * 0.74], [s * 0.38, s * 0.88], [-s * 0.38, s * 0.88], [-s * 0.38, s * 0.74], [-s * 0.09, s * 0.62], [-s * 0.15, s * 0.14], [-s, s * 0.08], [-s, -s * 0.12], [-s * 0.16, -s * 0.3], [-s * 0.15, -s * 0.7]], colour, edge, 1)
}
const small = (c: Context, x: number, y: number, r: number, turn: number, rotor = false): void => { c.save(); c.translate(x, y); c.rotate(turn); craft(c, r * 2, rotor); c.restore() }
const page = (c: Context, r: number): void => { box(c, -r * 0.7, -r * 0.95, r * 1.4, r * 1.9, 2, '#dfe5ea', '#6c757f', 1); for (let i = 0; i < 4; i++) line(c, [[-r * 0.45, (i - 1.5) * r * 0.42], [r * 0.45, (i - 1.5) * r * 0.42]], '#5b6670', r * 0.1) }
const arrow = (c: Context, points: readonly (readonly [number, number])[], ink: string): void => shape(c, points, ink, '#0c1a22', 1)
const lens = (c: Context, r: number, sign: 'in' | 'out'): void => {
  line(c, [[-r * 0.2, r * 0.3], [-r * 0.95, r * 0.95]], '#cfd6dd', r * 0.3)
  ring(c, r * 0.25, -r * 0.2, r * 0.62, '#123a4e', '#49cbe6', r * 0.2)
  line(c, [[-r * 0.05, -r * 0.2], [r * 0.55, -r * 0.2]], INK.white, r * 0.15)
  if (sign === 'in') line(c, [[r * 0.25, -r * 0.5], [r * 0.25, r * 0.1]], INK.white, r * 0.15)
}
const letter = (c: Context, r: number, text: string): void => {
  box(c, -r * 0.9, -r * 0.95, r * 1.8, r * 1.9, 3, fall(c, -r, 2 * r, '#0f6f9c', '#7fdcf5'), '#cfeffa', 1.2)
  write(c, text, 0, 0, r * 1.6, INK.white, 'center', 700)
}
const SIGNS: Record<string, (c: Context, r: number, ink: string) => void> = {
  back: (c, r) => {
    c.beginPath(); c.arc(-r * 0.05, r * 0.28, r * 0.62, -Math.PI * 0.55, Math.PI * 0.42)
    c.strokeStyle = '#3fc3e2'; c.lineWidth = r * 0.36; c.stroke()
    arrow(c, [[-r, -r * 0.3], [-r * 0.2, -r * 0.92], [-r * 0.2, r * 0.3]], '#3fc3e2')
  },
  home: (c, r) => { c.fillStyle = '#3fc3e2'; c.fillRect(-r * 0.66, -r * 0.1, r * 1.32, r * 0.95); arrow(c, [[0, -r * 0.95], [r, r * 0.05], [-r, r * 0.05]], '#8fe6f7'); c.fillStyle = '#0c2a36'; c.fillRect(-r * 0.2, r * 0.25, r * 0.4, r * 0.6) },
  menu: (c, r) => { for (let i = 0; i < 4; i++) box(c, -r, (-0.86 + i * 0.46) * r, r * 2, r * 0.34, 1, i % 2 ? '#1f8fb2' : '#6fd6ec') },
  message: (c, r) => letter(c, r, 'M'), advisory: (c, r) => letter(c, r, 'A'), demo: (c, r) => letter(c, r, 'D'),
  up: (c, r, ink) => arrow(c, [[0, -r * 0.8], [r * 0.9, r * 0.7], [-r * 0.9, r * 0.7]], ink === INK.dim ? '#3b4249' : '#3fc3e2'),
  down: (c, r, ink) => arrow(c, [[0, r * 0.8], [r * 0.9, -r * 0.7], [-r * 0.9, -r * 0.7]], ink === INK.dim ? '#3b4249' : '#3fc3e2'),
  left: (c, r, ink) => arrow(c, [[-r * 0.8, 0], [r * 0.7, -r * 0.9], [r * 0.7, r * 0.9]], ink === INK.dim ? '#3b4249' : '#3fc3e2'),
  right: (c, r, ink) => arrow(c, [[r * 0.8, 0], [-r * 0.7, -r * 0.9], [-r * 0.7, r * 0.9]], ink === INK.dim ? '#3b4249' : '#3fc3e2'),
  enter: (c, r, ink) => { line(c, [[r * 0.95, -r * 0.5], [r * 0.95, r * 0.25], [-r * 0.4, r * 0.25]], ink, r * 0.2); shape(c, [[-r, r * 0.25], [-r * 0.35, -r * 0.2], [-r * 0.35, r * 0.7]], ink) },
  erase: (c, r, ink) => { line(c, [[r, 0], [-r * 0.35, 0]], ink, r * 0.24); shape(c, [[-r, 0], [-r * 0.3, -r * 0.5], [-r * 0.3, r * 0.5]], ink) },
  cancel: (c, r) => { for (const w of [1, -1]) line(c, [[-r * 0.65, -r * 0.65 * w], [r * 0.65, r * 0.65 * w]], '#e23b2e', r * 0.34) },
  check: (c, r) => line(c, [[-r * 0.7, r * 0.05], [-r * 0.15, r * 0.6], [r * 0.8, -r * 0.65]], INK.lamp, r * 0.3),
  in: (c, r) => lens(c, r, 'in'), out: (c, r) => lens(c, r, 'out'),
  full: (c, r) => { box(c, -r * 0.8, -r * 0.7, r * 1.6, r * 1.4, 2, fall(c, -r, 2 * r, '#f1f5f8', '#8da0ad')); for (const w of [1, -1]) arrow(c, [[w * r * 1.05, 0], [w * r * 0.5, -r * 0.4], [w * r * 0.5, r * 0.4]], '#2aa7c8') },
  split: (c, r) => { for (const w of [-1, 0.08]) box(c, w * r, -r * 0.7, r * 0.92, r * 1.4, 2, fall(c, -r, 2 * r, '#f1f5f8', '#8da0ad')) },
  direct: (c, r, ink) => { write(c, 'D', -r * 0.15, 0, r * 1.7, ink, 'center', 700); line(c, [[-r * 1.1, 0], [r * 0.9, 0]], ink, r * 0.2); shape(c, [[r * 1.4, 0], [r * 0.8, -r * 0.42], [r * 0.8, r * 0.42]], ink) },
  swap: (c, r, ink) => { line(c, [[0, -r * 0.5], [0, r * 0.5]], ink, r * 0.22); for (const w of [1, -1]) shape(c, [[0, w * r], [r * 0.5, w * r * 0.35], [-r * 0.5, w * r * 0.35]], ink) },
  globe: (c, r) => {
    ring(c, 0, 0, r * 0.95, fall(c, -r, 2 * r, '#dff0f5', '#4d8ba2'), '#1d4a5a', 1)
    within(c, -r, -r, 2 * r, 2 * r, () => {
      shape(c, [[-r * 0.7, -r * 0.55], [-r * 0.05, -r * 0.75], [-r * 0.1, -r * 0.3], [-r * 0.45, 0], [-r * 0.2, r * 0.25], [-r * 0.35, r * 0.75], [-r * 0.6, r * 0.2], [-r * 0.8, -r * 0.1]], '#c3c92f', '#7f851b', 1)
      shape(c, [[r * 0.2, -r * 0.6], [r * 0.75, -r * 0.45], [r * 0.85, 0], [r * 0.6, r * 0.15], [r * 0.45, r * 0.6], [r * 0.25, r * 0.1], [r * 0.1, -r * 0.2]], '#c3c92f', '#7f851b', 1)
    })
  },
  traffic: (c, r) => {
    shape(c, [[-r * 0.5, -r], [-r * 0.05, -r * 0.55], [-r * 0.5, -r * 0.1], [-r * 0.95, -r * 0.55]], INK.white)
    shape(c, [[r * 0.5, 0], [r * 0.95, r * 0.45], [r * 0.5, r * 0.9], [r * 0.05, r * 0.45]], null, INK.white, r * 0.16)
    write(c, '-08', -r * 0.5, r * 0.45, r * 0.62, INK.white, 'center', 600)
    line(c, [[r * 0.42, -r * 0.1], [r * 0.42, -r * 0.8]], INK.white, r * 0.1); shape(c, [[r * 0.42, -r], [r * 0.62, -r * 0.62], [r * 0.22, -r * 0.62]], INK.white)
  },
  terrain: (c, r) => {
    shape(c, [[-r, r * 0.8], [-r * 0.45, 0], [-r * 0.2, r * 0.25], [r * 0.25, -r * 0.85], [r, r * 0.8]], '#d9661d')
    shape(c, [[r * 0.25, -r * 0.85], [r, r * 0.8], [r * 0.45, r * 0.8], [r * 0.2, r * 0.1]], '#8c2f12')
    shape(c, [[-r, r * 0.8], [-r * 0.6, r * 0.25], [-r * 0.1, r * 0.55], [r * 0.3, r * 0.35], [r * 0.8, r * 0.8]], '#f2d43c')
  },
  weather: (c, r) => { for (const [x, y, s] of [[-0.4, 0, 0.42], [0.1, -0.28, 0.55], [0.5, 0.05, 0.4]]) ring(c, x * r, y * r, s * r, '#cfd9df'); box(c, -r * 0.75, 0, r * 1.6, r * 0.38, r * 0.18, '#cfd9df'); shape(c, [[r * 0.05, r * 0.3], [-r * 0.25, r * 0.7], [0, r * 0.7], [-r * 0.15, r], [r * 0.3, r * 0.55], [r * 0.08, r * 0.55]], INK.yellow) },
  chart: (c, r) => page(c, r),
  plan: (c, r) => { line(c, [[-r * 0.85, r * 0.7], [r * 0.3, -r * 0.1]], INK.magenta, r * 0.14); line(c, [[r * 0.3, -r * 0.1], [r * 0.9, r * 0.8]], INK.white, r * 0.12); ring(c, -r * 0.85, r * 0.7, r * 0.18, INK.magenta); ring(c, r * 0.9, r * 0.8, r * 0.15, INK.white); small(c, -r * 0.1, -r * 0.35, r * 0.6, 45 * D) },
  procedure: (c, r) => { line(c, [[-r * 0.9, r * 0.9], [0, 0]], INK.magenta, r * 0.14); c.beginPath(); c.arc(r * 0.62, 0, r * 0.3, -Math.PI / 2, Math.PI / 2); c.lineTo(-r * 0.05, r * 0.3); c.moveTo(-r * 0.05, -r * 0.3); c.lineTo(r * 0.62, -r * 0.3); c.strokeStyle = INK.white; c.lineWidth = r * 0.12; c.stroke(); small(c, -r * 0.15, -r * 0.35, r * 0.6, 45 * D) },
  nearest: (c, r) => { line(c, [[-r * 0.7, r * 0.5], [r * 0.3, -r * 0.15]], INK.magenta, r * 0.12); shape(c, [[-r * 0.75, r * 0.1], [-r * 0.4, r * 0.5], [-r * 0.75, r * 0.9], [-r * 1.1, r * 0.5]], INK.magenta); small(c, r * 0.4, -r * 0.2, r * 0.62, 80 * D) },
  waypoint: (c, r) => { shape(c, [0, 1, 2, 3, 4, 5].map((k) => [-r * 0.45 + r * 0.42 * Math.cos(k * 60 * D), -r * 0.35 + r * 0.42 * Math.sin(k * 60 * D)] as const), null, INK.cyan, r * 0.14); shape(c, [[r * 0.45, -r * 0.8], [r * 0.85, -r * 0.05], [r * 0.05, -r * 0.05]], INK.cyan); ring(c, r * 0.1, r * 0.55, r * 0.36, '#3d74e0'); line(c, [[-r * 0.08, r * 0.72], [r * 0.28, r * 0.38]], INK.white, r * 0.12) },
  dial: (c, r) => { ring(c, 0, r * 0.1, r * 0.9, fall(c, -r, 2 * r, '#e9eef1', '#8fa0aa'), '#525e67', 1); for (let k = 0; k < 12; k++) line(c, [[r * 0.6 * Math.sin(k * 30 * D), r * 0.1 - r * 0.6 * Math.cos(k * 30 * D)], [r * 0.8 * Math.sin(k * 30 * D), r * 0.1 - r * 0.8 * Math.cos(k * 30 * D)]], '#3a444c', r * 0.08); line(c, [[-r * 0.4, r * 0.4], [r * 0.4, -r * 0.2]], '#d02020', r * 0.12) },
  utilities: (c, r) => { cog(c, -r * 0.3, r * 0.2, r * 0.6); spanner(c, r * 0.35, -r * 0.1, r * 0.8) },
  system: (c, r) => { cog(c, -r * 0.25, -r * 0.2, r * 0.7); cog(c, r * 0.5, r * 0.5, r * 0.45, '#5fc6de') },
  display: (c, r) => { c.fillStyle = fall(c, -r * 0.75, r * 0.75, '#0f55c8', '#6fc3e8'); c.fillRect(-r * 0.6, -r * 0.75, r * 1.5, r * 0.75); c.fillStyle = '#8a5a26'; c.fillRect(-r * 0.6, 0, r * 1.5, r * 0.75); ring(c, r * 0.15, r * 0.4, r * 0.24, null, INK.white, r * 0.08); spanner(c, -r * 0.35, -r * 0.25, r * 0.7) },
  mapped: (c, r) => { SIGNS.globe(c, r * 0.8, INK.white); spanner(c, -r * 0.5, -r * 0.3, r * 0.7) },
  timer: (c, r) => { ring(c, 0, r * 0.12, r * 0.8, '#e8eef2', '#6b7680', r * 0.16); box(c, -r * 0.14, -r, r * 0.28, r * 0.3, 1, '#6b7680'); line(c, [[0, -r * 0.38], [0, r * 0.12], [r * 0.34, r * 0.3]], '#d02020', r * 0.12) },
  checklist: (c, r) => { page(c, r); line(c, [[-r * 0.4, 0], [-r * 0.05, r * 0.4], [r * 0.7, -r * 0.6]], '#2fb312', r * 0.24) },
  person: (c, r) => { ring(c, 0, -r * 0.4, r * 0.4, '#e2c4a6'); box(c, -r * 0.7, r * 0.1, r * 1.4, r * 0.8, r * 0.3, '#3d74e0') },
  headset: (c, r) => { c.beginPath(); c.arc(0, 0, r * 0.7, Math.PI, 0); c.strokeStyle = '#cfd6dd'; c.lineWidth = r * 0.2; c.stroke(); for (const w of [1, -1]) box(c, w * r * 0.7 - r * 0.2, -r * 0.1, r * 0.4, r * 0.75, 3, '#3fc3e2'); line(c, [[-r * 0.65, r * 0.6], [-r * 0.1, r * 0.8]], '#cfd6dd', r * 0.12) },
  antenna: (c, r) => { line(c, [[0, r * 0.9], [0, -r * 0.3]], '#cfd6dd', r * 0.14); for (const s of [0.35, 0.65, 0.95]) for (const w of [0, Math.PI]) { c.beginPath(); c.arc(0, -r * 0.35, s * r, w - 0.6, w + 0.6); c.strokeStyle = '#3fc3e2'; c.lineWidth = r * 0.12; c.stroke() } },
  book: (c, r) => { for (const w of [1, -1]) shape(c, [[0, -r * 0.55], [w * r, -r * 0.75], [w * r, r * 0.55], [0, r * 0.75]], '#dfe5ea', '#6c757f', 1) },
  bin: (c, r) => { shape(c, [[-r * 0.6, -r * 0.5], [r * 0.6, -r * 0.5], [r * 0.45, r * 0.9], [-r * 0.45, r * 0.9]], '#aeb9c4'); box(c, -r * 0.75, -r * 0.8, r * 1.5, r * 0.22, 1, '#d5dae0') },
}
export const signs = (): string[] => Object.keys(SIGNS)
export function sign(c: Context, name: string, x: number, y: number, size: number, ink: string = INK.white): void {
  c.save()
  c.translate(x, y)
  if (ink === INK.dim) c.globalAlpha *= 0.4
  c.lineJoin = 'round'
  SIGNS[name]?.(c, size / 2, ink)
  c.restore()
}
