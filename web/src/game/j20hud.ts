// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The J-20's head-up display (claude/plans/air-j20.md, Cockpit): the heading
// along the top, the speed at the left and the height at the right in kilometres
// an hour and metres, and the horizon, the pitch lines, the flight path and the
// target laid on the world itself.
//
// Its symbols are a guess. The unit itself is well photographed - one large
// single combiner on a box let into the hood - but no picture open to us shows
// what it writes, and no source gives its field of view; the nearest material is
// a J-10C recording where the broadcaster blurred the speed and the height
// (tools/j20/references/research/cockpit.md, section 2). Chinese sources call it
// both diffractive and holographic and number its generation both second and
// third, so none of that is leaned on here. The units follow Chinese practice
// and are not a measurement (cockpit.md, section 9).
//
// FIELD and CLEAR are measured, on the model as built: the glass's own corners
// seen from the design eye (cockpit.combiner and cockpit.eye), less its two lower
// corners, which the clamps that hold it cover (tools/j20/cockpit.py display). The
// points file's cockpit.window does not say so: it looks only down the glass's
// middle and out where it is widest.
//
// Pure: places are the tangents of angles off the jet's own line, x right and y
// up (station.ts Pen), and the engine cuts them at FIELD's edges.
import { cue, store } from './j20screens'
import { CAPITAL, tangents, type Field, type Flight, type Pen } from './station'

const D = Math.PI / 180
const t = (angle: number) => Math.tan(angle * D)
const within = (v: number, low: number, high: number) => Math.min(Math.max(v, low), high)
const whole = (v: number) => String(Math.round(v) || 0)
const fixed = (v: number, places: number) => v.toFixed(places) // i18n-format-ok: the jet's own display

// FIELD is what the combiner covers from the design eye, as built: its own
// corners, measured off cockpit.combiner and cockpit.eye, which j20screens.test.ts
// holds it to.
export const FIELD: Field = { left: t(-12.53), right: t(12.52), bottom: t(-12.95), top: t(6.3) }

// CLEAR is what of the glass can be seen from there, corner by corner in degrees:
// its own outline, held a little inside it, cut across at the clamps.
export const CLEAR: readonly (readonly [number, number])[] = [
  [0, 5.8], [3.3, 6.0], [6.5, 5.9], [9.4, 4.8], [11.2, 2.3], [12.2, -0.4], [12.1, -3.4], [11.9, -4.6], [10.2, -7.2], [8.6, -9.55], [6.4, -11.5], [5.1, -12.6],
  [-5.1, -12.6], [-6.4, -11.5], [-8.6, -9.55], [-10.2, -7.2], [-11.9, -4.6], [-12.2, -2.6], [-12.1, 0.3], [-10.9, 3.0], [-8.8, 5.2], [-5.7, 6.0], [-2.5, 5.9],
]

const SIZE = t(0.62) // the letters': a capital stands 0.43 degrees high
// LEGIBLE is how the head-up view enlarges it, about the jet's own line.
export const LEGIBLE = { letter: SIZE * CAPITAL, middle: 0 }

const MODES = { navigation: 'NAV', missile: 'A/A', gun: 'GUN', ground: 'A/S' } as const

// visible says whether a place, in tangents, lies on the clear part.
export const visible = (x: number, y: number): boolean =>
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

// draw puts the whole display on the glass. The pen draws it scale times larger
// than life, so what lies on the world is brought in by as much. Its few words
// are Latin letters in either language, as a collimated glass writes strokes and
// not characters.
export function draw(on: Pen, f: Flight, scale = 1): void {
  const write = (words: string, x: number, y: number, align: 'left' | 'center' | 'right' = 'left', size = SIZE) => on.text(words, t(x), t(y), size, align, 0)
  const line = (...points: number[]) => on.path(points.map(t))
  const box = (x: number, y: number, w: number, h: number) => line(x - w, y - h, x + w, y - h, x + w, y + h, x - w, y + h, x - w, y - h)

  // the heading along the top, a third of its true scale
  const compass = (f.heading - f.variation) / D, close = (v: number) => (v - compass) * 0.32
  for (let n = Math.ceil((compass - 15) / 5); n * 5 <= compass + 15; n++) {
    line(close(n * 5), 4.0, close(n * 5), n % 2 ? 4.25 : 4.5)
    if (n % 2 === 0) write(String((((n / 2) % 36) + 36) % 36).padStart(2, '0'), close(n * 5), 5.0, 'center', SIZE * 0.85)
  }
  line(-0.25, 3.5, 0, 3.9, 0.25, 3.5)
  if (f.steer) {
    // the leg's own heading, where it falls under the scale
    const at = within(close(compass + ((((f.steer.bearing - f.heading) / D + 540) % 360) - 180)), -4.7, 4.7)
    line(at - 0.25, 3.92, at + 0.25, 3.92)
    line(at, 3.92, at, 3.6)
  }

  // the speed at the left and the height at the right, boxed, with what goes
  // beside each
  write(whole(f.airspeed * 3.6), -7.3, 0, 'right', SIZE * 1.15)
  box(-8.6, 0, 1.7, 0.62)
  write(whole(f.altitude), 10.3, 0, 'right', SIZE * 1.15)
  box(8.9, 0, 1.8, 0.62)
  if (f.radar !== null) write(`R ${whole(f.radar)}`, 10.3, -1.4, 'right')
  write(`${f.climb > 0 ? '+' : ''}${whole(f.climb)}`, 10.3, 1.4, 'right')
  write(`M ${fixed(f.mach, 2)}`, -10.1, -1.5)
  write(`G ${fixed(f.load, 1)}`, -10.1, -2.6)
  write(`A ${fixed(f.alpha / D, 1)}`, -10.1, -3.7)
  if (f.autopilot.on) write('AP', -10.1, -4.8)
  if (f.autopilot.throttle) write('AT', -8.3, -4.8)
  write(MODES[f.mode], -10.1, -5.7)
  if (f.steer) {
    write(`W${f.steer.number}`, 7.6, -3.4)
    write(`${f.steer.range < 99500 ? fixed(f.steer.range / 1000, 1) : whole(f.steer.range / 1000)} KM`, 10.3, -4.4, 'right')
  }

  // the horizon and the pitch lines on the world, sliding sideways to stand
  // about the flight path, and the flight path itself
  const way = f.path && tangents(f.body, f.path), path = way && way.ahead ? { x: way.x / scale, y: way.y / scale } : null
  const c = Math.cos(f.roll), s = Math.sin(f.roll)
  const slide = path ? within(path.x * c + path.y * s, -t(2.2), t(2.2)) : 0
  const world = (x: number, y: number): [number, number] => [(slide + x) * c - y * s, (slide + x) * s + y * c]
  // they keep to the middle: clear of the words down either side, of the shot's
  // reach, and of the heading above and the cue below, but for a horizon that
  // lies there itself
  const side = t(6.9), reach = f.mode !== 'navigation' && f.zone ? t(6.2) : side, head = t(3.2), foot = t(-9.2)
  const pitch = f.pitch / D
  for (let step = Math.ceil((pitch - 16 * scale) / 5); step * 5 <= pitch + 16 * scale; step++) {
    const v = step * 5, at = t(v - pitch) / scale
    if (Math.abs(v) > 90 || (v && (world(0, at)[1] > t(2.7) || world(0, at)[1] < t(-8.4)))) continue
    const middle = world(0, at)[1], top = v || middle < head ? head : FIELD.top, bottom = v || middle > foot ? foot : FIELD.bottom
    const rung = (x0: number, y0: number, x1: number, y1: number) => {
      const seen = cut(world(x0, y0), world(x1, y1), -side, bottom, reach, top)
      if (seen) on.line(...seen)
    }
    for (const a of [-1, 1]) {
      if (!v) rung(a * t(1.4), at, a * t(4.9), at)
      else if (v > 0) rung(a * t(1.4), at, a * t(3.9), at)
      else for (let k = 0; k < 3; k++) rung(a * t(1.4 + k * 0.92), at, a * t(2.05 + k * 0.92), at) // dashed below the horizon
      if (!v) continue
      rung(a * t(3.9), at, a * t(3.9), at - Math.sign(v) * t(0.4))
      const [x, y] = world(a * t(4.8), at), room = t(0.3)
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
    const at = path ?? { x: 0, y: 0 }
    const x = at.x - within(f.landing.across, -3 * D, 3 * D) * 0.8, y = at.y - within(f.landing.up, -D, D) * 2.4
    on.line(x, at.y - t(2), x, at.y + t(2))
    on.line(at.x - t(2), y, at.x + t(2), y)
  }

  if (f.mode === 'navigation' || !f.weapon) return
  // the weapon and how many are left, struck through while the master switch is safe
  const round = `${store('english', f.weapon.name)} ${f.weapon.count}`
  write(round, -10.1, -6.7)
  if (!f.armed) line(-10.2, -6.7, -10.1 + 0.37 * round.length, -6.7)

  const target = f.target, seen = target && tangents(f.body, target.toward)
  if (target && seen) {
    const x = seen.x / scale, y = seen.y / scale, half = t(0.8)
    if (seen.ahead && [-half, half].every((across) => [-half, half].every((up) => visible(x + across, y + up)))) {
      on.path([x - half, y - half, x + half, y - half, x + half, y + half, x - half, y + half, x - half, y - half])
      if (target.kind === 'friend') on.path([x - half, y - half, x + half, y + half])
    } else {
      // off the glass: a line from the jet's own line the way to turn, and at its
      // end how far round it lies. The helmet carries it properly (j20helmet.ts).
      const turn = Math.atan2(seen.y, seen.x)
      on.line(Math.cos(turn) * t(1.2), Math.sin(turn) * t(1.2), Math.cos(turn) * t(2.2), Math.sin(turn) * t(2.2))
      write(whole(Math.acos(within((seen.ahead ? 1 : -1) / Math.hypot(1, seen.x, seen.y), -1, 1)) / D), Math.cos(turn) * 2.95, Math.sin(turn) * 2.95, 'center')
    }
    write(`${fixed(target.range / 1000, 1)} KM`, 10.3, -5.6, 'right')
    write(`${target.closure > 0 ? '+' : ''}${whole(target.closure * 3.6)}`, 10.3, -6.6, 'right')
  }
  const aim = f.weapon.toward && tangents(f.body, f.weapon.toward)
  if (aim && aim.ahead && f.mode === 'missile') on.ring(aim.x / scale, aim.y / scale, t(1.6))
  if (f.zone && target && f.zone.most > 0) {
    // the shot's reach up the right side, and the target's mark on it
    const top = f.zone.most * 1.25, up = (m: number) => -8.2 + 5.4 * within(m / top, 0, 1)
    line(6.8, -8.2, 6.8, -2.8)
    for (const m of [f.zone.least, f.zone.sure, f.zone.most]) line(6.8, up(m), 7.2, up(m))
    const at = up(target.range)
    line(6.3, at + 0.25, 6.75, at, 6.3, at - 0.25)
  }
  // what the shot waits for, flashing when it can go
  const waiting = cue(f)
  if (f.armed && f.weapon.ready && Math.floor(f.time * 4) % 2 === 0) write('SHOOT', 0, -10.4, 'center', SIZE * 1.3)
  else if (waiting === 'safe') write('SAFE', 0, -10.4, 'center', SIZE * 1.3)
  else if (waiting === 'wait') write('HOLD', 0, -10.4, 'center', SIZE * 1.3)
}
