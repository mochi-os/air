// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What any Garmin display's pages draw with: lettering, lines, panels, the
// digits that roll, and the forms a time, a bearing and a distance are written
// in. Each display keeps its own colours and keys.
import type { Context } from './map'

export const FONT = '"Noto Sans", "Open Sans", "Segoe UI", Roboto, Helvetica, Arial, sans-serif'

export const D = Math.PI / 180
export const FOOT = 0.3048, KNOT = 1852 / 3600, MILE = 1852, MINUTE = FOOT / 60, INCH = 3386.389, POUND = 0.45359237, GALLON = 0.003785411784, PSI = 6894.757
export const fahrenheit = (c: number) => c * 1.8 + 32
export const clamp = (x: number, least: number, most: number) => Math.min(most, Math.max(least, x))

type Align = 'left' | 'center' | 'right'
// write is one line of lettering, y its middle.
export function write(c: Context, words: string, x: number, y: number, size: number, colour: string, align: Align = 'left', weight = 500): void {
  c.font = `${weight} ${size}px ${FONT}`
  c.textAlign = align
  c.textBaseline = 'alphabetic'
  c.fillStyle = colour
  c.fillText(words, x, y + size * 0.36)
}
// figure is a number with its unit in small letters after it. It answers how wide the two are.
export function figure(c: Context, number: string, unit: string, x: number, y: number, size: number, colour: string, align: Align = 'left', weight = 500): number {
  c.font = `${weight} ${size}px ${FONT}`
  const wide = c.measureText(number).width
  c.font = `${weight} ${size * 0.72}px ${FONT}`
  const both = wide + c.measureText(unit).width
  const from = align === 'left' ? x : align === 'right' ? x - both : x - both / 2
  write(c, number, from, y, size, colour, 'left', weight)
  c.font = `${weight} ${size * 0.72}px ${FONT}`
  c.fillText(unit, from + wide, y + size * 0.36)
  return both
}
export function width(c: Context, words: string, size: number, weight = 500): number {
  c.font = `${weight} ${size}px ${FONT}`
  return c.measureText(words).width
}
export function line(c: Context, points: readonly (readonly [number, number])[], colour: string, thick: number, closed = false): void {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  if (closed) c.closePath()
  c.strokeStyle = colour
  c.lineWidth = thick
  c.stroke()
}
export function shape(c: Context, points: readonly (readonly [number, number])[], fill: string | CanvasGradient | null, edge: string | null = null, thick = 1): void {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  c.closePath()
  if (fill) { c.fillStyle = fill; c.fill() }
  if (edge) { c.strokeStyle = edge; c.lineWidth = thick; c.stroke() }
}
type Corners = number | readonly [number, number, number, number]
export function box(c: Context, x: number, y: number, w: number, h: number, corners: Corners, fill: string | CanvasGradient | null, edge: string | null = null, thick = 1): void {
  const [a, b, d, e] = typeof corners === 'number' ? [corners, corners, corners, corners] : corners
  c.beginPath()
  c.moveTo(x + a, y)
  c.lineTo(x + w - b, y); c.quadraticCurveTo(x + w, y, x + w, y + b)
  c.lineTo(x + w, y + h - d); c.quadraticCurveTo(x + w, y + h, x + w - d, y + h)
  c.lineTo(x + e, y + h); c.quadraticCurveTo(x, y + h, x, y + h - e)
  c.lineTo(x, y + a); c.quadraticCurveTo(x, y, x + a, y)
  c.closePath()
  if (fill) { c.fillStyle = fill; c.fill() }
  if (edge) { c.strokeStyle = edge; c.lineWidth = thick; c.stroke() }
}
// within draws with nothing outside a rectangle.
export function within(c: Context, x: number, y: number, w: number, h: number, f: () => void): void {
  c.save()
  c.beginPath()
  c.rect(x, y, w, h)
  c.clip()
  f()
  c.restore()
}
// fall is a panel's shading from top to bottom.
export function fall(c: Context, y: number, h: number, top: string, foot: string): CanvasGradient {
  const g = c.createLinearGradient(0, y, 0, y + h)
  g.addColorStop(0, top)
  g.addColorStop(1, foot)
  return g
}

// counter draws the value under a tape's pointer: whole digits standing, the last ones rolling in a taller window. step is the last drum's: 20 for an altimeter, 1 for a speed.
export function counter(c: Context, value: number, right: number, y: number, size: number, step: number, colour: string, high: number): void {
  const wide = size * 0.6, sign = value < 0
  const v = Math.abs(value)
  const digits = step === 1 ? 1 : 2, unit = 10 ** digits, drum = wide * digits * (digits === 2 ? 0.86 : 1)
  within(c, right - drum - 1, y - high / 2, drum + 2, high, () => {
    const at = v / step, whole = Math.floor(at)
    for (let k = -1; k <= 2; k++) {
      const n = ((whole + k) * step) % unit
      if (whole + k < 0) continue
      write(c, String(n).padStart(digits, '0'), right, y + (at - whole - k) * size * 0.95, size * (digits === 2 ? 0.86 : 1), colour, 'right')
    }
  })
  // the places above turn as the drum passes from its last figure to nought
  const last = (v % unit) / step
  const carry = clamp(last - (unit / step - 1), 0, 1)
  let x = right - drum - (digits === 2 ? 1 : 0)
  let rest = Math.floor(v / unit), turn = carry
  const places = Math.max(1, String(rest + (carry > 0 ? 1 : 0)).length)
  within(c, x - wide * (places + 1), y - size * 0.62, wide * (places + 1), size * 1.24, () => {
    for (let k = 0; k < places; k++) {
      const digit = rest % 10
      const show = (d: number, dy: number, blank: boolean) => { if (!blank) write(c, String(d), x, y + dy, size, colour, 'right') }
      show(digit, turn * size * 1.1, rest === 0)
      if (turn > 0) show((digit + 1) % 10, (turn - 1) * size * 1.1, false)
      turn = digit === 9 ? turn : 0
      rest = Math.floor(rest / 10)
      x -= wide
    }
    if (sign) write(c, '-', x, y, size, colour, 'right')
  })
}

export const clock = (seconds: number, hours = true): string => {
  const s = Math.max(0, Math.round(seconds)), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60
  const two = (n: number) => String(n).padStart(2, '0')
  return hours ? `${h}:${two(m)}:${two(s % 60)}` : `${two(h ? h : m)}${h ? '+' : ':'}${two(h ? m : s % 60)}`
}
// bearing is a direction as three figures, north 360.
export const bearing = (angle: number): string => {
  const n = ((Math.round(angle / D) % 360) + 360) % 360
  return String(n === 0 ? 360 : n).padStart(3, '0')
}
export const decimals = (n: number, places: number): string => n.toFixed(places) // i18n-format-ok: the unit's own display
export const far = (metres: number): string => (metres / MILE < 99.95 ? decimals(metres / MILE, 1) : String(Math.round(metres / MILE)))
