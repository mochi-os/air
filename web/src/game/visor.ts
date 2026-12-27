// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-35's helmet display (claude/plans/air-f35.md, Decided 6): the jet has no
// head-up display, and its symbols are drawn on the pilot's visor wherever the
// head turns. The numbers ride with the head; the horizon, the ladder, the nose,
// the flight path, the targets and the weapon's symbols lie on the world. Where
// each stands and how large it is was measured on DVIDS 5529837, a Lockheed
// demonstrator whose ladder gives the scale. What that photo does not show is a
// guess and says so.
//
// Pure: the engine says how the jet flies and where the head points, and gives a
// pen. Places are the tangents of angles off the line of sight, x right and y
// up, so a focal length in pixels lays them on the screen over the world.

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852

export interface Vector { x: number; y: number; z: number }
// Pen draws on the visor. size is the font's (station.ts CAPITAL) and turn a rotation,
// radians anticlockwise.
export interface Pen {
  line(x0: number, y0: number, x1: number, y1: number): void
  ring(x: number, y: number, radius: number): void
  text(words: string, x: number, y: number, size: number, align: 'left' | 'center' | 'right', turn: number): void
}
// Head is the way the pilot looks: unit vectors in the world, y up.
export interface Head { forward: Vector; right: Vector; up: Vector }
export interface Contact {
  toward: Vector // unit, from the pilot's eye
  kind: 'friend' | 'unknown' | 'hostile'
  chosen: boolean // the one the weapons are pointed at
  range: number // m
  closure: number // m/s, + closing
}
export interface Weapon {
  name: string // as the visor writes it: "GUN", "AIM-9X", "AIM-120"
  count: number
  armed: boolean
  ready: boolean // a shot now would count: SHOOT
  toward: Vector | null // where the seeker looks, or where the gun's rounds will be; null for none
}
export interface State {
  nose: Vector // unit: the jet's own line
  path: Vector // unit: the way it flies through the world
  heading: number // rad, clockwise from north, as the tape reads (magnetic)
  airspeed: number // m/s calibrated
  groundspeed: number // m/s
  mach: number
  load: number // g
  peak: number // g: the most since it was last cleared
  alpha: number // rad
  altitude: number // m above the sea, by the altimeter's setting
  radar: number | null // m above the ground; null when the altimeter has none
  climb: number // m/s
  acceleration: number // g along the flight path
  thrust: number // the share of full dry thrust, 1.5 in full reheat
  landing: boolean // the gear is down
  weapon: Weapon | null
  contacts: Contact[]
  steer: { bearing: number; range: number; time: number } | null // to the steer point: rad, m, s
  warning: string // "" for none
}

// FIELD is half the display's field each way: 40 by 30 degrees (Lockheed's
// mission systems paper). ONSPEED is the approach's alpha.
export const FIELD = { x: Math.tan(20 * D), y: Math.tan(15 * D) }
export const ONSPEED = 13 * D

const t = (degrees: number) => Math.tan(degrees * D)
const dot = (a: Vector, b: Vector) => a.x * b.x + a.y * b.y + a.z * b.z

// place is where a world direction lies on the visor; ahead is false behind the
// eye, or so far aside that it has no place.
export function place(head: Head, to: Vector): { x: number; y: number; ahead: boolean } {
  const depth = dot(to, head.forward)
  if (depth < 0.05) return { x: 0, y: 0, ahead: false }
  return { x: dot(to, head.right) / depth, y: dot(to, head.up) / depth, ahead: true }
}
// inside says whether a place is in the field, by a margin.
export function inside(at: { x: number; y: number; ahead: boolean }, margin = 0): boolean {
  return at.ahead && Math.abs(at.x) <= FIELD.x - margin && Math.abs(at.y) <= FIELD.y - margin
}
// toward is the unit direction at an azimuth and elevation, rad: azimuth from +x
// toward +z.
function toward(azimuth: number, elevation: number): Vector {
  const c = Math.cos(elevation)
  return { x: c * Math.cos(azimuth), y: Math.sin(elevation), z: c * Math.sin(azimuth) }
}
// span draws the line between two directions.
function span(pen: Pen, head: Head, from: Vector, to: Vector): void {
  const a = place(head, from), b = place(head, to)
  if (a.ahead && b.ahead) pen.line(a.x, a.y, b.x, b.y)
}
// clip is a line's part inside the field, or null (Liang and Barsky's way).
export function clip(x0: number, y0: number, x1: number, y1: number): [number, number, number, number] | null {
  let low = 0, high = 1
  const dx = x1 - x0, dy = y1 - y0
  for (const [p, q] of [[-dx, x0 + FIELD.x], [dx, FIELD.x - x0], [-dy, y0 + FIELD.y], [dy, FIELD.y - y0]]) {
    if (p === 0) {
      if (q < 0) return null
      continue
    }
    const r = q / p
    if (p < 0) low = Math.max(low, r)
    else high = Math.min(high, r)
    if (low > high) return null
  }
  return [x0 + dx * low, y0 + dy * low, x0 + dx * high, y0 + dy * high]
}

const TEXT = t(0.47), LARGE = t(0.7), SMALL = t(0.42)

function box(pen: Pen, x: number, y: number, wide: number, high: number): void {
  pen.line(x - wide, y - high, x + wide, y - high)
  pen.line(x + wide, y - high, x + wide, y + high)
  pen.line(x + wide, y + high, x - wide, y + high)
  pen.line(x - wide, y + high, x - wide, y - high)
}
const digits = (value: number, width: number) => String(value).padStart(width, '0')

// tape is the jet's heading across the top, 10 degrees of it to 1.77 of the
// visor, the value boxed over the middle.
function tape(pen: Pen, heading: number): void {
  const top = t(6.97), scale = 1.77 / 10
  const now = ((heading / D) % 360 + 360) % 360
  for (let k = Math.ceil((now - 14) / 5); k * 5 <= now + 14; k++) {
    const x = t((k * 5 - now) * scale)
    if (k % 2) pen.line(x, top - t(0.72), x, top - t(0.8))
    else {
      pen.line(x, top - t(0.45), x, top - t(0.8))
      if (Math.abs(x) > t(1.15)) pen.text(digits((((k * 5) / 10) % 36 + 36) % 36, 2), x, top, TEXT, 'center', 0)
    }
  }
  box(pen, 0, top, t(0.67), t(0.48))
  pen.text(digits(Math.round(now) % 360, 3), 0, top, TEXT, 'center', 0)
  pen.line(0, top - t(0.48), 0, top - t(1.15))
}

// ladder is the horizon, across the whole field wherever the head points, and a
// bar every 5 degrees about the flight path's own bearing: solid above and
// dashed below, their ends turned toward the horizon, numbered under the left.
function ladder(pen: Pen, head: Head, path: Vector): void {
  const look = Math.atan2(head.forward.z, head.forward.x), steps = 12, wide = 60 * D
  for (let i = 0; i < steps; i++) span(pen, head, toward(look - wide + (2 * wide * i) / steps, 0), toward(look - wide + (2 * wide * (i + 1)) / steps, 0))
  if (Math.hypot(path.x, path.z) < 0.02) return
  const bearing = Math.atan2(path.z, path.x)
  const across = { x: -Math.sin(bearing), y: 0, z: Math.cos(bearing) }
  for (let step = -17; step <= 17; step++) {
    if (!step) continue
    const middle = toward(bearing, step * 5 * D)
    const centre = place(head, middle)
    if (!inside(centre, -t(3)) || (Math.abs(centre.x) < t(4.5) && centre.y > t(5.4) && centre.y < t(8.2))) continue // none through the heading's tape
    const sign = Math.sign(step)
    const rise = toward(bearing, step * 5 * D + Math.PI / 2)
    const at = (out: number, up: number): Vector => ({ x: middle.x + across.x * out + rise.x * up, y: middle.y + rise.y * up, z: middle.z + across.z * out + rise.z * up })
    for (const side of [-1, 1]) {
      const inner = t(0.8) * side, outer = t(2.4) * side
      if (sign > 0) span(pen, head, at(inner, 0), at(outer, 0))
      else for (let i = 0; i < 4; i++) span(pen, head, at(inner + ((outer - inner) * i) / 4, 0), at(inner + ((outer - inner) * (i + 0.6)) / 4, 0))
      span(pen, head, at(outer, 0), at(outer, -sign * t(0.35)))
    }
    const note = place(head, at(-t(1.95), -t(0.42)))
    if (!inside(note, TEXT)) continue
    const turn = Math.atan2(dot(across, head.up), dot(across, head.right))
    pen.text(String(Math.abs(step * 5)), note.x, note.y, TEXT, 'center', turn)
  }
}

// waterline is the W at the nose, its wings level with the jet's own.
function waterline(pen: Pen, x: number, y: number): void {
  const points = [[-0.77, 0], [-0.35, 0], [-0.17, -0.2], [0, 0.35], [0.17, -0.2], [0.35, 0], [0.77, 0]]
  for (let i = 1; i < points.length; i++) pen.line(x + t(points[i - 1][0]), y + t(points[i - 1][1]), x + t(points[i][0]), y + t(points[i][1]))
}

// marker is the flight path's: a circle with wings and a fin. With the gear down
// a bracket stands at its left, its middle level with the wings on speed and
// lower as the jet flies slow. The caret beside it stands above the wing as the
// jet gathers speed and below as it loses it. The bracket's and the caret's
// scales are guessed.
function marker(pen: Pen, s: State, x: number, y: number): void {
  const r = t(0.53)
  pen.ring(x, y, r)
  pen.line(x - r, y, x - r * 2, y)
  pen.line(x + r, y, x + r * 2, y)
  pen.line(x, y + r, x, y + r * 1.7)
  const caret = y + t(Math.max(-2, Math.min(2, s.acceleration * 4))), left = x - r * 2.4
  pen.line(left, caret, left - t(0.3), caret + t(0.18))
  pen.line(left - t(0.3), caret + t(0.18), left - t(0.3), caret - t(0.18))
  pen.line(left - t(0.3), caret - t(0.18), left, caret)
  if (!s.landing) return
  const middle = y - Math.max(-4 * D, Math.min(4 * D, s.alpha - ONSPEED)) * 0.5, edge = x - r * 4.6, half = t(1)
  pen.line(edge, middle - half, edge, middle + half)
  for (const at of [-half, 0, half]) pen.line(edge, middle + at, edge + t(0.3), middle + at)
}

// blocks is what rides with the head: speed and what goes with it at the left,
// height at the right, the weapon at the lower left and the steer point at the
// lower right.
function blocks(pen: Pen, s: State): void {
  const left = t(-6.7), right = t(6.5), level = t(-2.3)
  box(pen, left, level, t(1.15), t(0.6))
  pen.text(String(Math.round(s.airspeed * KNOTS)), left, level, LARGE, 'center', 0)
  const rows = [['GS', String(Math.round(s.groundspeed * KNOTS))], ['M', s.mach.toFixed(2)], ['G', s.load.toFixed(1)], ['α', (s.alpha / D).toFixed(1)], ['', s.peak.toFixed(1)]] // i18n-format-ok: the jet's own display
  rows.forEach(([name, value], i) => {
    const y = t(-4.63 - 0.72 * i)
    if (name) pen.text(name, t(-7.6), y, TEXT, 'left', 0)
    pen.text(value, t(-5.7), y, TEXT, 'right', 0)
  })
  box(pen, right, level, t(1.15), t(0.6))
  pen.text(String(Math.round((s.altitude * FEET) / 10) * 10), right, level, LARGE, 'center', 0)
  const climb = Math.round((s.climb * FEET * 60) / 10) * 10
  pen.text(String(Math.max(-9999, Math.min(9999, climb))), t(7.5), t(-4.6), TEXT, 'right', 0)
  if (s.radar !== null) pen.text(`R ${Math.round((s.radar * FEET) / 10) * 10}`, t(7.5), t(-5.5), TEXT, 'right', 0)
  // the bar beside the height: thrust from its foot, a mark at full dry (guessed
  // to be thrust: the photo does not name it)
  const foot = t(-5.05), head = t(-1.84), bar = t(3.6), share = Math.max(0, Math.min(1, s.thrust / 1.5))
  pen.line(bar, foot, bar, head)
  pen.line(bar, head, bar + t(0.15), head)
  pen.line(bar - t(0.15), foot + (head - foot) / 1.5, bar, foot + (head - foot) / 1.5)
  if (share > 0) {
    const top = foot + (head - foot) * share
    pen.line(bar, foot, bar + t(0.35), foot)
    pen.line(bar + t(0.35), foot, bar + t(0.35), top)
    pen.line(bar + t(0.35), top, bar, top)
  }
  if (s.weapon) {
    pen.text(s.weapon.name === 'GUN' ? 'GUN' : 'AA', t(-5.4), t(-9.7), SMALL, 'left', 0)
    pen.text(`${s.weapon.count} ${s.weapon.name}`, t(-5.4), t(-10.25), SMALL, 'left', 0)
    pen.text(s.weapon.armed ? 'ARM' : 'SAFE', t(-4.4), t(-10.8), SMALL, 'left', 0)
  }
  if (s.steer) {
    const bearing = ((Math.round(s.steer.bearing / D) % 360) + 360) % 360, time = Math.max(0, Math.min(359999, Math.round(s.steer.time)))
    pen.text(digits(bearing, 3), t(5.1), t(-8.1), SMALL, 'left', 0)
    pen.text((s.steer.range * MILES).toFixed(s.steer.range * MILES < 10 ? 1 : 0), t(7.2), t(-8.1), SMALL, 'right', 0) // i18n-format-ok: the jet's own display
    pen.text(`${digits(Math.floor(time / 3600), 2)}:${digits(Math.floor(time / 60) % 60, 2)}:${digits(time % 60, 2)}`, t(5.1), t(-8.75), SMALL, 'left', 0)
  }
  if (s.warning) pen.text(s.warning, 0, t(-3.4), LARGE, 'center', 0)
}

// contact is another aircraft: a circle for a friend, a square not known, a
// diamond for a hostile, larger for the one chosen, whose bearing, range and
// closure stand at its right as the photo has them. The chosen one outside the
// field is held at its edge, with a line from the middle toward it and how many
// degrees off it lies. The shapes are guessed.
function contact(pen: Pen, head: Head, c: Contact): void {
  const at = place(head, c.toward), size = t(c.chosen ? 0.6 : 0.3)
  if (inside(at, size)) {
    if (c.kind === 'friend') pen.ring(at.x, at.y, size)
    else if (c.kind === 'unknown') box(pen, at.x, at.y, size, size)
    else {
      pen.line(at.x - size, at.y, at.x, at.y + size)
      pen.line(at.x, at.y + size, at.x + size, at.y)
      pen.line(at.x + size, at.y, at.x, at.y - size)
      pen.line(at.x, at.y - size, at.x - size, at.y)
    }
    if (!c.chosen) return
    const x = at.x + t(1.5) // clear of the seeker's circle
    if (x > FIELD.x - t(2)) return
    pen.text((c.range * MILES).toFixed(c.range * MILES < 10 ? 1 : 0), x, at.y + t(0.3), SMALL, 'left', 0) // i18n-format-ok: the jet's own display
    pen.text(String(Math.round(c.closure * KNOTS)), x, at.y - t(0.3), SMALL, 'left', 0)
    return
  }
  if (!c.chosen) return
  const x = dot(c.toward, head.right), y = dot(c.toward, head.up), off = Math.hypot(x, y)
  const ux = off > 1e-6 ? x / off : 1, uy = off > 1e-6 ? y / off : 0
  pen.line(ux * t(1), uy * t(1), ux * t(3), uy * t(3))
  pen.line(ux * t(3), uy * t(3), ux * t(2.6) - uy * t(0.25), uy * t(2.6) + ux * t(0.25))
  pen.line(ux * t(3), uy * t(3), ux * t(2.6) + uy * t(0.25), uy * t(2.6) - ux * t(0.25))
  pen.text(String(Math.round(Math.acos(Math.max(-1, Math.min(1, dot(c.toward, head.forward)))) / D)), ux * t(3.7), uy * t(3.7), TEXT, 'center', 0)
}

// weapon is what the round or the gun shows on the world: the AIM-9X's seeker
// circle, broken until a shot would count, or the gun's pipper, a dot in a
// circle where its rounds will be. Their sizes are guessed.
function weapon(pen: Pen, head: Head, w: Weapon): void {
  if (!w.toward) return
  const at = place(head, w.toward)
  if (!inside(at, t(0.4))) return
  if (w.name === 'GUN') {
    pen.ring(at.x, at.y, t(0.75))
    pen.ring(at.x, at.y, t(0.06))
  } else if (w.ready) pen.ring(at.x, at.y, t(1.25))
  else for (let i = 0; i < 12; i++) {
    const a = (i * Math.PI) / 6, b = a + Math.PI / 12, r = t(1.25)
    pen.line(at.x + r * Math.cos(a), at.y + r * Math.sin(a), at.x + r * Math.cos(b), at.y + r * Math.sin(b))
  }
  if (w.ready) pen.text('SHOOT', at.x, at.y + t(1.7), TEXT, 'center', 0)
}

// draw puts the whole display on the visor, every line cut at the field's edge.
export function draw(on: Pen, s: State, head: Head): void {
  const pen: Pen = {
    line(x0, y0, x1, y1) {
      const cut = clip(x0, y0, x1, y1)
      if (cut) on.line(...cut)
    },
    ring: (x, y, radius) => on.ring(x, y, radius),
    text: (words, x, y, size, align, turn) => on.text(words, x, y, size, align, turn),
  }
  tape(pen, s.heading)
  ladder(pen, head, s.path)
  const nose = place(head, s.nose), path = place(head, s.path)
  if (inside(nose, t(0.8))) waterline(pen, nose.x, nose.y)
  if (inside(path, t(0.6))) marker(pen, s, path.x, path.y)
  for (const c of s.contacts) contact(pen, head, c)
  if (s.weapon) weapon(pen, head, s.weapon)
  blocks(pen, s)
}
