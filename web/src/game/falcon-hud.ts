// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-16C's head-up display (claude/plans/air-f16.md, Displays). Where each
// symbol stands, how large it is and how its numbers are written were measured on
// the film the US Air Force released of an F-16C's own display on 5 May 2016
// (tools/f16/references.json, autogcas-hud), 30 dots of it to the degree by both
// its pitch lines and its missile circle. The film has the gun's sight, the target's
// range on the missile scale and the mode's name blacked out: those are guesses
// and say so.
//
// Pure: the engine says how the jet flies and gives a pen. Places are the tangents
// of angles off the jet's own line, where the gun cross stands: x right, y up.

import { CAPITAL } from './station'
import { place, type Head, type Pen, type Vector } from './visor'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852
const t = (degrees: number) => Math.tan(degrees * D)

// FIELD is what the glass shows from the pilot's eye, as built; the film's frame
// is 10.3 degrees each side and 15.1 down.
export const FIELD = { left: t(-10.3), right: t(10.3), bottom: t(-14.9), top: t(4.4) }

// Zone is a missile's reach against the target, m: the least and the most range it
// hits at, and the most it still does if the target turns away.
export interface Zone { least: number; sure: number; most: number }
export interface Target {
  toward: Vector // unit, from the pilot's eye
  range: number // m
  closure: number // m/s, + closing
}
// Shot is a place along the gun's stream: where a round fired some time ago is
// now, and half the target's wingspan there, rad.
export interface Shot { toward: Vector; half: number }
// Shown is what the display's own switches leave on the glass, everything without it.
// What each does is guessed from its legends.
export interface Shown {
  scales: number // 0 the numbers alone, 1 with their scales, 2 with the climb's too
  marker: number // 0 neither the flight path's marker nor the ladder, 1 the marker, 2 both
  ground: boolean // the height is the one over the ground, where there is one
  reticle: number | null // the sighting ring for a bomb aimed by hand: how far under the gun cross, rad
  test: boolean // the test picture in place of everything
}
const ALL: Shown = { scales: 1, marker: 2, ground: false, reticle: null, test: false }

export interface State {
  shown?: Shown
  climb?: number // m/s
  path: Vector // unit: the way the jet flies through the world
  heading: number // rad clockwise from north, as the tape reads (magnetic)
  airspeed: number // m/s, as reading names it
  reading?: 'C' | 'T' | 'G' // calibrated without it, through the air or over the ground (the last two's letters guessed)
  mach: number
  load: number // g
  peak: number // g: the most since it was last cleared
  alpha: number // rad
  altitude: number // m above the sea, by the altimeter's setting
  radar: number | null // m above the ground; null when the altimeter has none
  floor: number // m: the height the radar altimeter warns at
  arm: 'ARM' | 'SIM' | 'OFF'
  mode: 'NAV' | 'GUN' | 'MSL' | 'AG'
  weapon: { name: string; count: number } | null // as the display writes it
  landing: boolean // the gear is down
  target: Target | null // the radar's lock
  zone: Zone | null
  seeker: Vector | null // where the missile's seeker looks
  shots: Shot[] // nearest first; empty unless the gun is chosen
  aim: Vector | null // where the gun's rounds pass the target's range, or a bomb let go now would land
  ready: boolean // a shot now would count
  steer: { bearing: number; range: number; time: number; number: number } | null // to the steer point: rad from north, m, s
  pull: boolean // the ground is close ahead
  warning: string // "" for none
  entry: string[] | null // the data entry display's rows, repeated here when switched on
  time: number // s, for what flashes
}

// what the film measures, degrees off the gun cross
const HEIGHT = t(0.47), TICK = 0.287, INDEX = -6.05 // a capital's height, and the scales' marks
const TEXT = HEIGHT / CAPITAL, WIDE = 0.55 * TEXT, SLIM = t(0.08) // the font's size, the room each letter takes, and a comma, a point or a colon
const RETICLE = 7.5, BORE = -5.79 // the missile circle, 131 mils in radius, and how far under the gun cross it stands
const GHOST = { middle: -7.04, off: 7.94, dash: 1.25, gap: 0.45 } // the dashed horizon's circle, from 26 frames, 0.07 rms
const SCALE = { x: 5.19, top: -2.89, bottom: -7.49 }
const ONSPEED = 13
export const LEGIBLE = { letter: HEIGHT, middle: t(BORE) } // for the HUD view (Symbols.legible)

// World is where a direction in the world falls on the display while it is drawn scale
// times larger than life about LEGIBLE's middle, so that it lies there true all the
// same. What is an angle on the world is drawn a scale's part of its size.
interface World { jet: Head; scale: number; place: (to: Vector) => { x: number; y: number; ahead: boolean } }
const truly = (y: number, scale: number) => LEGIBLE.middle + (y - LEGIBLE.middle) / scale // a height off the gun cross

const digits = (value: number, width: number) => String(value).padStart(width, '0')
const turned = (radians: number) => ((radians / D) % 360 + 360) % 360
const comma = (feet: number) => (feet < 1000 ? String(feet) : `${Math.floor(feet / 1000)},${digits(feet % 1000, 3)}`)
const within = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))

// clip is a line's part inside the field, or null.
export function clip(x0: number, y0: number, x1: number, y1: number): [number, number, number, number] | null {
  let low = 0, high = 1
  const dx = x1 - x0, dy = y1 - y0
  for (const [p, q] of [[-dx, x0 - FIELD.left], [dx, FIELD.right - x0], [-dy, y0 - FIELD.bottom], [dy, FIELD.top - y0]]) {
    if (p === 0) {
      if (q < 0) return null
      continue
    }
    if (p < 0) low = Math.max(low, q / p)
    else high = Math.min(high, q / p)
    if (low > high) return null
  }
  return [x0 + dx * low, y0 + dy * low, x0 + dx * high, y0 + dy * high]
}
const inside = (x: number, y: number, margin = 0) => x >= FIELD.left + margin && x <= FIELD.right - margin && y >= FIELD.bottom + margin && y <= FIELD.top - margin

// put draws a line through points in degrees, x and y in turn.
function put(pen: Pen, ...points: number[]): void {
  for (let i = 2; i < points.length; i += 2) pen.line(t(points[i - 2]), t(points[i - 1]), t(points[i]), t(points[i + 1]))
}
// say writes words from left to right, the commas, points and colons in them close, as the film does.
function say(pen: Pen, words: string, x: number, y: number, align: 'left' | 'center' | 'right' = 'left'): void {
  const parts = words.split(/([,.:])/).filter(Boolean), room = (part: string) => (/[,.:]/.test(part) ? SLIM : part.length * WIDE)
  let from = t(x) - { left: 0, center: 0.5, right: 1 }[align] * parts.reduce((sum, part) => sum + room(part), 0)
  for (const part of parts) {
    pen.text(part, from + room(part) / 2, t(y), TEXT, 'center', 0)
    from += room(part)
  }
}

// scales are the speed at the left and the height at the right: a mark each 10
// knots or 100 feet for 80 knots or 800 feet either way, a number each 50 or 500,
// moving past a line, the value itself in a pointed box on them.
function scales(pen: Pen, s: State): void {
  const { scales: ticks, ground } = s.shown ?? ALL, over = ground && s.radar !== null ? s.radar : null
  const speed = Math.max(0, s.airspeed * KNOTS), height = Math.max(0, (over ?? s.altitude) * FEET)
  for (let k = Math.ceil(speed / 10 - 8); k <= speed / 10 + 8; k++) {
    if (k < 0 || !ticks) continue
    const y = INDEX + (k - speed / 10) * TICK, clear = Math.abs(y - INDEX) > 0.62
    put(pen, k % 5 ? -6.55 : -6.62, y, -6.35, y)
    if (k % 5 === 0 && clear) say(pen, digits(k, 2), -6.7, y, 'right')
  }
  for (let k = Math.ceil(height / 100 - 8); k <= height / 100 + 8; k++) {
    if (k < 0 || !ticks) continue
    const y = INDEX + (k - height / 100) * TICK, clear = Math.abs(y - INDEX) > 0.62
    put(pen, 6.3, y, k % 5 ? 6.5 : 6.57, y)
    if (k % 5 === 0 && clear) say(pen, `${digits(Math.floor(k / 10), 2)},${k % 10}`, 6.69, y)
  }
  const box = (tip: number, corner: number, end: number) => put(pen, corner, INDEX + 0.35, end, INDEX + 0.35, end, INDEX - 0.35, corner, INDEX - 0.35, tip, INDEX, corner, INDEX + 0.35)
  box(-6.71, -7.0, -8.54)
  say(pen, String(Math.round(speed)), -7.03, INDEX, 'right')
  say(pen, s.reading ?? 'C', -5.95, INDEX + 0.31, 'center')
  put(pen, -6.23, INDEX, -5.61, INDEX)
  box(6.69, 7.0, 9.02)
  say(pen, comma(Math.round(height / 10) * 10), 8.84, INDEX, 'right')
  put(pen, 5.56, INDEX, 6.21, INDEX)
  if (over !== null) say(pen, 'R', 5.885, INDEX + 0.31, 'center')
  if (ticks < 2 || s.mode === 'MSL' || s.climb === undefined) return
  // the climb, where a missile's range scale stands in its own mode: a mark each 1,000
  // feet a minute, 2,000 either way (guessed)
  const step = (SCALE.top - SCALE.bottom) / 4, at = INDEX + within((s.climb * FEET * 60) / 1000, -2.2, 2.2) * step
  for (let k = -2; k <= 2; k++) put(pen, SCALE.x - (k ? 0.16 : 0.3), INDEX + k * step, SCALE.x, INDEX + k * step)
  put(pen, SCALE.x + 0.34, at + 0.2, SCALE.x + 0.06, at, SCALE.x + 0.34, at - 0.2)
}

// tape is the heading along the foot: 10 degrees to 2.24 of the glass.
function tape(pen: Pen, heading: number, ticks: boolean): void {
  const now = turned(heading), scale = 0.224
  put(pen, 0, -8.19, 0, -8.69)
  for (let k = Math.ceil((now - 15) / 5); ticks && k * 5 <= now + 15; k++) {
    const x = (k * 5 - now) * scale
    put(pen, x, -8.76, x, -8.99)
    if (k % 2 === 0 && Math.abs(x) > 1.05) say(pen, digits(((k / 2) % 36 + 36) % 36, 2), x, -9.39, 'center')
  }
  put(pen, -0.64, -9.16, 0.64, -9.16, 0.64, -9.86, -0.64, -9.86, -0.64, -9.16)
  say(pen, digits(Math.round(now) % 360, 3), 0, -9.51, 'center')
}

// ladder is the horizon and a pair of lines each 5 degrees about the flight path's
// own bearing: solid above and dashed below, a tick at each inner end toward the
// horizon and the number under each outer one. A horizon out of sight is drawn
// dashed at the side it lies on, always clear of one circle.
function ladder(pen: Pen, { jet, scale, place }: World, path: Vector): void {
  const across = Math.hypot(path.x, path.z) < 0.02 ? jet.forward : path
  const bearing = Math.atan2(across.z, across.x), aside = { x: -Math.sin(bearing), y: 0, z: Math.cos(bearing) }
  const toward = (elevation: number): Vector => ({ x: Math.cos(elevation) * Math.cos(bearing), y: Math.sin(elevation), z: Math.cos(elevation) * Math.sin(bearing) })
  const at = (elevation: number, out: number, up: number) => { // the lines grow with the letters, and their heights are the world's
    const a = toward(elevation), b = toward(elevation + Math.PI / 2), o = out * scale, u = up * scale
    return place({ x: a.x + aside.x * o + b.x * u, y: a.y + b.y * u, z: a.z + aside.z * o + b.z * u })
  }
  const span = (a: ReturnType<typeof at>, b: ReturnType<typeof at>) => a.ahead && b.ahead && pen.line(a.x, a.y, b.x, b.y)
  // how the world stands against the jet, from two places on the line through the path
  const along = { x: aside.x * jet.right.x + aside.z * jet.right.z, y: aside.x * jet.up.x + aside.z * jet.up.z }
  const turn = Math.atan2(along.y, along.x)

  let seen = false
  for (const side of [-1, 1])
    for (let i = 0; i < 16; i++) {
      const a = at(0, side * t(0.92 + i * 2), 0), b = at(0, side * t(0.92 + (i + 1) * 2), 0)
      span(a, b)
      seen ||= a.ahead && b.ahead && clip(a.x, a.y, b.x, b.y) !== null
    }
  if (!seen) {
    const down = jet.forward.y > 0 ? -1 : 1, size = Math.hypot(jet.right.y, jet.up.y) || 1
    const ux = (down * jet.right.y) / size, uy = (down * jet.up.y) / size, period = GHOST.dash + GHOST.gap
    const foot = Math.max(t(GHOST.middle) + t(GHOST.off) * uy, FIELD.bottom + t(0.1)) // the circle's foot lies on the glass's edge
    const x = (along: number) => t(GHOST.off) * ux - t(along) * uy, y = (along: number) => foot + t(along) * ux
    for (let i = -9; i < 9; i++) pen.line(x(i * period), y(i * period), x(i * period + GHOST.dash), y(i * period + GHOST.dash))
  }
  for (let step = -17; step <= 17; step++) {
    if (!step) continue
    const elevation = step * 5 * D, sign = Math.sign(step)
    const middle = at(elevation, 0, 0)
    if (!middle.ahead || !inside(middle.x, middle.y, -t(3))) continue
    for (const side of [-1, 1]) {
      const inner = side * t(0.92), outer = side * t(2.4)
      if (sign > 0) span(at(elevation, inner, 0), at(elevation, outer, 0))
      else for (let i = 0; i < 4; i++) span(at(elevation, inner + ((outer - inner) * i) / 4, 0), at(elevation, inner + ((outer - inner) * (i + 0.62)) / 4, 0))
      span(at(elevation, inner, 0), at(elevation, inner, -sign * t(0.33)))
      const note = at(elevation, side * t(2.43), -t(0.4))
      if (note.ahead && inside(note.x, note.y, HEIGHT / 2)) pen.text(String(Math.abs(step * 5)), note.x, note.y, TEXT, 'center', turn)
    }
  }
}

// marker is the flight path's. With the gear down the bracket at its left stands
// level with its wings at 13 degrees of alpha, 11 at its foot and 15 at its head
// (guessed: the film shows no landing).
function marker(pen: Pen, s: State, x: number, y: number): void {
  const r = t(0.28)
  pen.ring(x, y, r)
  for (const side of [-1, 1]) pen.line(x + side * r, y, x + side * t(0.83), y)
  pen.line(x, y + r, x, y + t(0.57))
  if (!s.landing) return
  const middle = y + t(within(ONSPEED - s.alpha / D, -4, 4)), edge = x - t(1.3)
  pen.line(edge, middle - t(2), edge, middle + t(2))
  for (const at of [-2, 0, 2]) pen.line(edge, middle + t(at), edge + t(at ? 0.35 : 0.2), middle + t(at))
}

// steering is the ring with a tail beside the flight path's marker: it stands off
// along the horizon toward the steer point, 3 degrees at most, and its tail points
// the way the steer point bears, up for ahead. Read off four frames, which put the
// steer point within 5 degrees of one bearing.
function steering(pen: Pen, s: State, jet: Head, x: number, y: number): void {
  if (!s.steer) return
  const off = ((turned(s.steer.bearing - s.heading) + 180) % 360) - 180, r = t(0.17)
  const level = { x: -jet.forward.z, z: jet.forward.x }, size = Math.hypot(level.x, level.z) || 1
  const right = (level.x * jet.right.x + level.z * jet.right.z) / size, up = (level.x * jet.up.x + level.z * jet.up.z) / size
  const out = t(within(off, -2.95, 2.95)), cx = x + out * right, cy = y + out * up
  const sin = Math.sin(off * D), cos = Math.cos(off * D)
  pen.ring(cx, cy, r)
  pen.line(cx + r * sin, cy + r * cos, cx + t(1) * sin, cy + t(1) * cos)
}

// target is the radar's lock: a crossed square on it, or, where it lies outside the
// glass, a line from the gun cross toward it with how many degrees off it is
// (guessed).
function target(pen: Pen, { jet, scale, place }: World, lock: Target): void {
  const at = place(lock.toward), h = t(0.3), cross = truly(0, scale)
  if (at.ahead && inside(at.x, at.y, h)) {
    for (const [a, b, c, d] of [[-h, -h, h, -h], [h, -h, h, h], [h, h, -h, h], [-h, h, -h, -h], [-h, -h, h, h], [-h, h, h, -h]]) pen.line(at.x + a, at.y + b, at.x + c, at.y + d)
    return
  }
  const dot = (a: Vector, b: Vector) => a.x * b.x + a.y * b.y + a.z * b.z
  const x = dot(lock.toward, jet.right), y = dot(lock.toward, jet.up), off = Math.hypot(x, y) || 1
  pen.line(0, cross, (x / off) * t(2.3), cross + (y / off) * t(2.3))
  say(pen, String(Math.round(Math.acos(within(dot(lock.toward, jet.forward), -1, 1)) / D)), -1.1, Math.atan(cross) / D + 0.5, 'right')
}

// missile is the circle a missile's shot stays inside, the seeker's diamond, which
// flashes when a shot would count, and the range scale: its top a round number of
// miles, the film's two ends of it, and between them the target's range as a caret
// with the closing speed and the missile's reach as a bracket (both guessed, the
// film having them blacked out).
function missile(pen: Pen, s: State, { scale, place }: World): void {
  pen.ring(0, truly(t(BORE), scale), t(RETICLE) / scale)
  const look = s.seeker ? place(s.seeker) : { x: 0, y: truly(t(BORE), scale), ahead: true }
  if (look.ahead && inside(look.x, look.y, t(0.5)) && !(s.ready && s.time % 0.4 > 0.2))
    for (const [a, b] of [[1, 0], [0, 1], [-1, 0], [0, -1]]) {
      pen.line(look.x + a * t(0.24), look.y + b * t(0.24), look.x - b * t(0.24), look.y + a * t(0.24))
      pen.line(look.x + a * t(0.24), look.y + b * t(0.24), look.x + a * t(0.5), look.y + b * t(0.5))
    }
  const miles = (s.target?.range ?? 0) * MILES, most = (s.zone?.most ?? 0) * MILES
  const top = [10, 20, 40, 80, 160].find((v) => v >= Math.max(miles, most)) ?? 160
  const y = (range: number) => SCALE.bottom + within((range * MILES) / top, 0, 1) * (SCALE.top - SCALE.bottom)
  say(pen, String(top), SCALE.x, -2.43, 'center')
  for (const end of [SCALE.top, SCALE.bottom]) put(pen, SCALE.x - 0.31, end, SCALE.x + 0.31, end)
  if (s.zone) {
    put(pen, SCALE.x + 0.31, y(s.zone.most), SCALE.x, y(s.zone.most), SCALE.x, y(s.zone.least), SCALE.x + 0.31, y(s.zone.least))
    put(pen, SCALE.x, y(s.zone.sure), SCALE.x + 0.31, y(s.zone.sure))
  }
  if (s.target) {
    const v = y(s.target.range), x = SCALE.x - 0.08
    put(pen, x - 0.3, v + 0.2, x, v, x - 0.3, v - 0.2)
    say(pen, String(Math.round(s.target.closure * KNOTS)), x - 0.42, v, 'right')
  }
}

// gun is the funnel, the two lines a target's wings touch at the range it fits, and
// with a lock the dot where the rounds will pass (guessed).
function gun(pen: Pen, s: State, { scale, place }: World): void {
  const rows = s.shots.map((shot) => ({ ...place(shot.toward), half: shot.half / scale })).filter((shot) => shot.ahead)
  for (let i = 1; i < rows.length; i++) {
    const a = rows[i - 1], b = rows[i], long = Math.hypot(b.x - a.x, b.y - a.y) || 1, x = -(b.y - a.y) / long, y = (b.x - a.x) / long
    for (const side of [-1, 1]) pen.line(a.x + side * x * a.half, a.y + side * y * a.half, b.x + side * x * b.half, b.y + side * y * b.half)
  }
  const at = s.aim && place(s.aim)
  if (!at || !at.ahead || !inside(at.x, at.y, t(0.25)) || !s.target) return
  pen.ring(at.x, at.y, t(0.25))
  pen.ring(at.x, at.y, t(0.04))
}

// bomb is where the one chosen would land if let go now: a ring round a dot, and a
// line down to it from the flight path's marker at x, y. While that lies outside the
// glass the ring waits at its edge without the dot, a bar across the line (all of it
// guessed).
function bomb(pen: Pen, s: State, { place }: World, x: number, y: number): void {
  const at = s.aim && place(s.aim), r = t(0.45)
  if (!at || !at.ahead) return
  const cx = within(at.x, FIELD.left + r, FIELD.right - r), cy = within(at.y, FIELD.bottom + r, FIELD.top - r), long = Math.hypot(cx - x, cy - y)
  pen.ring(cx, cy, r)
  if (cx === at.x && cy === at.y) pen.ring(cx, cy, t(0.05))
  if (long <= r + t(0.28)) return
  const dx = (cx - x) / long, dy = (cy - y) / long, from = t(0.28), to = long - r
  pen.line(x + dx * from, y + dy * from, x + dx * to, y + dy * to)
  if (cx !== at.x || cy !== at.y) pen.line(x + (dx * (from + to)) / 2 - dy * t(0.4), y + (dy * (from + to)) / 2 + dx * t(0.4), x + (dx * (from + to)) / 2 + dy * t(0.4), y + (dy * (from + to)) / 2 - dx * t(0.4))
}

// blocks are the numbers at both sides. The target's range is in hundreds of feet
// inside a mile and in miles beyond.
function blocks(pen: Pen, s: State): void {
  say(pen, s.load.toFixed(1), -5.05, -3.27, 'right') // i18n-format-ok: the jet's own display
  if (s.arm !== 'OFF') say(pen, s.arm, -5.03, -8.75, 'right')
  say(pen, s.mach.toFixed(2), -5.03, -9.39, 'right') // i18n-format-ok: the jet's own display
  say(pen, s.peak.toFixed(1), -6.3, -9.9, 'right') // i18n-format-ok: the jet's own display
  say(pen, s.mode, -6.3, -10.55, 'right')
  if (s.weapon) say(pen, `${s.weapon.count} ${s.weapon.name}`, -4.8, -11.2, 'right')

  say(pen, 'R', 4.96, -9.26, 'center')
  put(pen, 5.18, -8.9, 7.19, -8.9, 7.19, -9.64, 5.18, -9.64, 5.18, -8.9)
  if (s.radar !== null) say(pen, comma(Math.round((s.radar * FEET) / 10) * 10), 7.12, -9.26, 'right')
  say(pen, 'AL', 4.85, -10.02)
  say(pen, String(Math.round((s.floor * FEET) / 10) * 10), 7.26, -10.02, 'right')
  const miles = s.target ? s.target.range * MILES : 0
  if (!s.target) say(pen, 'XXX', 6.04, -10.58, 'center')
  else say(pen, miles < 1 ? `F ${digits(Math.round((s.target.range * FEET) / 100), 3)}` : `F${digits(Math.floor(miles), 3)}.${Math.floor((miles % 1) * 10)}`, 4.85, -10.58)
  if (!s.steer) return
  const time = within(Math.round(s.steer.time), 0, 59999), far = Math.round(s.steer.range * MILES)
  say(pen, `${digits(Math.floor(time / 60), 3)}:${digits(time % 60, 2)}`, 4.85, -11.19)
  if (far < 1000) say(pen, digits(far, 3), 5.9, -11.78, 'right')
  put(pen, 5.98, -11.6, 6.2, -11.78, 5.98, -11.96) // the font has no such letter
  say(pen, digits(s.steer.number, 2), 6.96, -11.78, 'right')
}

// test is the picture that shows the glass is true: its edge, a cross and two rings
// (guessed).
function test(pen: Pen): void {
  const { left, right, bottom, top } = FIELD, y = t(BORE)
  for (const line of [[left, bottom, right, bottom], [right, bottom, right, top], [right, top, left, top], [left, top, left, bottom], [left, y, right, y], [0, bottom, 0, top]]) pen.line(line[0], line[1], line[2], line[3])
  for (const radius of [RETICLE / 3, RETICLE]) pen.ring(0, y, t(radius))
}

// draw puts the whole display on the glass, every line cut at the field's edge.
// jet is the way it points: its own line, its right and its up in the world. The pen
// draws all it is given scale times larger than life about LEGIBLE's middle.
export function draw(on: Pen, s: State, jet: Head, scale = 1): void {
  const world: World = { jet, scale, place(to) {
    const p = place(jet, to)
    return { x: p.x / scale, y: truly(p.y, scale), ahead: p.ahead }
  } }
  const pen: Pen = {
    line(x0, y0, x1, y1) {
      const cut = clip(x0, y0, x1, y1)
      if (cut) on.line(...cut)
    },
    ring(x, y, radius) {
      if (inside(x, y, radius)) return on.ring(x, y, radius)
      for (let i = 0; i < 72; i++) pen.line(x + radius * Math.sin(i * 5 * D), y + radius * Math.cos(i * 5 * D), x + radius * Math.sin((i + 1) * 5 * D), y + radius * Math.cos((i + 1) * 5 * D))
    },
    text: (words, x, y, size, align, turn) => on.text(words, x, y, size, align, turn),
  }
  const shown = s.shown ?? ALL
  if (shown.test) return test(pen)
  const cross = truly(0, scale) // the gun's
  for (const [x, y] of [[1, 0], [0, 1], [-1, 0], [0, -1]]) pen.line(x * t(0.12), cross + y * t(0.12), x * t(0.4), cross + y * t(0.4))
  scales(pen, s)
  tape(pen, s.heading, shown.scales > 0)
  if (shown.marker > 1) ladder(pen, world, s.path)
  if (shown.reticle !== null) {
    const y = truly(-Math.tan(shown.reticle), scale)
    pen.ring(0, y, t(1.43) / scale) // 50 mils across
    pen.ring(0, y, t(0.05))
  }
  const path = world.place(s.path)
  if (path.ahead && shown.marker) {
    const x = within(path.x, FIELD.left + t(0.9), FIELD.right - t(0.9)), y = within(path.y, FIELD.bottom + t(0.6), FIELD.top - t(0.6))
    marker(pen, s, x, y)
    if (s.mode !== 'GUN') steering(pen, s, jet, x, y)
    if (s.mode === 'AG') bomb(pen, s, world, x, y)
  }
  if (s.target) target(pen, world, s.target)
  if (s.mode === 'MSL') missile(pen, s, world)
  if (s.mode === 'GUN') gun(pen, s, world)
  blocks(pen, s)
  if (s.pull) {
    say(pen, 'FLYUP', 0, -4.4, 'center')
    put(pen, -2, -5.76, 2, -9.8)
    put(pen, 2, -5.76, -2, -9.8)
  } else if (s.warning && s.time % 0.5 < 0.35) say(pen, s.warning, 0, -4.4, 'center')
  s.entry?.slice(0, 5).forEach((row, i) => [...row.slice(0, 24)].forEach((letter, k) => letter !== ' ' && say(pen, letter, -4.35 + k * 0.351, -11.49 - i * 0.7, 'center')))
}
