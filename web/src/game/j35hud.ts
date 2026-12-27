// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The naval J-35's head-up display (claude/plans/air-j35.md, The detailed cockpit): a
// guess, no picture of the real one being known. The heading along the top, the speed
// at the left and the height at the right, in km/h and metres, and the horizon, the
// pitch lines, the flight path and the target laid on the world itself. Its few words
// are letters in either language, as a collimated glass writes strokes and not
// characters.
//
// Pure: places are the tangents of angles off the jet's own line, x right and y up
// (station.ts Pen), and the engine cuts them at FIELD's edges.
import { launch, word } from './j35screens'
import { CAPITAL, tangents, type Field, type Flight, type Pen } from './station'

const D = Math.PI / 180
const t = (angle: number) => Math.tan(angle * D)
const within = (v: number, low: number, high: number) => Math.min(Math.max(v, low), high)
const whole = (v: number) => String(Math.round(v) || 0)
const fixed = (v: number, places: number) => v.toFixed(places) // i18n-format-ok: the jet's own display

// FIELD is what the combiner's glass covers from the pilot's eye, as built.
export const FIELD: Field = { left: t(-12.4), right: t(12.4), bottom: t(-13.2), top: t(6) }
// CLEAR is the part of it nothing stands in front of from there, corner by corner in
// degrees: the frame's braces cross the glass's bottom corners. Measured on the model
// as built, and kept a little inside it.
export const CLEAR: readonly (readonly [number, number])[] = [
  [7, 5.4], [9.5, 4.4], [11.4, 2.5], [12.3, 0], [12.2, -4], [11.4, -7.3], [10.5, -8.9], [5.4, -12.4],
  [-5.4, -12.4], [-10.5, -8.9], [-11.4, -7.3], [-12.2, -4], [-12.3, 0], [-11.4, 2.5], [-9.5, 4.4], [-7, 5.4],
]
const SIZE = t(0.62) // the letters' size: a capital stands 0.43 degrees high
// LEGIBLE is how the HUD view enlarges it, about the jet's own line.
export const LEGIBLE = { letter: SIZE * CAPITAL, middle: 0 }

const NAMES: Readonly<Record<string, string>> = { pl15: 'PL15', pl10: 'PL10', yj83k: 'YJ83' }
const MODES = { navigation: 'NAV', missile: 'AA', gun: 'GUN', ground: 'AS' } as const

// visible says whether a place, in tangents, is in that part.
export const visible = (x: number, y: number) =>
  CLEAR.every(([ax, ay], k) => {
    const [bx, by] = CLEAR[(k + 1) % CLEAR.length]
    return (t(bx) - t(ax)) * (y - t(ay)) - (t(by) - t(ay)) * (x - t(ax)) <= 0
  })

// cut is the part of a line between two places inside a box, or null.
function cut([ax, ay]: readonly number[], [bx, by]: readonly number[], left: number, bottom: number, right: number, top: number): [number, number, number, number] | null {
  let from = 0, to = 1
  for (const [run, room] of [[ax - bx, ax - left], [bx - ax, right - ax], [ay - by, ay - bottom], [by - ay, top - ay]]) {
    if (run < 0) from = Math.max(from, room / run)
    else if (run > 0) to = Math.min(to, room / run)
    else if (room < 0) return null
  }
  return from < to ? [ax + (bx - ax) * from, ay + (by - ay) * from, ax + (bx - ax) * to, ay + (by - ay) * to] : null
}

// draw puts the whole display on the glass. The pen draws it scale times larger than
// life, so that what lies on the world is brought in by as much.
export function draw(on: Pen, f: Flight, scale = 1): void {
  const write = (words: string, x: number, y: number, align: 'left' | 'center' | 'right' = 'left', size = SIZE) => on.text(words, t(x), t(y), size, align, 0)
  const line = (...points: number[]) => on.path(points.map(t))
  const box = (x: number, y: number, w: number, h: number) => line(x - w, y - h, x + w, y - h, x + w, y + h, x - w, y + h, x - w, y - h)

  // the heading, a third of its true scale
  const compass = (f.heading - f.variation) / D, close = (v: number) => (v - compass) * 0.32
  for (let n = Math.ceil((compass - 15) / 5); n * 5 <= compass + 15; n++) {
    line(close(n * 5), 4.1, close(n * 5), n % 2 ? 4.35 : 4.6)
    if (n % 2 === 0) write(String((((n / 2) % 36) + 36) % 36).padStart(2, '0'), close(n * 5), 5.1, 'center', SIZE * 0.85)
  }
  line(-0.25, 3.6, 0, 4, 0.25, 3.6)
  if (f.steer) {
    const at = within(close(compass + ((((f.steer.bearing - f.heading) / D + 540) % 360) - 180)), -4.8, 4.8)
    line(at - 0.25, 4.02, at + 0.25, 4.02)
    line(at, 4.02, at, 3.7)
  }

  // the speed, the height and what goes with each
  write(whole(f.airspeed * 3.6), -7.4, 0, 'right', SIZE * 1.15)
  box(-8.7, 0, 1.6, 0.62)
  write(whole(f.altitude), 10.4, 0, 'right', SIZE * 1.15)
  box(9, 0, 1.7, 0.62)
  if (f.radar !== null) write(`R ${whole(f.radar)}`, 10.4, -1.4, 'right')
  write(`${f.climb > 0 ? '+' : ''}${whole(f.climb)}`, 10.4, 1.4, 'right')
  write(`M ${fixed(f.mach, 2)}`, -10.2, -1.5)
  write(`G ${fixed(f.load, 1)}`, -10.2, -2.6)
  write(`A ${fixed(f.alpha / D, 1)}`, -10.2, -3.7)
  write(MODES[f.mode], -10.2, -6.8)
  if (f.autopilot.on) write('AP', -10.2, -5.6)
  if (f.autopilot.throttle) write('AT', -8.4, -5.6)
  if (f.steer) {
    write(`W${f.steer.number}`, 7.8, -5.6)
    write(`${f.steer.range < 99500 ? fixed(f.steer.range / 1000, 1) : whole(f.steer.range / 1000)} KM`, 10.4, -6.8, 'right')
  }

  // the horizon and the pitch lines on the world, sliding sideways to stand about the
  // flight path, and the flight path itself
  const way = f.path && tangents(f.body, f.path), path = way && way.ahead ? { x: way.x / scale, y: way.y / scale } : null
  const c = Math.cos(f.roll), s = Math.sin(f.roll), slide = path && f.mode !== 'gun' ? within(path.x * c + path.y * s, -t(2.2), t(2.2)) : 0
  const world = (x: number, y: number): [number, number] => [(slide + x) * c - y * s, (slide + x) * s + y * c]
  // they keep to the middle: clear of the words down either side, of the shot's reach, and
  // of the heading above and the cue below, but for a horizon that lies there itself
  const side = t(7), reach = f.mode !== 'navigation' && f.zone ? t(6.3) : side, head = t(3.3), foot = t(-9.4)
  const pitch = f.pitch / D
  for (let step = Math.ceil((pitch - 16 * scale) / 5); step * 5 <= pitch + 16 * scale; step++) {
    const v = step * 5, at = t(v - pitch) / scale
    if (Math.abs(v) > 90 || (v && (world(0, at)[1] > t(2.8) || world(0, at)[1] < t(-8.6)))) continue // clear of the heading and the foot's words
    const middle = world(0, at)[1], top = v || middle < head ? head : FIELD.top, bottom = v || middle > foot ? foot : FIELD.bottom
    const rung = (x0: number, y0: number, x1: number, y1: number) => {
      const seen = cut(world(x0, y0), world(x1, y1), -side, bottom, reach, top)
      if (seen) on.line(...seen)
    }
    for (const a of [-1, 1]) {
      if (!v) rung(a * t(1.4), at, a * t(5), at)
      else if (v > 0) rung(a * t(1.4), at, a * t(4), at)
      else for (let k = 0; k < 3; k++) rung(a * t(1.4 + k * 0.95), at, a * t(2.1 + k * 0.95), at)
      if (!v) continue
      rung(a * t(4), at, a * t(4), at - Math.sign(v) * t(0.4))
      const [x, y] = world(a * t(4.9), at), room = t(0.3)
      if (x > room - side && x < reach - room && y > foot + room && y < head - room) on.text(whole(Math.abs(v)), x, y, SIZE * 0.8, 'center', f.roll)
    }
  }
  if (path) {
    on.ring(path.x, path.y, t(0.45))
    on.line(path.x - t(1.2), path.y, path.x - t(0.45), path.y)
    on.line(path.x + t(0.45), path.y, path.x + t(1.2), path.y)
    on.line(path.x, path.y + t(0.45), path.x, path.y + t(0.95))
    if (f.director && f.mode === 'navigation') {
      const at = { x: path.x + within(f.director.roll, -0.5, 0.5) * 0.12, y: path.y + within(f.director.pitch / scale, -t(6), t(6)) }
      on.ring(at.x, at.y, t(0.2))
    }
  }
  // the jet's own line
  line(-0.9, 0, -0.35, 0, 0, -0.35, 0.35, 0, 0.9, 0)

  if (f.landing) {
    // the beam's lines, off the flight path or the jet's line
    const at = path ?? { x: 0, y: 0 }, x = at.x - within(f.landing.across, -3 * D, 3 * D) * 0.8, y = at.y - within(f.landing.up, -D, D) * 2.4
    on.line(x, at.y - t(2), x, at.y + t(2))
    on.line(at.x - t(2), y, at.x + t(2), y)
  }

  if (f.mode === 'navigation' || !f.weapon) return
  const round = `${NAMES[f.weapon.name] ?? f.weapon.name.toUpperCase()} ${f.weapon.count}`
  write(round, -10.2, -8)
  if (!f.armed) line(-10.3, -8, -10.2 + 0.37 * round.length, -8) // struck through, to its end, while the master switch is safe
  const target = f.target, seen = target && tangents(f.body, target.toward)
  if (target && seen) {
    const x = seen.x / scale, y = seen.y / scale, half = t(0.8)
    if (seen.ahead && [-half, half].every((across) => [-half, half].every((up) => visible(x + across, y + up)))) {
      on.path([x - half, y - half, x + half, y - half, x + half, y + half, x - half, y + half, x - half, y - half])
      if (target.kind === 'friend') on.path([x - half, y - half, x + half, y + half])
    } else {
      // off the glass: a line from the jet's own the way to turn
      const turn = Math.atan2(seen.y, seen.x)
      on.line(Math.cos(turn) * t(1.2), Math.sin(turn) * t(1.2), Math.cos(turn) * t(3.4), Math.sin(turn) * t(3.4))
      write(whole(Math.acos(within((seen.ahead ? 1 : -1) / Math.hypot(1, seen.x, seen.y), -1, 1)) / D), 0, -1.6, 'center')
    }
    write(`${fixed(target.range / 1000, 1)} KM`, 10.4, -8, 'right')
  }
  const aim = f.weapon.toward && tangents(f.body, f.weapon.toward)
  if (aim && aim.ahead && f.mode === 'missile') on.ring(aim.x / scale, aim.y / scale, t(1.6))
  if (f.zone && target && f.zone.most > 0) {
    // the shot's reach up the right side, and the target's mark on it
    const top = f.zone.most * 1.25, up = (m: number) => -8.4 + 5.6 * within(m / top, 0, 1)
    line(7, -8.4, 7, -2.8)
    for (const m of [f.zone.least, f.zone.sure, f.zone.most]) line(7, up(m), 7.4, up(m))
    const at = up(target.range)
    line(6.5, at + 0.25, 6.95, at, 6.5, at - 0.25)
    if (f.zone.least > target.range) {
      line(-2.4, -2.4, 2.4, 2.4)
      line(-2.4, 2.4, 2.4, -2.4)
    }
  }
  const cue = launch(f)
  if (f.armed && f.weapon.ready && Math.floor(f.time * 4) % 2 === 0) write('SHOOT', 0, -10.6, 'center', SIZE * 1.3)
  else if (f.armed && !f.weapon.ready && cue) write(word('english', cue), 0, -10.6, 'center', SIZE * 1.3)
}
