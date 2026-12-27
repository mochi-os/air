// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The A-10C's helmet display (claude/plans/air-a10.md), a Scorpion: a cross where
// the pilot looks, the way they look over it and the jet's heading under it, its
// speed and heights either side, the horizon, and marks on the steerpoints and on
// the aircraft the link holds. Its field is 26 by 20 degrees (The Aviationist, 13
// December 2018). No photo open to us shows its symbols: what there is follows a
// simulator's manual, and every place and size is a guess.
import { tangents, type Attitude, type Kind, type Pen, type Vector } from './station'

const D = Math.PI / 180, FEET = 1 / 0.3048, KNOTS = 3600 / 1852
const t = (degrees: number) => Math.tan(degrees * D)
export const FIELD = { left: -t(13), right: t(13), bottom: -t(10), top: t(10) }

export interface Mark { toward: Vector; name: string; current: boolean } // unit, from the eye
export interface State {
  heading: number // rad, the jet's, magnetic
  variation: number // rad, + east
  airspeed: number // m/s
  altitude: number // m, by the altimeter's setting
  radar: number | null // m above the ground
  marks: Mark[] // the steerpoints
  contacts: { toward: Vector; kind: Kind; chosen: boolean }[]
}

const TEXT = t(0.5), SMALL = t(0.4)
const EDGE = { x: t(12), y: t(9.2) } // how near the field's edge anything is held
const HELD = t(7.6) // where the horizon stands once it is out of sight, clear of the headings
const LONG = t(6.4) // how far it runs either way, clear of the speed and the height
export const REACH = t(9) // how far from its middle its numbers stand
const SIZE = t(0.45) // half a mark

const turned = (radians: number) => String(Math.round(((radians / D) % 360 + 360) % 360) % 360).padStart(3, '0')
const inside = (x: number, y: number) => Math.abs(x) <= EDGE.x && Math.abs(y) <= EDGE.y

// dashed draws a line in pieces, a share of each drawn.
function dashed(on: Pen, x0: number, y0: number, x1: number, y1: number, piece: number, share: number): void {
  const long = Math.hypot(x1 - x0, y1 - y0), count = Math.max(1, Math.round(long / piece))
  for (let k = 0; k < count; k++) {
    const a = k / count, b = (k + share) / count
    on.line(x0 + (x1 - x0) * a, y0 + (y1 - y0) * a, x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)
  }
}

// horizon is the world's level as the head sees it: a line across the field, and
// dashed at the edge it left by once it is out of it.
function horizon(on: Pen, head: Attitude): void {
  const { forward, right, up } = head, over = Math.hypot(right.y, up.y)
  if (over < 1e-3) return // straight up or down there is none
  const x = right.y / over, y = up.y / over // the way up, on the glass
  const off = -forward.y / over // how far along it the level lies
  const shown = Math.abs(off) < HELD, at = shown ? off : Math.sign(off) * HELD, half = LONG
  const ends = [x * at - y * half, y * at + x * half, x * at + y * half, y * at - x * half] as const
  if (shown) on.line(...ends)
  else dashed(on, ...ends, t(1.6), 0.5)
}

export function draw(on: Pen, s: State, head: Attitude): void {
  const look = Math.atan2(head.forward.x, -head.forward.z) - s.variation
  for (const [x, y] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) on.line(x * t(0.2), y * t(0.2), x * t(0.75), y * t(0.75))
  on.text(turned(look), 0, t(8.4), TEXT, 'center', 0)
  on.text(turned(s.heading), 0, -t(8.9), TEXT, 'center', 0)
  on.text(String(Math.round(s.airspeed * KNOTS)), -t(7), 0, TEXT, 'right', 0)
  on.text(String(Math.round((s.altitude * FEET) / 10) * 10), t(7), 0, TEXT, 'left', 0)
  if (s.radar !== null) on.text(`${Math.round((s.radar * FEET) / 10) * 10}R`, t(7), -t(7.6), TEXT, 'left', 0)
  horizon(on, head)

  for (const mark of s.marks) {
    const at = tangents(head, mark.toward)
    if (at.ahead && inside(at.x, at.y)) {
      on.path([at.x - SIZE, at.y - SIZE, at.x + SIZE, at.y - SIZE, at.x + SIZE, at.y + SIZE, at.x - SIZE, at.y + SIZE, at.x - SIZE, at.y - SIZE])
      if (mark.current) on.dot(at.x, at.y, t(0.08))
      on.text(mark.name, at.x, at.y - SIZE - t(0.5), SMALL, 'center', 0)
    } else if (mark.current) {
      // the way to it from the cross: the whole part grows as the head looks further away
      const away = Math.acos(Math.max(-1, Math.min(1, dot(head.forward, mark.toward))))
      const x = dot(head.right, mark.toward), y = dot(head.up, mark.toward), long = Math.hypot(x, y) || 1, dx = x / long, dy = y / long
      const from = t(1), to = t(4), whole = from + (to - from) * (away / Math.PI)
      on.line(dx * from, dy * from, dx * whole, dy * whole)
      dashed(on, dx * whole, dy * whole, dx * to, dy * to, t(0.5), 0.5)
    }
  }
  for (const one of s.contacts) {
    const at = tangents(head, one.toward)
    if (!at.ahead || !inside(at.x, at.y)) continue
    if (one.kind === 'friend') on.ring(at.x, at.y, SIZE)
    else if (one.kind === 'hostile') on.path([at.x, at.y + SIZE, at.x + SIZE, at.y - SIZE, at.x - SIZE, at.y - SIZE, at.x, at.y + SIZE])
    else on.path([at.x, at.y + SIZE, at.x + SIZE, at.y, at.x, at.y - SIZE, at.x - SIZE, at.y, at.x, at.y + SIZE])
    if (one.chosen) on.ring(at.x, at.y, SIZE * 1.7)
  }
}

const dot = (a: Vector, b: Vector) => a.x * b.x + a.y * b.y + a.z * b.z
