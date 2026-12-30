// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The A-10C's head-up display (claude/plans/air-a10.md, Displays). Where each number
// and symbol stands and how large it is were measured on a frame of a real one in a
// gun run (tools/a10/references.json, twz-a10c-hud-2019), 58.2 dots to the degree up
// by its ladder and 54.1 across by its round reticle, which is 50 mils wide. That
// frame shows the gun's reticle, the ladder below the horizon, the tape and both
// columns. The other modes' symbols and what each does follow the simulator manual's
// words (dcs-a10c2-manual), their sizes guessed.
//
// Pure: the station says how the jet flies and gives a pen. Places are the tangents
// of angles off the jet's own line, x right and y up; the gun's own line lies 41 mils
// under it. The HUD view draws the whole display larger than life; what lies on the
// world, and what measures an angle on it, is drawn as much smaller first, so that it
// comes out in its true place and size (Seen).

import { place as laid, type Head, type Vector } from './visor'
import { CAPITAL, tangents, type Attitude, type Pen } from './station'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852
const t = (degrees: number) => Math.tan(degrees * D)

// FIELD is what the glass shows from the pilot's eye, as built (tools/a10/cockpit, front.PANE).
export const FIELD = { left: t(-8.9), right: t(8.9), bottom: t(-15.5), top: t(-2.05) }
export const BORE = 0.041 // rad the gun's line lies under the jet's

export type Mode = 'NAV' | 'GUNS' | 'CCIP' | 'CCRP' | 'AIR'
export const SIGHTS = 4 // the gun's: the reticle, the cross, three fixed ranges, the cross at 4,000 feet

// Impact is where rounds or a bomb let go now would strike.
export interface Impact { toward: Vector; range: number; time: number } // unit, from the eye; m; s
export interface Shot { toward: Vector; half: number } // where a round fired some time ago is, and half the target's span there, rad
export interface State {
  path: Vector // unit: the way the jet flies through the world
  heading: number // rad clockwise from north, magnetic
  airspeed: number // m/s, as reading names it
  reading: '' | 'T' | 'G' // indicated, true, over the ground
  load: number // g
  altitude: number // m, by the altimeter's setting
  source: string // where the height comes from: B, D or R
  radar: number | null // m above the ground, null where there is none
  alert: boolean // the master caution's lamp, which has the speed flash
  mode: Mode
  arm: 'ARM' | 'TRAIN' | 'SAFE'
  gun: { load: string; rounds: number }
  sight: number // which of the gun's four is chosen
  shot: Impact | null // the gun's, on the ground
  ranges: Vector[] // where its rounds pass 4,000, 8,000 and 12,000 feet
  clear: number // s to the height the gun's run must end at
  profile: { name: string; stations: string; release: string } | null // the bomb, rocket or missile chosen
  fall: Impact | null // its bomb's, or its rocket's
  rocket: boolean // a rocket is chosen
  least: number // m: the shortest range to let it go from
  release: { off: number; time: number } | null // to a marked place: rad the way to it lies right of the path, s until it goes
  missile: { toward: Vector | null; range: number | null; least: number; most: number; status: string } | null // a Maverick's
  seeker: Vector | null // where a Sidewinder looks
  ready: boolean // a shot now would count
  shots: Shot[] // nearest first; empty unless the gun is chosen against the air
  steer: { number: number; name: string; bearing: number; range: number; time: number | null; altitude: number | null } | null // bearing magnetic
  mark: { toward: Vector; sound: boolean } | null // the place marked on the ground, and whether one was found
  laser: string // the targeting pod's, by its page's letters
  depression: number | null // mils: the ring aimed by hand
  written: string | null // what is being typed, in the tape's place
  hack: number | null // s left of the pilot's own count
  clock: number // s since midnight
  time: number // s, for what flashes
}

// what the frame measures, degrees off the jet's line
const HEIGHT = t(0.42) // a small capital's
const LARGE = t(0.5) / CAPITAL, SMALL = HEIGHT / CAPITAL // the font's sizes
const WIDE = 0.83 // of the font's width: a letter each 0.27 degrees, or 0.33, as the frame has them
const COLUMN = { left: t(-3.62), right: t(3.64), top: t(-4.4) } // where the numbers at the sides end, begin, and are under
export const LEGIBLE = { letter: HEIGHT, middle: t(-8.8) }
const RING = 50 / 2000 / D // the reticle's radius
const TAPE = 0.1617 // degrees of glass to one of heading
const LADDER = { inner: 0.66, outer: 1.92, tab: 0.28, note: 2.42 }
const SPAN = 12000 / FEET // m to once round the reticle's range bar

// Seen is the way the jet points, and how many times larger than life the pen draws
// all it is given, about LEGIBLE's middle. brought is where a height off the jet's
// line, fixed to the world or the jet, goes for that; place the same for a direction.
interface Seen extends Head { scale: number }
const brought = (jet: Seen, y: number) => LEGIBLE.middle + (y - LEGIBLE.middle) / jet.scale
const place = (jet: Seen, to: Vector) => {
  const { x, y, ahead } = laid(jet, to)
  return { x: x / jet.scale, y: brought(jet, y), ahead }
}

const digits = (value: number, width: number) => String(value).padStart(width, '0')
const turned = (radians: number) => ((radians / D) % 360 + 360) % 360
const within = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))
const inside = (x: number, y: number, margin = 0) => x >= FIELD.left + margin && x <= FIELD.right - margin && y >= FIELD.bottom + margin && y <= FIELD.top - margin

// seen is whether a way through the world, looked along, leads through the glass.
export function seen(body: Attitude, toward: Vector): boolean {
  const at = tangents(body, toward)
  return at.ahead && inside(at.x, at.y)
}

// near is whether a way looked along has the glass, or the panels under it, within
// reach of its middle: there the helmet's own symbols would lie over these, or over
// the panels.
export function near(body: Attitude, toward: Vector, reach: number): boolean {
  const at = tangents(body, toward)
  return at.ahead && Math.abs(at.x) <= FIELD.right + reach && at.y <= FIELD.top + reach
}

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

const say = (pen: Pen, words: string, x: number, y: number, align: 'left' | 'center' | 'right' = 'left', size = SMALL) => pen.text(words, t(x), t(y), size, align, 0)
function cross(pen: Pen, x: number, y: number, half: number): void {
  pen.line(x - half, y - half, x + half, y + half)
  pen.line(x - half, y + half, x + half, y - half)
}

// solid is a filled arrowhead, its point at x, y and facing the way dx, dy does.
function solid(pen: Pen, x: number, y: number, dx: number, dy: number, long: number, half: number): void {
  for (let k = -3; k <= 3; k++) pen.line(x, y, x - dx * long - (dy * half * k) / 3, y - dy * long + (dx * half * k) / 3)
}

// ladder is a pair of lines each 5 degrees of the path's climb, about the path's own
// bearing: solid above the horizon and three dashes below it, a tab at each outer end
// toward it and the number beyond. The heights are the world's, the lines symbols. As
// the marker drifts it takes the ladder with it, and a number that would lie on those at
// the glass's side is left out, its fellow still there (a guess: no frame shows one).
function ladder(pen: Pen, jet: Seen, path: Vector): void {
  const across = Math.hypot(path.x, path.z) < 0.02 ? jet.forward : path
  const bearing = Math.atan2(across.z, across.x), aside = { x: -Math.sin(bearing), z: Math.cos(bearing) }
  const at = (elevation: number, wide: number, high: number) => {
    const c = Math.cos(elevation), s = Math.sin(elevation), out = wide * jet.scale, up = high * jet.scale, along = c - s * up
    return place(jet, { x: along * Math.cos(bearing) + aside.x * out, y: s + c * up, z: along * Math.sin(bearing) + aside.z * out })
  }
  const span = (a: ReturnType<typeof at>, b: ReturnType<typeof at>) => a.ahead && b.ahead && pen.line(a.x, a.y, b.x, b.y)
  const turn = Math.atan2(aside.x * jet.up.x + aside.z * jet.up.z, aside.x * jet.right.x + aside.z * jet.right.z)
  for (let step = -18; step <= 18; step++) {
    const elevation = step * 5 * D, sign = Math.sign(step), middle = at(elevation, 0, 0)
    if (!middle.ahead || !inside(middle.x, middle.y, -t(3)) || middle.y < FIELD.bottom + t(0.25)) continue
    for (const side of [-1, 1]) {
      const inner = side * t(LADDER.inner), outer = side * t(step ? LADDER.outer : 3.4), long = outer - inner
      if (sign >= 0) span(at(elevation, inner, 0), at(elevation, outer, 0))
      else for (let i = 0; i < 3; i++) span(at(elevation, inner + long * (i / 3 + 0.02), 0), at(elevation, inner + long * (i / 3 + 0.24), 0))
      if (!step) continue
      span(at(elevation, outer, 0), at(elevation, outer, -sign * t(LADDER.tab)))
      const note = at(elevation, side * t(LADDER.note), -sign * t(0.16))
      const half = t(0.27), over = note.y < COLUMN.top && (note.x - half < COLUMN.left || note.x + half > COLUMN.right)
      if (note.ahead && !over && inside(note.x, note.y, SMALL / 2)) pen.text(String(Math.abs(step * 5)), note.x, note.y, SMALL, 'center', turn)
    }
  }
}

// marker is the total velocity vector: a ring with wings and a dot in it, and at the
// glass's side, where the wind has carried it off, an arrowhead on its wing.
function marker(pen: Pen, x: number, y: number, off: number): void {
  const r = t(0.24)
  pen.ring(x, y, r)
  for (const side of [-1, 1]) {
    pen.line(x + side * r, y, x + side * t(1.31), y)
    if (side === off) for (const up of [-1, 1]) pen.line(x + side * t(1.31), y, x + side * t(1.05), y + up * t(0.2))
  }
  pen.dot(x, y, t(0.05))
}

// tape is the heading along the foot, or what is being typed.
function tape(pen: Pen, s: State): void {
  if (s.written !== null) {
    say(pen, s.written, 0, -14.8, 'center')
    return
  }
  const now = turned(s.heading)
  for (let k = Math.ceil((now - 14) / 5); k * 5 <= now + 14; k++) {
    const x = (k * 5 - now) * TAPE
    pen.line(t(x), t(-15.06), t(x), t(-15.2))
    if (k % 2 === 0) say(pen, digits(((k / 2) % 36 + 36) % 36, 2), x, -14.76, 'center')
  }
  for (const [a, b] of [[-0.22, -0.02], [0.22, -0.02]]) pen.line(0, t(-15.24), t(a), t(-15.36 + b))
  pen.line(t(-0.22), t(-15.38), t(0.22), t(-15.38))
  if (!s.steer) return
  const to = turned(s.steer.bearing), off = ((to - now + 540) % 360) - 180, x = off * TAPE
  if (Math.abs(off) <= 14) for (const side of [-0.05, 0.05]) pen.line(t(x + side), t(-15.24), t(x + side), t(-15.48))
  else {
    const side = off > 0 ? 1 : -1
    say(pen, digits(Math.round(to) % 360, 3), side * 2.31, -15.36, off > 0 ? 'left' : 'right')
    pen.line(t(side * 1.8), t(-15.36), t(side * 2.14), t(-15.36))
    solid(pen, t(side * 2.2), t(-15.36), side, 0, t(0.24), t(0.1))
  }
}

// destination is the tadpole: a ring that lies off the marker the way the steerpoint
// does, along the horizon, its double tail pointing round to it.
function destination(pen: Pen, s: State, jet: Seen, x: number, y: number): void {
  if (!s.steer) return
  const off = ((turned(s.steer.bearing - s.heading) + 180) % 360) - 180, r = t(0.2)
  const level = { x: -jet.forward.z, z: jet.forward.x }, size = Math.hypot(level.x, level.z) || 1
  const right = (level.x * jet.right.x + level.z * jet.right.z) / size, up = (level.x * jet.up.x + level.z * jet.up.z) / size
  const out = t(within(off / jet.scale, -4.6, 4.6)), cx = x + out * right, cy = within(y + out * up, FIELD.bottom + r, FIELD.top - r)
  const sin = Math.sin(off * D), cos = Math.cos(off * D)
  pen.ring(cx, cy, r)
  for (const side of [-1, 1]) {
    const wide = side * t(0.05)
    pen.line(cx + r * sin + wide * cos, cy + r * cos - wide * sin, cx + t(0.75) * sin + wide * cos, cy + t(0.75) * cos - wide * sin)
  }
}

// reticle is the ring the gun and the bombs share: marks outside it at the quarters, a
// dot in the middle, and inside it a bar that runs clockwise from the top, an hour to a
// thousand feet of range. Its size is an angle on the world, which a target is measured
// against, so share is what it is drawn at of its own.
function reticle(pen: Pen, x: number, y: number, range: number | null, least: number | null, share: number): void {
  const r = t(RING) * share, at = (angle: number, radius: number): [number, number] => [x + Math.sin(angle) * radius, y + Math.cos(angle) * radius]
  pen.ring(x, y, r)
  for (let k = 0; k < 4; k++) pen.line(...at((k * Math.PI) / 2, r), ...at((k * Math.PI) / 2, r + t(0.21) * share))
  pen.dot(x, y, t(0.05))
  if (least !== null) {
    const angle = least * Math.PI * 2
    solid(pen, ...at(angle, r - t(0.38) * share), -Math.sin(angle), -Math.cos(angle), t(0.26) * share, t(0.13) * share)
  }
  if (range === null) return
  const end = within(range / SPAN, 0, 1) * Math.PI * 2, points: number[] = []
  for (let k = 0; k <= 36; k++) points.push(...at((end * k) / 36, r - t(0.08) * share))
  pen.path(points)
  pen.line(...at(end, r - t(0.08) * share), ...at(end, r - t(0.3) * share))
}
const distance = (metres: number) => {
  const miles = metres * MILES
  return miles < 9.95 ? miles.toFixed(1) : String(Math.round(miles)) // i18n-format-ok: the jet's own display
}

// The gun's cross stands at its bore. Its aim is a ring or a cross on the ground its
// rounds would strike, a lead for a man driving at 20 knots either side of the dot.
function bore(pen: Pen, jet: Seen): void {
  const y = brought(jet, -Math.tan(BORE))
  pen.line(t(-0.36), y, t(0.36), y)
  pen.line(0, y + t(0.36), 0, y - t(0.36))
}
function gun(pen: Pen, s: State, jet: Seen, level: number): void {
  const { sight, shot } = s, share = 1 / jet.scale, caret = 0.978 + within(1 - s.clear / 5, 0, 2) * 0.022 // at the top's left while five seconds or more are left
  const aim = shot && place(jet, shot.toward), seen = !!aim && aim.ahead && inside(aim.x, aim.y)
  if (sight === 2 || sight === 3) {
    const places = s.ranges.map((one) => place(jet, one)).filter((one) => one.ahead)
    if (!places.length) return
    if (sight === 3) return plus(pen, places[0].x, places[0].y, null)
    reticle(pen, places[0].x, places[0].y, null, null, share)
    for (const one of places.slice(1)) pen.dot(one.x, one.y, t(0.05))
    return
  }
  // with no answer on the glass the sight waits where the farthest one would be
  const far = s.ranges[2] && place(jet, s.ranges[2]), at = seen ? aim! : far?.ahead ? far : { x: 0, y: t(-7), ahead: true }
  if (sight === 1) plus(pen, at.x, at.y, seen ? caret : null)
  else {
    reticle(pen, at.x, at.y, seen ? shot!.range : null, seen ? caret : null, share)
    if (seen) {
      const lead = (10.3 * shot!.time * share) / Math.max(shot!.range, 1), cos = Math.cos(level), sin = Math.sin(level)
      for (const side of [-1, 1]) pen.line(at.x + side * lead * cos + t(0.1) * sin, at.y + side * lead * sin - t(0.1) * cos, at.x + side * lead * cos - t(0.1) * sin, at.y + side * lead * sin + t(0.1) * cos)
    }
  }
  if (seen) pen.text(distance(shot!.range), at.x, at.y - (sight === 1 ? t(1.1) : t(RING) * share + t(0.77)), LARGE, 'center', 0)
  else cross(pen, at.x, at.y, t(0.3))
}
function plus(pen: Pen, x: number, y: number, caret: number | null): void {
  for (const [a, b] of [[1, 0], [0, 1], [-1, 0], [0, -1]]) pen.line(x + a * t(0.12), y + b * t(0.12), x + a * t(0.6), y + b * t(0.6))
  if (caret === null) return
  pen.line(x - t(0.25), y + t(0.6), x + t(0.25), y + t(0.6))
  const v = y + t(0.6) - (caret - 0.978) * t(13)
  pen.path([x + t(0.3), v, x + t(0.55), v + t(0.12), x + t(0.55), v - t(0.12), x + t(0.3), v])
}

// bomb is where the one chosen would land if let go now, a line up from it to the
// marker with the least range's staple on it. While that lies under the glass the
// ring waits at its foot, dashed. Toward a place marked, a line to steer by with the
// cue that comes down it as the time to let go does. A rocket is aimed as the gun is, by
// the ring alone, RKT under it and, past the range bar's reach, how far it would go.
function bomb(pen: Pen, s: State, jet: Seen, x: number, y: number): void {
  const at = s.fall && place(jet, s.fall.toward), share = 1 / jet.scale, r = t(RING) * share
  if (!at || !at.ahead) return
  const cx = within(at.x, FIELD.left + r, FIELD.right - r), cy = within(at.y, FIELD.bottom + r, FIELD.top - r), seen = cx === at.x && cy === at.y
  const long = Math.hypot(cx - x, cy - y) || 1, dx = (cx - x) / long, dy = (cy - y) / long, close = s.fall!.range < s.least
  if (s.rocket) {
    const near = s.fall!.range < SPAN, under = cy - r - t(0.77)
    reticle(pen, cx, cy, s.mode === 'CCIP' && near ? s.fall!.range : null, null, share)
    if (seen) pen.text('RKT', cx, under, SMALL, 'center', 0)
    if (seen && s.mode === 'CCIP' && !near) pen.text(distance(s.fall!.range), cx, under - t(0.62), SMALL, 'center', 0)
  } else reticle(pen, cx, cy, s.fall!.range, seen ? s.least / SPAN : null, share)
  if (close && !s.rocket) cross(pen, cx, cy, t(0.6))
  if (long > r && !s.rocket) for (let k = 0, from = t(0.3), to = long - r, step = seen ? to : t(0.7); from + k * step < to; k++) {
    const a = from + k * step, b = Math.min(to, seen ? to : a + t(0.4))
    pen.line(x + dx * a, y + dy * a, x + dx * b, y + dy * b)
  }
  if (seen && long > r + t(1) && !s.rocket) {
    const up = within(1 - s.least / Math.max(s.fall!.range, 1), 0.05, 0.95) * (long - r), px = x + dx * (long - r - up), py = y + dy * (long - r - up)
    pen.path([px - dy * t(0.3) + dx * t(0.2), py + dx * t(0.3) + dy * t(0.2), px - dy * t(0.3), py + dx * t(0.3), px + dy * t(0.3), py - dx * t(0.3), px + dy * t(0.3) + dx * t(0.2), py - dx * t(0.3) + dy * t(0.2)])
  }
  if (s.release) {
    const line = x + t(within((s.release.off / D) * share, -5, 5)), cue = within(cy + t(within(s.release.time * 0.7, -2, 12)), FIELD.bottom, FIELD.top - t(0.2))
    pen.line(line, FIELD.bottom, line, FIELD.top)
    pen.ring(line, cue, t(0.15))
    pen.dot(line, cue, t(0.04))
    if (Math.abs(s.release.off) > 5 * D) cross(pen, line, cue, t(0.25))
    pen.text(String(Math.max(0, Math.round(s.release.time))), cx + r + t(0.3), cy - t(0.5), SMALL, 'left', 0)
  } else if (s.mode === 'CCIP' && !seen) pen.text(String(Math.round(s.fall!.time)), cx + r + t(0.3), cy - t(0.5), SMALL, 'left', 0)
}

// maverick is a wheel on what its seeker looks at, flashing at the glass's side while
// that lies off it, and the staple of its reach with the range as a caret.
function maverick(pen: Pen, s: State, jet: Seen): void {
  const m = s.missile!, look = m.toward && place(jet, m.toward)
  const at = look?.ahead ? look : { x: 0, y: brought(jet, -Math.tan(BORE)) - t(2), ahead: true }, r = t(0.7)
  const x = within(at.x, FIELD.left + r, FIELD.right - r), y = within(at.y, FIELD.bottom + r, FIELD.top - r)
  if ((x === at.x && y === at.y) || s.time % 0.5 < 0.3) {
    pen.ring(x, y, r)
    for (let k = 0; k < 8; k++) {
      const c = Math.cos((k * Math.PI) / 4), v = Math.sin((k * Math.PI) / 4)
      pen.line(x + c * t(0.25), y + v * t(0.25), x + c * r, y + v * r)
    }
    pen.dot(x, y, t(0.04))
    if (m.range !== null) pen.text(distance(m.range), x, y - t(1.15), SMALL, 'center', 0)
    if (m.range !== null && m.range < m.least) cross(pen, x, y, r)
  }
  const top = 15 / MILES, spot = (range: number) => t(-11.3 + (within(range, 0, top) / top) * 5.4), edge = t(3.35)
  for (const end of [0, top]) pen.line(edge - t(0.18), spot(end), edge + t(0.18), spot(end))
  pen.path([edge + t(0.22), spot(m.most), edge, spot(m.most), edge, spot(m.least), edge + t(0.22), spot(m.least)])
  if (m.range === null) return
  const v = spot(m.range)
  pen.path([edge - t(0.35), v + t(0.15), edge - t(0.08), v, edge - t(0.35), v - t(0.15)])
  pen.text(distance(m.range), edge - t(0.45), v, SMALL, 'right', 0)
}

// air is the funnel a target's wings touch at the range it fits, and the Sidewinder's
// ring where it looks, steady once it has him.
function air(pen: Pen, s: State, jet: Seen): void {
  const rows = s.shots.map((one) => ({ ...place(jet, one.toward), half: one.half / jet.scale })).filter((one) => one.ahead)
  for (let i = 1; i < rows.length; i++) {
    const a = rows[i - 1], b = rows[i], long = Math.hypot(b.x - a.x, b.y - a.y) || 1, x = -(b.y - a.y) / long, y = (b.x - a.x) / long
    for (const side of [-1, 1]) pen.line(a.x + side * x * a.half, a.y + side * y * a.half, b.x + side * x * b.half, b.y + side * y * b.half)
  }
  if (!s.seeker) return
  const at = place(jet, s.seeker), r = t(0.72)
  if (!at.ahead) return
  const x = within(at.x, FIELD.left + r, FIELD.right - r), y = within(at.y, FIELD.bottom + r, FIELD.top - r)
  pen.ring(x, y, r)
  if (s.ready) pen.ring(x, y, r - t(0.12))
}

// blocks are the numbers at both sides.
function blocks(pen: Pen, s: State): void {
  const speed = s.airspeed * KNOTS, two = (value: number) => digits(Math.floor(value), 2)
  say(pen, within(s.load, -9.9, 9.9).toFixed(1), -4.62, -4.76) // i18n-format-ok: the jet's own display
  if (!s.alert || s.time % 0.6 < 0.36) say(pen, `${Math.round(Math.max(0, speed))}${s.reading}`, -3.7, -8.63, 'right', LARGE)
  say(pen, s.source, -4.62, -10.45)
  say(pen, 'M', -4.02, -10.45)
  say(pen, 'A', -4.02, -11)
  if (s.laser) say(pen, s.laser, -4.62, -11.6)
  if (s.mode === 'NAV' || s.mode === 'GUNS' || s.mode === 'AIR') say(pen, `${s.gun.load}/${Math.round(s.gun.rounds / 10) * 10}`, -3.62, -12.35, 'right')
  else if (s.missile && s.profile) say(pen, `${s.profile.stations} ${s.missile.status}`, -3.62, -12.35, 'right')
  else if (s.profile) say(pen, s.profile.release, -3.62, -12.35, 'right')
  if (s.profile && s.mode !== 'NAV' && s.mode !== 'GUNS') {
    say(pen, s.profile.name, -3.62, -13.04, 'right')
    if (!s.missile) say(pen, s.profile.stations, -3.62, -13.75, 'right')
  }
  say(pen, s.arm, -3.62, -14.52, 'right')

  say(pen, String(Math.round((s.altitude * FEET) / 10) * 10), 4.01, -8.49, 'left', LARGE)
  say(pen, String(Math.round(Math.asin(within(s.path.y, -1, 1)) / D)), 5, -9.4, 'right', LARGE)
  const height = s.radar === null ? Infinity : s.radar * FEET
  say(pen, height > 5000 ? 'XXXXR' : `${Math.round(height / 10) * 10}R`, 3.64, -12.25)
  if (s.steer) {
    const { number, name, range, time, altitude } = s.steer
    say(pen, name ? `${number}/${name.toUpperCase().slice(0, 12)}` : String(number), 3.64, -12.94)
    say(pen, `${distance(range)}M/${altitude === null ? 'DTS' : Math.round(altitude * FEET)}`, 3.64, -13.66)
    if (time !== null && time < 5999) say(pen, `:${two(time / 60)}:${two(time % 60)}`, 3.64, -14.38)
  }
  if (s.hack !== null) say(pen, `${two(s.hack / 60)}:${two(s.hack % 60)}`, 3.64, -15.1)
  else say(pen, `${two((s.clock / 3600) % 24)}:${two((s.clock / 60) % 60)}:${two(s.clock % 60)}`, 3.64, -15.1)
}

// draw puts the symbols on the glass, head being the way the jet points. The pen draws
// all it is given scale times larger than life about LEGIBLE's middle.
export function draw(on: Pen, s: State, head: Head, scale = 1): void {
  const jet: Seen = { forward: head.forward, right: head.right, up: head.up, scale }
  const line = (x0: number, y0: number, x1: number, y1: number): void => {
    const kept = clip(x0, y0, x1, y1)
    if (kept) on.line(...kept)
  }
  const round = (radius: number, x: number, y: number) => inside(x, y, radius)
  const pen: Pen = {
    line,
    path: (points) => {
      if (points.every((_, i) => i % 2 || inside(points[i], points[i + 1]))) on.path(points)
      else for (let i = 2; i < points.length; i += 2) line(points[i - 2], points[i - 1], points[i], points[i + 1])
    },
    ring: (x, y, radius) => {
      if (round(radius, x, y)) return on.ring(x, y, radius)
      for (let k = 0; k < 40; k++) line(x + radius * Math.cos((k * Math.PI) / 20), y + radius * Math.sin((k * Math.PI) / 20), x + radius * Math.cos(((k + 1) * Math.PI) / 20), y + radius * Math.sin(((k + 1) * Math.PI) / 20))
    },
    dot: (x, y, radius) => { if (round(radius, x, y)) on.dot(x, y, radius) },
    text: (words, x, y, size, align, turn) => on.text(words, x, y, size, align, turn, WIDE),
  }
  const flown = place(jet, s.path), where = flown.ahead ? flown : { x: 0, y: t(-4), ahead: true }
  const x = within(where.x, t(-5), t(5)), y = within(where.y, FIELD.bottom + t(0.3), FIELD.top - t(0.3))
  const level = Math.atan2(-jet.forward.z * jet.up.x + jet.forward.x * jet.up.z, -jet.forward.z * jet.right.x + jet.forward.x * jet.right.z)
  ladder(pen, jet, s.path)
  marker(pen, x, y, x === where.x ? 0 : Math.sign(where.x))
  if (s.mode !== 'CCRP') bore(pen, jet)
  if (s.mode === 'GUNS') gun(pen, s, jet, level)
  else if (s.mode === 'AIR') air(pen, s, jet)
  else if (s.missile) maverick(pen, s, jet)
  else if (s.mode !== 'NAV') bomb(pen, s, jet, x, y)
  destination(pen, s, jet, x, y)
  if (s.mark) {
    const at = place(jet, s.mark.toward), r = t(0.28)
    if (at.ahead) {
      const mx = within(at.x, FIELD.left + r, FIELD.right - r), my = within(at.y, FIELD.bottom + r, FIELD.top - r)
      pen.path([mx, my + r, mx + r, my, mx, my - r, mx - r, my, mx, my + r])
      if (s.mark.sound) pen.dot(mx, my, t(0.04))
      else cross(pen, mx, my, r)
    }
  }
  if (s.depression !== null) {
    const down = brought(jet, -Math.tan(s.depression / 1000)), r = t(RING) / scale
    for (let k = 0; k < 8; k++) pen.path(Array.from({ length: 5 }, (_, i) => (k * Math.PI) / 4 + (i * Math.PI) / 32).flatMap((a) => [Math.cos(a) * r, down + Math.sin(a) * r]))
    pen.dot(0, down, t(0.05))
  }
  tape(pen, s)
  blocks(pen, s)
}
