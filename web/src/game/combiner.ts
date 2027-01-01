// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Typhoon's head-up display (claude/plans/air-typhoon.md, Decided 4): green
// symbols on one large glass, 30 by 25 degrees, own flight at the left of the
// path marker and the target at its right. Where each stands was measured on two
// pictures of the maker's simulator (ap_hud1 and ap_hud2 in tools/typhoon's
// references, ten dots to the degree, the ladder giving the scale) and the
// demonstrator's display in cruise (nine_instruments_2). They do not say what
// every mark means: the ring round the path marker is taken for how far off the
// steering dot may be, the scale at the left for load factor, the one at the
// right for the missile's reach, and "NE" for a target that cannot escape it.
// The gun's sight, the landing cues and the short range missile's circle are in
// no picture and are guessed.
//
// The HUD view draws it larger than life, to be read: the pen lays all of it out so
// many times larger about its middle, and what lies on the world is brought in by as
// much, so that it still falls on its true place (World).
//
// Pure: the engine says how the jet flies and gives a pen. Places are the tangents
// of angles off the jet's own line, x right and y up, so a focal length in pixels
// lays them over the world, and the glass's outline cuts what the pilot's eye
// cannot see.

import { CAPITAL } from './station'
import { place, type Head, type Pen, type Vector } from './visor'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852

// FIELD is the display's field off the jet's own line, tangents: 30 by 25
// degrees about a middle that lies as far under it as the drawn glass's does
// from the pilot's eye.
export const MIDDLE = -3.3
export const FIELD = { x: Math.tan(15 * D), low: Math.tan((MIDDLE - 12.5) * D), high: Math.tan((MIDDLE + 12.5) * D) }

export interface Contact {
  letter: string
  toward: Vector // unit, from the pilot's eye
  kind: 'friend' | 'unknown' | 'hostile'
  chosen: number // 1 the one the weapons are pointed at, 2 and on the next, 0 none
  ranged: boolean // more than a direction is known
  range: number // m
  closure: number // m/s, + closing
  aspect: number // rad off its tail, + when its right side shows
  drift: number | null // rad, the way it moves across the display, anticlockwise from the right; null for unknown
}
export interface Weapon {
  name: string // as the display writes it: "MRAAM", "SRAAM", "GUN"
  kind: 'medium' | 'short' | 'gun'
  count: number
  armed: boolean
  ready: boolean // a shot now would count: SHOOT
  toward: Vector | null // where a short range missile's seeker looks, or where the gun's rounds will be as they reach the target
  shots?: readonly { toward: Vector; range: number }[] // where the gun's rounds fired a moment ago are, nearest first, m
  aim: Vector | null // where to fly for the shot
  least: number // m, the nearest and farthest it reaches this target, and how near it cannot escape
  most: number
  sure: number
  chance: number | null // 0 to 1, that it hits
}
export interface State {
  nose: Vector // unit: the jet's own line
  path: Vector // unit: the way it flies through the world
  heading: number // rad, clockwise from north, as the tape reads
  airspeed: number // m/s calibrated
  mach: number
  load: number // g
  available: number // g it can pull now
  altitude: number // m above the sea, by the altimeter's setting
  radar: number | null // m above the ground
  slip: number // rad, + the wind from the right
  landing: boolean // the gear is down, or landing asked for
  approach: Vector | null // unit: where to fly for the runway
  throttle: { now: number; wanted: number } | null // 0 to 1, the setting that would hold the speed
  steer: { name: string; bearing: number; range: number } | null // to the next waypoint: rad as the tape reads, m
  rounds: { medium: number; short: number; gun: number } | null // what is left, in a fight
  weapon: Weapon | null
  contacts: Contact[]
  warning: string // "" for none
}

const t = (degrees: number) => Math.tan(degrees * D)
const at = (degrees: number) => t(MIDDLE + degrees) // so far above the field's middle
const HEIGHT = t(0.46) // a figure's, as the pictures have it
const TEXT = HEIGHT / CAPITAL, SMALL = t(0.36) / CAPITAL, LARGE = t(0.7) / CAPITAL, ADVANCE = 0.55 // the font's sizes, and how far on the next figure stands, of them
export const LEGIBLE = { letter: HEIGHT, middle: at(0) }

// World is where a direction in the world falls on the display while it is drawn
// scale times larger than life.
interface World { head: Head; scale: number; place: (to: Vector) => { x: number; y: number; ahead: boolean } }
const wrapped = (v: number) => Math.atan2(Math.sin(v), Math.cos(v))
const digits = (v: number, width: number) => String(v).padStart(width, '0')
const bearing = (v: number) => digits(((Math.round(v / D) % 360) + 360) % 360, 3)
const fixed = (v: number, figures: number) => v.toFixed(figures) // i18n-format-ok: the jet's own display

type Line = [x0: number, y0: number, x1: number, y1: number]
interface Area { left: number; right: number; low: number; high: number }
const GLASS: Area = { left: -FIELD.x, right: FIELD.x, low: FIELD.low, high: FIELD.high }
// share is how much of a line lies in an area, as shares of the way along it, or
// null (Liang and Barsky's way).
function share([x0, y0, x1, y1]: Line, area: Area): [number, number] | null {
  let low = 0, high = 1
  const dx = x1 - x0, dy = y1 - y0
  for (const [p, q] of [[-dx, x0 - area.left], [dx, area.right - x0], [-dy, y0 - area.low], [dy, area.high - y0]]) {
    if (p === 0) {
      if (q < 0) return null
      continue
    }
    const r = q / p
    if (p < 0) low = Math.max(low, r)
    else high = Math.min(high, r)
    if (low > high) return null
  }
  return [low, high]
}
const part = ([x0, y0, x1, y1]: Line, from: number, to: number): Line => [x0 + (x1 - x0) * from, y0 + (y1 - y0) * from, x0 + (x1 - x0) * to, y0 + (y1 - y0) * to]
// clip is a line's part inside the field, or null.
export function clip(...line: Line): Line | null {
  const seen = share(line, GLASS)
  return seen && part(line, ...seen)
}
// figures is where the jet's own figures stand, which the ladder leaves clear.
function figures(s: State): Area[] {
  const area = (left: number, right: number, low: number, high: number): Area => ({ left: t(left), right: t(right), low, high }), load = level(s.load)
  const own = [area(-8.6, -7, at(4.5), at(5.75)), area(-6.75, -5.1, at(4.85), at(5.55)), area(3.4, 5.7, at(4.85), at(5.55)), area(-8.75, -7, load - t(0.35), load + t(0.35))]
  return low(s) ? [...own, area(6.05, 8.3, at(4.5), at(5.75))] : own
}
// clear is a pen whose lines stop short of every one of these.
function clear(pen: Pen, areas: Area[]): Pen {
  const line = (one: Line, after: number): void => {
    for (let k = after; k < areas.length; k++) {
      const over = share(one, areas[k])
      if (!over || over[0] === over[1]) continue
      if (over[0] > 0) line(part(one, 0, over[0]), k + 1)
      if (over[1] < 1) line(part(one, over[1], 1), k + 1)
      return
    }
    pen.line(...one)
  }
  return { ...pen, line: (...one) => line(one, 0) }
}
// inside says whether a place is in the field, by a margin.
export function inside(p: { x: number; y: number; ahead: boolean }, margin = 0): boolean {
  return p.ahead && Math.abs(p.x) <= FIELD.x - margin && p.y >= FIELD.low + margin && p.y <= FIELD.high - margin
}

function box(pen: Pen, x: number, y: number, wide: number, high: number): void {
  pen.line(x - wide, y - high, x + wide, y - high)
  pen.line(x + wide, y - high, x + wide, y + high)
  pen.line(x + wide, y + high, x - wide, y + high)
  pen.line(x - wide, y + high, x - wide, y - high)
}
// caret is a small arrow head at a place, pointing one way.
function caret(pen: Pen, x: number, y: number, way: 1 | -1): void {
  pen.line(x, y, x - way * t(0.38), y + t(0.24))
  pen.line(x, y, x - way * t(0.38), y - t(0.24))
}
// height writes a height as the jet does, thousands of feet, a point and
// hundreds, the last two figures small, to ten feet.
function height(pen: Pen, metres: number, x: number, y: number): void {
  const feet = Math.round((metres * FEET) / 10) * 10, figures = Math.abs(feet)
  pen.text(`${feet < 0 ? '-' : ''}${Math.floor(figures / 1000)}.${Math.floor((figures % 1000) / 100)}`, x + t(0.28), y, TEXT, 'right', 0)
  pen.text(digits(figures % 100, 2), x + t(0.32), y - t(0.03), SMALL, 'left', 0)
}

// tape is the heading, tens of degrees over a dot each five, and the bug of the
// waypoint, held at the end it lies beyond.
function tape(pen: Pen, s: State): void {
  const y = at(8.5), scale = 0.217, half = 3.3 // degrees on the glass for each of heading, and how far it runs
  const now = s.heading / D
  for (let k = Math.ceil((now - half / scale) / 5); k * 5 <= now + half / scale; k++) {
    const x = t((k * 5 - now) * scale)
    pen.ring(x, y - t(0.42), t(0.05))
    if (k % 2 === 0) pen.text(digits((((k / 2) % 36) + 36) % 36, 2), x, y, TEXT, 'center', 0)
  }
  pen.line(0, y - t(0.6), 0, y - t(1.15))
  if (!s.steer) return
  const off = (wrapped(s.steer.bearing - s.heading) / D) * scale, x = t(Math.max(-half, Math.min(half, off))), way = off < 0 ? -1 : 1
  for (let i = 0; i < 6; i++) {
    const a = (-90 + i * 30) * D, b = a + 30 * D, r = t(0.32)
    pen.line(x + way * r * Math.cos(a), y - t(0.7) + r * Math.sin(a), x + way * r * Math.cos(b), y - t(0.7) + r * Math.sin(b))
  }
}

// ladder is the horizon and a step each five degrees, each outer end bent toward
// it, the figure inside the left one. Those below it are dashed with a notch
// pointing up. The horizon is long, its two inner ends bent down. A step lying
// under the heading tape is left out, and none crosses the jet's own figures
// (figures), so that both read.
function ladder(pen: Pen, world: World, s: State): void {
  const { place, scale } = world // its bars are symbols and grow, their heights are the world's
  const flat = Math.atan2(s.path.z, s.path.x)
  const toward = (across: number, up: number): Vector => ({ x: Math.cos(up) * Math.cos(flat + across), y: Math.sin(up), z: Math.cos(up) * Math.sin(flat + across) })
  const nose = Math.asin(Math.max(-1, Math.min(1, s.nose.y))) / D
  const span = (a: number, b: number, up: number, down = up) => {
    // a step's own degrees across, whatever its height: steep ones would draw in
    const shrink = scale / Math.max(0.2, Math.cos(up * D)), from = place(toward(a * D * shrink, up * D)), to = place(toward(b * D * shrink, down * D))
    if (from.ahead && to.ahead) pen.line(from.x, from.y, to.x, to.y)
  }
  for (let up = Math.ceil((nose - 20 * scale) / 5) * 5; up <= nose + 14 * scale; up += 5) {
    if (Math.abs(up) > 85) continue
    const middle = place(toward(0, up * D))
    if (up !== 0 && Math.abs(middle.x) < t(4) && middle.y > at(6.9) && middle.y < at(9.1)) continue
    for (const side of [-1, 1]) {
      if (up === 0) {
        span(side * 1.2, side * 8.4, 0)
        span(side * 1.2, side * 1.2, 0, -0.5 * scale)
        continue
      }
      if (up > 0) span(side * 1.2, side * 3.7, up)
      else {
        span(side * 3.1, side * 3.7, up)
        span(side * 1.2, side * 1.85, up)
        span(side * 1.85, side * 2, up, up + 0.25 * scale)
        span(side * 2, side * 2.15, up + 0.25 * scale, up)
        span(side * 2.15, side * 2.8, up)
      }
      span(side * 3.7, side * 3.7, up, up - Math.sign(up) * 0.6 * scale)
    }
    if (up === 0) continue
    const p = place(toward((-3 * D * scale) / Math.max(0.2, Math.cos(up * D)), (up - Math.sign(up) * 0.45 * scale) * D))
    const a = place(toward(-1 * D, up * D)), b = place(toward(1 * D, up * D))
    if (inside(p, t(0.3)) && a.ahead && b.ahead) pen.text(String(up), p.x, p.y, TEXT, 'center', Math.atan2(b.y - a.y, b.x - a.x))
  }
}

// level is where a load stands on its scale, and low whether the radar's height is
// shown.
const level = (load: number) => at(-0.4) + (Math.max(0, Math.min(9, load)) * (at(3.5) - at(-0.4))) / 9
const low = (s: State) => s.radar !== null && s.radar * FEET < 5000

// own is the jet's own figures: Mach and speed at the left of the ring, height
// in a ring of ten dots at its right with a hand for the hundreds of feet, and
// the load factor's scale.
function own(pen: Pen, s: State): void {
  pen.text('M', -t(7.8), at(5.45), SMALL, 'center', 0)
  pen.text(fixed(s.mach, 2), -t(7.8), at(4.8), TEXT, 'center', 0)
  pen.text(String(Math.round(s.airspeed * KNOTS)), -t(5.2), at(5.2), TEXT, 'right', 0)
  const x = t(4.7), y = at(5.2), r = t(1.25)
  for (let k = 0; k < 10; k++) pen.ring(x + r * Math.sin(k * 36 * D), y + r * Math.cos(k * 36 * D), t(0.05))
  const hand = ((s.altitude * FEET) / 1000) * 2 * Math.PI
  pen.line(x + t(0.75) * Math.sin(hand), y + t(0.75) * Math.cos(hand), x + t(1.3) * Math.sin(hand), y + t(1.3) * Math.cos(hand))
  height(pen, s.altitude, x, y)
  if (low(s)) {
    pen.text('R', t(7.3), at(5.45), SMALL, 'center', 0)
    height(pen, s.radar!, t(7.3), at(4.8))
  }
  // the load: from 0 at the foot to 9, the caret now, the tick what it could pull
  const left = -t(6.4)
  pen.line(left, level(0), left, level(9))
  for (const v of [0, 9]) pen.line(left, level(v), left - t(0.25), level(v))
  pen.line(left, level(s.available), left - t(0.5), level(s.available))
  caret(pen, left + t(0.05), level(s.load), -1)
  pen.text(`${s.load < 0 ? '-' : '+'}${fixed(Math.abs(s.load), 1)}`, left - t(0.7), level(s.load), TEXT, 'right', 0)
  // the slip: two marks at the foot facing the place the needle stands without any
  const foot = at(-9.6)
  for (const way of [1, -1] as const) caret(pen, -way * t(2.1), foot, way)
  const slip = t(Math.max(-2.1, Math.min(2.1, (s.slip / D) * 0.42)))
  pen.line(slip, foot - t(0.3), slip, foot + t(0.3))
}

// marker is the path: a small ring with wings. The large ring round it is how
// far off the steering dot may be, and the dot where to fly.
function marker(pen: Pen, world: World, s: State): void {
  const p = world.place(s.path)
  const x = Math.max(-FIELD.x + t(1), Math.min(FIELD.x - t(1), p.x)), y = Math.max(FIELD.low + t(1), Math.min(FIELD.high - t(1), p.y))
  if (!p.ahead) return
  pen.ring(x, y, t(0.25))
  for (const side of [-1, 1]) pen.line(x + side * t(0.25), y, x + side * t(1.05), y)
  const aim = s.weapon?.armed && s.weapon.aim ? s.weapon.aim : s.landing ? s.approach : null
  if (aim) {
    const to = world.place(aim), ring = t(2.5) / world.scale // an angle on the world
    pen.ring(x, y, ring)
    // the dot, held at the ring's own edge and a little beyond when it lies farther
    let dx = to.x - x, dy = to.y - y
    const off = Math.hypot(dx, dy), most = ring * 1.15
    if (!to.ahead || off > most) {
      const k = most / Math.max(off, 1e-9)
      dx *= to.ahead ? k : -k
      dy *= to.ahead ? k : -k
    }
    for (const r of [0.05, 0.1]) pen.ring(x + dx, y + dy, t(r))
  }
  if (s.landing && s.throttle) {
    // where the throttle stands beside where it would hold the speed: level when they meet
    const scale = t(4), wanted = Math.max(-1, Math.min(1, s.throttle.now - s.throttle.wanted)) * scale
    caret(pen, x - t(1.25), y + Math.max(-t(2.2), Math.min(t(2.2), wanted)), 1)
  }
}

const MARK = t(0.6), FIRST = t(1.03)
// contact is a track on the world: a square with its letter above it and a tail
// the way it moves, the next targets' larger and the chosen one's double too, a
// friend's round (a guess), one the
// infrared sensor alone has a diamond. The chosen one off the glass is a line
// from the path marker toward it with the angle.
function contact(pen: Pen, world: World, c: Contact): void {
  const { head } = world, p = world.place(c.toward), r = c.chosen > 0 ? FIRST : MARK
  if (inside(p, r * 0.6)) {
    if (c.kind === 'friend') pen.ring(p.x, p.y, r)
    else if (!c.ranged)
      for (const k of c.chosen === 1 ? [1.3, 1.1] : [1.3]) {
        const d = r * k
        pen.line(p.x - d, p.y, p.x, p.y + d)
        pen.line(p.x, p.y + d, p.x + d, p.y)
        pen.line(p.x + d, p.y, p.x, p.y - d)
        pen.line(p.x, p.y - d, p.x - d, p.y)
      }
    else {
      box(pen, p.x, p.y, r, r)
      if (c.chosen === 1) box(pen, p.x, p.y, r - t(0.14), r - t(0.14))
    }
    pen.text(c.letter, p.x, p.y + r * (c.ranged ? 1 : 1.3) + t(0.38), TEXT, 'center', 0)
    if (c.drift !== null) {
      const x = Math.cos(c.drift), y = Math.sin(c.drift), edge = c.kind === 'friend' ? r : r / Math.max(Math.abs(x), Math.abs(y), 0.5)
      pen.line(p.x + x * edge, p.y + y * edge, p.x + x * (edge + t(0.55)), p.y + y * (edge + t(0.55)))
    }
    return
  }
  if (c.chosen !== 1) return
  const dot = (v: Vector) => c.toward.x * v.x + c.toward.y * v.y + c.toward.z * v.z
  const from = world.place({ x: head.forward.x + head.up.x * at(0), y: head.forward.y + head.up.y * at(0), z: head.forward.z + head.up.z * at(0) })
  const x = dot(head.right), y = dot(head.up), off = Math.hypot(x, y), ux = off > 1e-6 ? x / off : 1, uy = off > 1e-6 ? y / off : 0
  pen.line(from.x + ux * t(3), from.y + uy * t(3), from.x + ux * t(5.5), from.y + uy * t(5.5))
  for (const side of [-1, 1]) pen.line(from.x + ux * t(5.5), from.y + uy * t(5.5), from.x + ux * t(5) - side * uy * t(0.3), from.y + uy * t(5) + side * ux * t(0.3))
  pen.text(String(Math.round(Math.acos(Math.max(-1, Math.min(1, dot(head.forward)))) / D)), from.x + ux * t(6.3), from.y + uy * t(6.3), TEXT, 'center', 0)
}

// target is the chosen one's figures and the weapon's: the scale of its reach,
// the target's range a caret on it, the ticks the farthest and the nearest a
// shot reaches, and the longer one how near it cannot escape.
function target(pen: Pen, s: State): void {
  const c = s.contacts.find((v) => v.chosen === 1), w = s.weapon
  const x = t(9.3)
  if (c && c.ranged) {
    const foot = at(-0.1), top = at(5.5)
    const most = Math.max(c.range, w ? w.most : 0) * MILES, whole = [5, 10, 20, 30, 40, 60, 80, 120, 160, 240].find((v) => v >= most) ?? 480
    const level = (range: number) => foot + Math.min(1, (range * MILES) / whole) * (top - foot)
    pen.line(x, foot, x, top)
    pen.line(x - t(0.2), foot, x + t(0.2), foot)
    pen.line(x - t(0.2), top, x + t(0.2), top)
    pen.text(String(whole), x - t(0.3), top, SMALL, 'right', 0)
    if (w && w.most > 0) {
      pen.line(x, level(w.most), x + t(0.3), level(w.most))
      pen.line(x, level(w.least), x + t(0.3), level(w.least))
      pen.line(x, level(w.sure), x - t(0.45), level(w.sure))
      pen.line(x - t(0.45), level(w.sure), x - t(0.45), level(w.sure) - t(0.2))
    }
    caret(pen, x + t(0.12), level(c.range), -1)
    const miles = c.range * MILES
    pen.text(`${fixed(miles, miles < 100 ? 1 : 0)}NM`, x + t(0.65), level(c.range), TEXT, 'left', 0)
    pen.text(`${c.closure < 0 ? '-' : '+'}${Math.round(Math.abs(c.closure) * KNOTS)}KT`, x + t(0.6), at(-0.65), TEXT, 'right', 0)
    const aspect = Math.round(Math.abs(wrapped(c.aspect)) / D / 10)
    pen.text(aspect === 0 ? 'T' : aspect === 18 ? 'H' : `${aspect}${wrapped(c.aspect) > 0 ? 'R' : 'L'}`, x + t(0.6), at(-1.25), TEXT, 'right', 0)
    if (w && w.chance !== null) pen.text(`${Math.round(w.chance * 100)}%`, x + t(0.2), top + t(0.75), TEXT, 'center', 0)
  }
  if (w && w.ready && w.armed) {
    pen.text('SHOOT', x, at(-3), TEXT, 'center', 0)
    box(pen, x, at(-3), t(1.15), t(0.38))
  }
  // the weapons left, the one selected boxed, struck through while it is safe;
  // none is boxed once the last of it is gone
  if (!s.rounds) return
  const rows: [Weapon['kind'], string][] = [['medium', `MRAAM ${s.rounds.medium}`], ['short', `S ${s.rounds.short}`], ['gun', `G ${s.rounds.gun}`]]
  const left = t(7.5)
  rows.forEach(([kind, said], i) => {
    const y = at(-5.5 - i * 0.75), long = said.length * TEXT * ADVANCE
    pen.text(said, left, y, TEXT, 'left', 0)
    if (w?.kind !== kind) return
    box(pen, left + long / 2, y, long / 2 + t(0.12), t(0.35))
    if (!w.armed) pen.line(left - t(0.15), y, left + long, y)
    if (c && c.ranged && kind !== 'gun' && c.range < w.sure) pen.text('NE', left + long + t(0.3), y, TEXT, 'left', 0)
  })
}

// sight is what a round shows on the world: the gun's dot in a ring that empties
// as the range closes, or with no target the line its rounds fly along, a dot on
// it at half a mile; or the short range missile's circle where its seeker looks,
// whole when a shot would count.
const HALF = 926 // m
function sight(pen: Pen, world: World, s: State): void {
  const w = s.weapon
  if (!w || !w.armed) return
  if (w.kind === 'gun' && !w.toward) {
    const shots = w.shots ?? [], line = shots.map((one) => world.place(one.toward))
    line.slice(1).forEach((to, k) => {
      const from = line[k]
      if (from.ahead && to.ahead) pen.line(from.x, from.y, to.x, to.y)
    })
    const near = shots.reduce((best, one, k) => (Math.abs(one.range - HALF) < Math.abs(shots[best].range - HALF) ? k : best), 0), dot = line[near]
    if (shots.length && inside(dot, t(0.4))) pen.ring(dot.x, dot.y, t(0.08))
    return
  }
  if (!w.toward) return
  const p = world.place(w.toward)
  if (!inside(p, t(0.4))) return
  const c = s.contacts.find((v) => v.chosen === 1)
  if (w.kind === 'gun') {
    const share = c && c.ranged ? Math.max(0, Math.min(1, c.range / 1200)) : 1, r = t(0.85)
    pen.ring(p.x, p.y, t(0.08))
    for (let i = 0; i < 24; i++) {
      if (i / 24 > share) break
      const a = (90 - i * 15) * D, b = a - 15 * D
      pen.line(p.x + r * Math.cos(a), p.y + r * Math.sin(a), p.x + r * Math.cos(b), p.y + r * Math.sin(b))
    }
  } else if (w.kind === 'short') {
    const r = t(1.2)
    for (let i = 0; i < 24; i += w.ready ? 1 : 2) {
      const a = i * 15 * D, b = a + 15 * D
      pen.line(p.x + r * Math.cos(a), p.y + r * Math.sin(a), p.x + r * Math.cos(b), p.y + r * Math.sin(b))
    }
  }
}

// draw puts the whole display on the glass, every line cut at the field's edge. The
// pen draws all it is given scale times larger than life about LEGIBLE's middle.
export function draw(on: Pen, s: State, head: Head, scale = 1): void {
  const world: World = { head, scale, place(to) {
    const p = place(head, to)
    return { x: p.x / scale, y: LEGIBLE.middle + (p.y - LEGIBLE.middle) / scale, ahead: p.ahead }
  } }
  const pen: Pen = {
    line(x0, y0, x1, y1) {
      const cut = clip(x0, y0, x1, y1)
      if (cut) on.line(...cut)
    },
    ring: (x, y, radius) => on.ring(x, y, radius),
    text: (words, x, y, size, align, turn) => on.text(words, x, y, size, align, turn),
  }
  tape(pen, s)
  ladder(clear(pen, figures(s)), world, s)
  own(pen, s)
  marker(pen, world, s)
  for (const c of s.contacts) contact(pen, world, c)
  target(pen, s)
  sight(pen, world, s)
  if (s.steer) {
    pen.text(s.steer.name, -t(10.6), at(-5.5), TEXT, 'left', 0)
    pen.text(`${bearing(s.steer.bearing)}°/${fixed(s.steer.range * MILES, 1)}NM`, -t(10.6), at(-6.2), TEXT, 'left', 0)
  }
  if (s.warning) {
    pen.text(s.warning, 0, at(-3.4), LARGE, 'center', 0)
    box(pen, 0, at(-3.4), (s.warning.length * LARGE * ADVANCE) / 2 + t(0.25), t(0.6))
  }
}
