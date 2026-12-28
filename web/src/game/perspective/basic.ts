// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The plain flight instruments: an attitude and two tapes with nothing else on
// them, as the standby flight display and Safe Return show them (190-02955-03
// Rev A, figure 1-20 and page 698). Places are the display's own dots.

import { type Context } from '../garmin/map'
import type { Flight } from './flight'
import { clamp, counter, D, INK, line, shape, within, write } from './paint'

export interface Area { x: number; y: number; w: number; h: number }
export interface Horizon { x: number; y: number; degree: number; radius: number; size: number; fives?: boolean; foot?: number } // where the aircraft stands, dots a degree, the roll arc's radius, how large its marks are, and the lowest the pitch marks reach

export function attitude(c: Context, f: Flight, a: Area, o: Horizon): void {
  const pitch = f.pitch / D, { x, y, degree, radius, size: s } = o
  within(c, a.x, a.y, a.w, a.h, () => {
    c.save()
    c.translate(x, y)
    c.rotate(-f.roll)
    const at = clamp(pitch * degree, a.y - y + 28, a.y + a.h - y - 28) // a strip of the lost half stays, to show which way is level
    c.translate(0, at)
    const sky = c.createLinearGradient(0, -230 * s, 0, 0), ground = c.createLinearGradient(0, 0, 0, 230 * s)
    sky.addColorStop(0, '#1c3e94'); sky.addColorStop(0.5, '#1f55b8'); sky.addColorStop(1, '#6d8fd8')
    ground.addColorStop(0, '#ab4a20'); ground.addColorStop(1, '#3a2e29')
    c.fillStyle = sky
    c.fillRect(-1600, -2400, 3200, 2400)
    c.fillStyle = ground
    c.fillRect(-1600, 0, 3200, 2400)
    c.translate(0, pitch * degree - at)
    line(c, [[-1600, 0], [1600, 0]], INK.white, 2)
    c.restore()
    // the pitch marks, inside the arc
    within(c, x - 125 * s, y - radius + 34 * s, 250 * s, (o.foot ?? a.y + a.h) - y + radius - 34 * s, () => {
      c.translate(x, y)
      c.rotate(-f.roll)
      c.translate(0, pitch * degree)
      for (let k = -36; k <= 36; k++) {
        const d = k * 2.5, whole = d % 10 === 0, half = d % 5 === 0
        if (!k || Math.abs(d - pitch) > 32) continue
        const w = (whole ? 77 : half ? 39 : 18) * s
        line(c, [[-w, -d * degree], [w, -d * degree]], INK.white, 2)
        if (whole || (half && o.fives)) for (const side of [-1, 1]) write(c, String(Math.abs(d)), side * (w + 7 * s), -d * degree, 24 * s, INK.white, side < 0 ? 'right' : 'left')
      }
    })
    c.save()
    c.translate(x, y)
    c.save()
    c.rotate(-f.roll)
    c.beginPath(); c.arc(0, 0, radius, -Math.PI / 2 - 60 * D, -Math.PI / 2 + 60 * D); c.strokeStyle = INK.white; c.lineWidth = 2; c.stroke()
    for (const t of [-60, -45, -30, -20, -10, 10, 20, 30, 45, 60]) {
      const long = radius + (t % 30 ? 10 : 23) * s, sine = Math.sin(t * D), cosine = -Math.cos(t * D)
      line(c, [[radius * sine, radius * cosine], [long * sine, long * cosine]], INK.white, 2)
    }
    shape(c, [[0, -radius], [10 * s, -radius - 19 * s], [-10 * s, -radius - 19 * s]], INK.white)
    c.restore()
    shape(c, [[0, -radius + 2], [9 * s, -radius + 18 * s], [-9 * s, -radius + 18 * s]], INK.white)
    const slip = clamp(f.slip / 0.1, -1, 1) * 14 * s
    shape(c, [[slip - 11 * s, -radius + 21 * s], [slip + 11 * s, -radius + 21 * s], [slip + 13 * s, -radius + 28 * s], [slip - 13 * s, -radius + 28 * s]], INK.white)
    for (const side of [-1, 1]) {
      shape(c, [[0, 0], [side * 142 * s, 40 * s], [side * 110 * s, 40 * s]], '#f2dc2e', INK.black, 1)
      shape(c, [[0, 0], [side * 110 * s, 40 * s], [side * 96 * s, 36 * s]], '#8f8424')
    }
    c.restore()
    for (const [from, to] of [[a.x, a.x + 62 * s], [a.x + a.w, a.x + a.w - 62 * s]]) shape(c, [[from, y - 6 * s], [to, y - 6 * s], [to + (from < to ? 5 : -5) * s, y], [to, y + 6 * s], [from, y + 6 * s]], '#f2dc2e', INK.black, 1)
  })
}

export interface Tape { minor: number; major: number; high: number; size: number; right: boolean; least?: number; roll: number; blank?: boolean; bands?: readonly [number, number, string][] } // what a mark and a figure stand for, dots a unit, the figures' size, whether it stands to the right of the attitude, and the step its last figures roll by
export function tape(c: Context, a: Area, level: number, value: number, o: Tape): void {
  const { x, y, w, h } = a, s = o.size / 24, edge = o.right ? x : x + w, in_ = o.right ? 1 : -1
  c.fillStyle = '#23282a'
  c.fillRect(x, y, w, h)
  within(c, x, y, w, h, () => {
    const far = Math.max(level - y, y + h - level) / o.high, at = (n: number) => level + (value - n) * o.high
    for (const [from, to, colour] of o.bands ?? []) { c.fillStyle = colour; c.fillRect(edge - (o.right ? 0 : 6), at(to), 6, at(from) - at(to)) }
    for (let k = Math.ceil((value - far - o.major) / o.minor); k * o.minor <= value + far + o.major; k++) {
      const n = k * o.minor, whole = Math.abs(n / o.major - Math.round(n / o.major)) < 1e-6
      if (n < (o.least ?? -Infinity)) continue
      line(c, [[edge, at(n)], [edge + in_ * (whole ? 18 : 11) * s, at(n)]], INK.white, 2)
      if (whole) write(c, String(Math.round(n)), o.right ? x + w - 8 * s : x + w - 24 * s, at(n), o.size, INK.white, 'right')
    }
  })
  // the reading, its last figures rolling
  const right = x + w - (o.right ? 6 : 15) * s, drum = o.size * (o.roll === 1 ? 0.78 : 1.3), left = o.right ? x + 14 * s : x + 2, high = 25 * s, tall = 39 * s
  shape(c, [[left, level - high], [right - drum, level - high], [right - drum, level - tall], [right + 4 * s, level - tall], [right + 4 * s, level + tall], [right - drum, level + tall], [right - drum, level + high], [left, level + high]], INK.black, INK.white, 1.4)
  if (o.blank) write(c, '---', right - 2, level, o.size * 1.2, INK.white, 'right')
  else counter(c, value, right, level, o.size * 1.25, o.roll, INK.white, tall * 2 - 4)
}
