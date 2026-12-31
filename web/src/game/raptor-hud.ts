// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-22A's head-up display (claude/plans/air-f22.md, Cockpit). Its field is 30 by 25
// degrees (tools/f22/references, gs-cockpit). No picture of it lit is open to us, but its
// symbols come from the Air Force's standard set, MIL-STD-1787C, and a flight test
// report of 2008 draws that set to scale (afftc-tr-06-06, figures 4, 9, 14 and 28): every
// symbol of the flight stands here as measured there, its groups at the sides drawn in
// by 0.85 degrees and the heading let down by 0.3 to lie on the glass our jet has. The
// report does not name three of its marks: the triangle at the marker's port wing is
// taken for the acceleration, the arrow of the approach for the wind, and the arc's end
// for 45 degrees round to each 1,000 feet a minute. The targets' shapes are the
// displays' own (gs-cockpit). The reach scale and the weapon's words are guessed.
//
// Pure: the game says how the jet flies and gives a pen. Places are degrees off the
// jet's own line, x right and y up; from the design eye the glass shows 8 to each side,
// 2 up and 15.6 down.

import { CAPITAL, tangents, type Contact, type Field, type Flight, type Pen, type Vector } from './station'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852
const t = (degrees: number) => Math.tan(degrees * D)

export const FIELD: Field = { left: t(-15), right: t(15), bottom: t(-20), top: t(5) }

// ONSPEED is the angle of attack the approach is flown at, the flight core's own
// (world/games/air/aircraft/f22).
export const ONSPEED = 12

// The font's sizes: a capital stands 0.7 of them high, 0.63 degrees for the large and
// 0.53 for the small, and is drawn narrowed to the report's letters.
const LARGE = 0.9, SMALL = 0.75, SLIM = 0.62, NARROW = 0.87
const long = (words: string, size: number) => words.length * 0.55 * NARROW * size

// LEGIBLE is how the HUD view enlarges it (Symbols.legible): its smallest letters, about
// a line that leaves the whole of it in the picture.
export const LEGIBLE = { letter: t(SLIM) * CAPITAL, middle: t(-12) }

// Seen is the flight on a display drawn scale times larger than life, and lies where a
// direction in the world falls on it, so that it stays on the world all the same. What
// is an angle on the world is drawn a scale's part of its size.
type Seen = Flight & { scale: number }
function lies(f: Seen, toward: Vector): { x: number; y: number; ahead: boolean } {
  const at = tangents(f.body, toward)
  return { x: at.x / f.scale, y: LEGIBLE.middle + (at.y - LEGIBLE.middle) / f.scale, ahead: at.ahead }
}
const HEADING = { y: 1.15, foot: 0.28, half: 4.4, words: 3.75, squeeze: 5 } // the numbers' middle and the marks' foot; five degrees of heading to one of the glass
const DIAL = { x: 6.75, y: -6.1 } // the speed's to port and the height's to starboard
const SPEED = { radius: 1.05, clear: 1.3 }, HEIGHT = { radius: 1.45, clear: 1.75, arc: 1.6 } // clear: no line of the ladder crosses it
const ROWS = { y: -8.65, step: 0.7, label: 7.99, value: 5.8, right: 7.76 }
const LADDER = { inner: 0.98, outer: 2.78, tick: 0.42, dash: 0.41, step: 0.695 }
const BANK = { y: -6.15, low: -10.8, radius: 3.9 } // its middle, and the lowest that goes
const REACH = { x: 6.6, top: -10.7, bottom: -13.7 }

const digits = (value: number, width: number) => String(value).padStart(width, '0')
const turned = (radians: number) => ((radians / D) % 360 + 360) % 360
const within = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))
const inside = (x: number, y: number, margin = 0) => x >= FIELD.left + margin && x <= FIELD.right - margin && y >= FIELD.bottom + margin && y <= FIELD.top - margin

// put draws a line through points in degrees, x and y in turn.
const put = (pen: Pen, ...points: number[]) => pen.path(points.map(t))
const say = (pen: Pen, words: string, x: number, y: number, size = SMALL, align: 'left' | 'center' | 'right' = 'center') => pen.text(words, t(x), t(y), t(size), align, 0, NARROW)
const arc = (pen: Pen, x: number, y: number, radius: number, from: number, to: number) => // clockwise from straight up, degrees
  put(pen, ...Array.from({ length: Math.max(2, Math.ceil(Math.abs(to - from) / 10) + 1) }, (_, k, n = Math.max(1, Math.ceil(Math.abs(to - from) / 10))) => (from + ((to - from) * k) / n) * D).flatMap((a) => [x + radius * Math.sin(a), y + radius * Math.cos(a)]))
const box = (pen: Pen, x: number, y: number, wide: number, tall: number) => put(pen, x - wide, y - tall, x + wide, y - tall, x + wide, y + tall, x - wide, y + tall, x - wide, y - tall)

// NAMES are the stores as the displays write them.
export const NAMES: Record<string, string> = { gun: 'GUN', '9m': 'AIM-9M', '9x': 'AIM-9X', '120c': 'AIM-120C', tank: 'TANK' }
export const named = (store: string): string => NAMES[store] ?? store.toUpperCase()

// heading is the scale along the top, a number each ten degrees and a mark each five, and
// the heading itself boxed at its middle.
function heading(pen: Pen, f: Flight): void {
  const now = turned(f.heading - f.variation), { y, foot, half, words, squeeze } = HEADING, wide = 0.73, tall = 0.39
  for (let k = Math.ceil((now - half * squeeze) / 5); k * 5 <= now + half * squeeze; k++) {
    const x = (k * 5 - now) / squeeze
    put(pen, x, foot, x, foot + (k % 2 ? 0.22 : 0.33))
    if (k % 2 === 0 && Math.abs(x) < words && Math.abs(x) > wide + 0.45) say(pen, digits((((k / 2) % 36) + 36) % 36, 2), x, y)
  }
  box(pen, 0, y, wide, tall)
  say(pen, digits(Math.round(now) % 360, 3), 0, y)
  put(pen, 0, y - tall, 0, foot - 0.08)
  const mark = (to: number, wide: number) => {
    const off = ((turned(to - f.variation) - now + 540) % 360) - 180, x = within(off / squeeze, -half, half)
    put(pen, x - wide, foot, x - wide, foot + 0.4, x + wide, foot + 0.4, x + wide, foot)
  }
  if (f.steer) mark(f.steer.bearing, 0.12)
  if (f.autopilot.on && f.autopilot.heading !== null) mark(f.autopilot.heading, 0.28)
}

// tall writes a height with its thousands larger than the rest, about x, or ending there,
// and answers how wide it is.
function tall(pen: Pen, feet: number, x: number, y: number, align: 'center' | 'right', step = 10): number {
  const whole = String(Math.round(feet / step) * step), cut = whole.replace('-', '').length > 3 ? whole.length - 3 : whole.length
  const first = whole.slice(0, cut), rest = whole.slice(cut), wide = long(first, LARGE) + long(rest, SMALL), end = align === 'right' ? x : x + wide / 2
  say(pen, first, end - long(rest, SMALL), y, LARGE, 'right')
  if (rest) say(pen, rest, end, y - ((LARGE - SMALL) * CAPITAL) / 2, SMALL, 'right')
  return wide
}

// dial is ten dots round a number so wide and of that size, and a needle from the ring in:
// one turn to a hundred knots, or to a thousand feet.
function dial(pen: Pen, x: number, radius: number, turn: number, long: number, size: number, held: boolean): void {
  const { y } = DIAL, a = turn * 2 * Math.PI, sin = Math.sin(a), cos = Math.cos(a)
  for (let k = 0; k < 10; k++) pen.dot(t(x + radius * Math.sin(k * 36 * D)), t(y + radius * Math.cos(k * 36 * D)), t(0.055))
  const wide = long / 2 + (held ? 0.06 : 0.03), tall = (CAPITAL * size) / 2 + (held ? 0.09 : 0.06), out = radius * 0.94
  const from = Math.max(out - radius / 2, Math.min(wide / Math.abs(sin), tall / Math.abs(cos))) // short beside the number, never on it
  if (from < out) put(pen, x + sin * out, y + cos * out, x + sin * from, y + cos * from)
  if (held) box(pen, x, y, wide - 0.03, tall - 0.03)
}

// alpha is the letter, which the displays' face lacks, x its port edge.
const alpha = (pen: Pen, x: number, y: number) => put(pen, ...[0.62, 0.23, 0.44, 0.02, 0.32, -0.18, 0.18, -0.26, 0.05, -0.18, 0, 0, 0.05, 0.18, 0.18, 0.26, 0.32, 0.18, 0.44, -0.02, 0.62, -0.23].map((v, k) => v + (k % 2 ? y : x)))

function numbers(pen: Pen, f: Flight): void {
  const speed = Math.max(0, f.airspeed) * KNOTS, feet = f.altitude * FEET, { x, y } = DIAL
  const words = String(Math.round(speed)), size = words.length > 3 ? SMALL : LARGE
  say(pen, words, -x, y, size)
  dial(pen, -x, SPEED.radius, (speed % 100) / 100, long(words, size), size, f.autopilot.throttle)
  dial(pen, x, HEIGHT.radius, (((feet % 1000) + 1000) % 1000) / 1000, tall(pen, feet, x, y, 'center'), LARGE, f.autopilot.on && f.autopilot.altitude !== null)
  const climb = Math.round((f.climb * FEET * 60) / 10) * 10, round = within((climb / 1000) * 45, -170, 170) // from nine o'clock, over the top in a climb
  put(pen, x - HEIGHT.arc - 0.2, y, x - HEIGHT.arc, y)
  if (Math.abs(round) > 1) arc(pen, x, y, HEIGHT.arc, -90, round - 90)
  const row = (k: number) => ROWS.y - k * ROWS.step
  const left: [string, string][] = [['GS', String(Math.round(f.groundspeed * KNOTS))], ['M', f.mach.toFixed(2)], ['G', f.load.toFixed(1)], ['', (f.alpha / D).toFixed(1)]] // i18n-format-ok: the jet's own display
  left.forEach(([label, value], k) => {
    if (label) say(pen, label, -ROWS.label, row(k), SMALL, 'left')
    else alpha(pen, -ROWS.label, row(k))
    say(pen, value, -ROWS.value, row(k), SMALL, 'right')
  })
  say(pen, `${climb} FPM`, ROWS.right, row(0), SMALL, 'right')
  if (f.radar !== null) {
    const above = f.radar * FEET, wide = tall(pen, above, ROWS.right, row(1), 'right', above < 1000 ? 1 : 10)
    say(pen, 'R', ROWS.right - wide - 0.12, row(1), LARGE, 'right')
  }
  if (!f.steer) return
  const miles = f.steer.range * MILES, time = f.steer.time, from = f.target ? -15.1 : -11.45 // under the reach scale while that is shown, where the glass ends below it
  say(pen, `${digits(f.steer.number, 2)} ${digits(Math.round(turned(f.steer.bearing - f.variation)) % 360, 3)}/${miles < 100 ? miles.toFixed(1) : Math.round(miles)}`, ROWS.right + (f.target ? 0 : 0.15), from, SMALL, 'right') // i18n-format-ok: the jet's own display
  if (f.target) return
  if (time !== null && time < 36000) say(pen, `${Math.floor(time / 60)}:${digits(Math.floor(time % 60), 2)}`, ROWS.right - 0.4, from - ROWS.step, SMALL, 'right')
  if (f.selected.course !== null) say(pen, `CRS ${digits(Math.round(turned(f.selected.course - f.variation)) % 360, 3)}`, ROWS.right + 0.15, from - 2 * ROWS.step, SMALL, 'right')
}

// bank is the scale under the marker, and goes down with it once a slow jet's hangs low: marks at 10, 20 and 30 degrees either side, at 45
// and 60 on the side the jet leans to once it is past 30, a pointer to the ground and,
// under that, a bar the way a slip ball would lie. A chosen weapon's words take its place.
function bank(pen: Pen, f: Seen): void {
  const { radius } = BANK, low = f.path ? Math.atan(lies(f, f.path).y) / D : 0, y = within(low, BANK.low, BANK.y)
  const tick = (degrees: number, half: number) => { const s = Math.sin(degrees * D), c = Math.cos(degrees * D); put(pen, s * (radius - half), y - c * (radius - half), s * (radius + half), y - c * (radius + half)) }
  box(pen, 0, y - radius, 0.06, 0.2)
  for (const side of [-1, 1]) for (const degrees of [10, 20, 30, ...(f.roll * side > 30 * D ? [45, 60] : [])]) tick(side * degrees, degrees % 30 ? 0.1 : 0.19)
  const s = Math.sin(f.roll), c = Math.cos(f.roll), at = (across: number, out: number) => [across * c + s * (radius + out), y + across * s - c * (radius + out)]
  const off = within(f.side * 2.5, -0.6, 0.6)
  put(pen, ...at(0, 0.26), ...at(0.2, 0.56), ...at(-0.2, 0.56), ...at(0, 0.26))
  put(pen, ...at(off - 0.22, 0.64), ...at(off + 0.22, 0.64), ...at(off + 0.24, 0.76), ...at(off - 0.24, 0.76), ...at(off - 0.22, 0.64))
}

// clear draws what of a line lies outside the two dials, the boxed heading and the blocks
// of readings at the sides, which keep the horizon and the ladder off their numbers.
type Place = { x: number; y: number; ahead: boolean }
const KEPT = [{ x: t(-DIAL.x), y: t(DIAL.y), r: t(SPEED.clear) }, { x: t(DIAL.x), y: t(DIAL.y), r: t(HEIGHT.clear) }, { x: 0, y: t(HEADING.y), r: t(0.85) }]
// blocks are where numbers, reach and weapon write.
type Block = { left: number; right: number; top: number; bottom: number }
function blocks(f: Seen): Block[] {
  const all = [[-8.1, -5.7, ROWS.y + 0.4, ROWS.y - 3 * ROWS.step - 0.4], [4.8, 7.9, ROWS.y + 0.4, ROWS.y - (f.radar === null ? 0 : ROWS.step) - 0.4]]
  if (f.target) all.push([4.9, 7.9, REACH.top + 0.85, -14.7])
  if (f.steer) all.push(f.target ? [3.7, 7.9, -14.7, -15.5] : [3.7, 8, -11.05, -11.45 - (f.selected.course === null ? 1 : 2) * ROWS.step - 0.4])
  if (f.weapon && f.mode !== 'navigation') all.push([-8.1, -5, -13, -15.4])
  return all.map(([left, right, top, bottom]) => ({ left: t(left), right: t(right), top: t(top), bottom: t(bottom) }))
}
const crowded = (x: number, y: number, margin = 0) => Math.abs(x) < t(HEADING.half + 0.1) + margin && y > t(HEADING.foot - 0.05) - margin && y < t(HEADING.y + 0.4) + margin // on the heading's scale, where the horizon is drawn and the ladder not
const hidden = (x: number, y: number, kept: Block[]) => crowded(x, y, t(0.2)) || KEPT.some((one) => Math.hypot(x - one.x, y - one.y) < one.r) || kept.some((one) => x > one.left - t(0.4) && x < one.right + t(0.4) && y < one.top + t(0.2) && y > one.bottom - t(0.2))
function clear(pen: Pen, a: Place, b: Place, kept: Block[] = []): void {
  if (!a.ahead || !b.ahead) return
  const dx = b.x - a.x, dy = b.y - a.y, square = dx * dx + dy * dy, cuts: [number, number][] = []
  for (const one of KEPT) {
    const ax = a.x - one.x, ay = a.y - one.y, half = (ax * dx + ay * dy) / square, root = half * half - (ax * ax + ay * ay - one.r * one.r) / square
    if (root > 0) cuts.push([-half - Math.sqrt(root), -half + Math.sqrt(root)])
  }
  for (const one of kept) {
    const span = (at: number, by: number, low: number, high: number) => by ? [(low - at) / by, (high - at) / by].sort((one, other) => one - other) : at > low && at < high ? [-Infinity, Infinity] : [Infinity, -Infinity]
    const across = span(a.x, dx, one.left, one.right), down = span(a.y, dy, one.bottom, one.top), enter = Math.max(across[0], down[0]), leave = Math.min(across[1], down[1])
    if (leave > enter) cuts.push([enter, leave])
  }
  let from = 0
  for (const [enter, leave] of [...cuts.sort((one, other) => one[0] - other[0]), [1, 1]]) {
    if (Math.min(enter, 1) > from) pen.line(a.x + dx * from, a.y + dy * from, a.x + dx * Math.min(enter, 1), a.y + dy * Math.min(enter, 1))
    from = Math.max(from, leave)
  }
}

// ladder is the horizon and a pair of lines each five degrees, about the way the jet
// goes. Above, straight and whole, a tick down at each outer end and the angle under the
// port one; below, three dashes a side that point their inner ends at the horizon by half
// their own angle, a tick up at those and the angle, below nought, over the port one's end.
function ladder(pen: Pen, f: Seen): void {
  const along = f.path && Math.hypot(f.path.x, f.path.z) > 0.02 ? f.path : f.body.forward
  const bearing = Math.atan2(along.z, along.x), aside = { x: -Math.sin(bearing), z: Math.cos(bearing) }
  const kept = blocks(f), middle = lies(f, along).x // caged with its marker to the glass's middle
  const at = (elevation: number, outward: number, upward = 0) => {
    const c = Math.cos(elevation), s = Math.sin(elevation), out = outward * f.scale, up = upward * f.scale, forward = c - s * up
    const place = lies(f, { x: forward * Math.cos(bearing) + aside.x * out, y: s + c * up, z: forward * Math.sin(bearing) + aside.z * out })
    return { ...place, x: place.x - middle }
  }
  const turn = Math.atan2(aside.x * f.body.up.x + aside.z * f.body.up.z, aside.x * f.body.right.x + aside.z * f.body.right.z)
  if (!ghost(pen, f, turn)) for (const side of [-1, 1]) clear(pen, at(0, side * t(LADDER.inner)), at(0, side * t(15)), kept)
  const note = (words: string, place: Place) => place.ahead && inside(place.x, place.y, t(0.4)) && !hidden(place.x, place.y, kept) && pen.text(words, place.x, place.y, t(SMALL), 'center', turn, NARROW)
  for (let step = -17; step <= 17; step++) {
    const elevation = step * 5 * D, here = at(elevation, 0), { inner, outer, tick, dash } = LADDER
    if (!step || !here.ahead || !inside(here.x, here.y, -t(3))) continue
    const bend = step < 0 ? Math.tan(elevation / 2) : 0
    const rung = (a: Place, b: Place) => crowded((a.x + b.x) / 2, (a.y + b.y) / 2) || clear(pen, a, b, kept)
    for (const side of [-1, 1]) {
      const place = (out: number, up = 0) => at(elevation, side * t(out), t(out - inner) * bend + up)
      if (step > 0) rung(place(inner), place(outer))
      else for (let k = 0; k < 3; k++) rung(place(inner + k * LADDER.step), place(inner + k * LADDER.step + dash))
      const end = step > 0 ? outer : inner
      rung(place(end), place(end, -Math.sign(step) * t(tick)))
    }
    if (step > 0) note(String(step * 5), at(elevation, -t(outer - 0.47), -t(0.37)))
    else note(String(step * 5), at(elevation, -t(outer + 0.1), t(outer - inner) * bend + t(0.55)))
  }
}

// ghost stands a row of dots at the glass's edge for a horizon that has left it, on the
// side it left by, and says whether it did.
function ghost(pen: Pen, f: Seen, turn: number): boolean {
  const lie = Math.asin(within(f.body.forward.y, -1, 1)), over = f.body.up.y < 0 ? -1 : 1 // + the horizon under the nose
  const down = { x: Math.sin(turn), y: -Math.cos(turn) }, away = (Math.tan(within(lie, -1.4, 1.4)) / f.scale) * over
  const way = away < 0 ? { x: -down.x, y: -down.y } : down, middle = t(-6), far = way.x ** 2 * t(7.9) + way.y ** 2 * t(way.y < 0 ? 9.45 : 5.4)
  const eye = lies(f, f.body.forward).y - middle // the jet's own line stands above the middle
  if (Math.abs(away) - eye * -way.y <= far) return false
  for (let k = -28; k < 28; k++) {
    const a = t(k * 0.32), b = t(k * 0.32 + 0.16), x = way.x * far, y = middle + way.y * far
    clear(pen, { x: x - way.y * a, y: y + way.x * a, ahead: true }, { x: x - way.y * b, y: y + way.x * b, ahead: true }, blocks(f))
  }
  return true
}

// path is the climb and dive marker, a ring open below with wings and a tail, kept to the
// glass's middle; the same in dashes, without its ring, where the jet truly goes when the
// wind or a slip takes it aside; and at its port wing a triangle that stands as far above
// it as the jet could climb and hold its speed. With the wheels down a bracket stands
// beside it for the angle of attack and the wind's arrow at the port side.
function path(pen: Pen, f: Seen): void {
  const place = f.path && lies(f, f.path)
  if (!place || !place.ahead) return
  const y = within(place.y, FIELD.bottom + t(0.8), FIELD.top - t(0.8)), r = t(0.31), wing = t(0.86)
  pen.path(Array.from({ length: 15 }, (_, k) => (-140 + k * 20) * D).flatMap((a) => [r * Math.sin(a), y + r * Math.cos(a)]))
  for (const side of [-1, 1]) pen.line(side * r, y, side * wing, y)
  pen.line(0, y + r, 0, y + t(0.57))
  if (Math.abs(place.x) > t(0.35)) {
    const x = within(place.x, FIELD.left + t(1), FIELD.right - t(1))
    for (let k = -2; k <= 2; k++) pen.line(x + t(k * 0.38 - 0.13), y, x + t(k * 0.38 + 0.13), y)
    pen.line(x, y, x, y + t(0.5))
  }
  if (f.grounded && f.groundspeed < 15) return
  const spare = y + within(Math.asin(within(f.acceleration, -1, 1)), -4 * D, 4 * D) / f.scale
  pen.path([-wing, spare, -wing - t(0.42), spare + t(0.2), -wing - t(0.42), spare - t(0.2), -wing, spare])
  if (f.director) {
    const c = Math.cos(f.roll), s = Math.sin(f.roll), aim = f.director.pitch / f.scale, x = f.director.roll * 0.12 * c - aim * s, up = y + f.director.roll * 0.12 * s + aim * c, h = t(0.3)
    pen.path([x - h, up, x, up + h, x + h, up, x, up - h, x - h, up])
  }
  if (f.gear < 0.5) return
  const edge = t(1.28), middle = y + within(ONSPEED * D - f.alpha, -4 * D, 4 * D) / f.scale
  pen.path([edge - t(0.26), middle + t(1), edge, middle + t(1), edge, middle - t(1), edge - t(0.26), middle - t(1)])
  const knots = Math.round(f.wind.speed * KNOTS)
  if (knots > 0) {
    const to = f.wind.from + Math.PI - f.heading, [a, b] = [Math.sin(to), Math.cos(to)], x = -5.9, up = -2
    put(pen, x - a * 0.48, up - b * 0.48, x + a * 0.48, up + b * 0.48)
    put(pen, x + a * 0.2 - b * 0.18, up + b * 0.2 + a * 0.18, x + a * 0.48, up + b * 0.48, x + a * 0.2 + b * 0.18, up + b * 0.2 - a * 0.18)
    say(pen, String(knots), x, up - 0.95)
  }
  if (f.landing) beam(pen, f, y)
}

// beam is the approach's two dashed needles about the marker, level with the horizon: the
// one across at the glide path's height and the one up and down at the runway's line, each
// with the other's scale on it, an open mark at one dot either side and a full one at two.
// Two dots are 2.5 degrees off the line and 0.7 off the path, as every such receiver has them.
const DOTS = { across: 2.5, up: 0.7 }
function beam(pen: Pen, f: Seen, y: number): void {
  if (!f.landing) return
  const c = Math.cos(f.roll), s = Math.sin(f.roll), at = (across: number, up: number) => [t(across) * c - t(up) * s, y + t(across) * s + t(up) * c]
  const line = -within((f.landing.across / D / DOTS.across) * 2, -2, 2), glide = -within((f.landing.up / D / DOTS.up) * 2, -2, 2)
  const needle = (place: (along: number) => number[]) => {
    for (let k = -4; k <= 4; k++) if (k % 2 || !k) pen.path([...place(k * 0.5 - 0.13), ...place(k * 0.5 + 0.13)])
    for (const side of [-1, 1]) {
      const [x, up] = place(side)
      pen.ring(x, up, t(0.13))
      for (const h of [0.13, 0.08, 0.03]) box(pen, Math.atan(place(side * 2)[0]) / D, Math.atan(place(side * 2)[1]) / D, h, h)
    }
  }
  needle((along) => at(along, glide))
  needle((along) => at(line, along))
}

// SHAPES are the displays' own: a triangle for the hostile, a square for the unknown.
// A friend is a ring.
const mark = (pen: Pen, one: Contact, x: number, y: number, h: number) => {
  if (one.kind === 'friend') pen.ring(x, y, h)
  else if (one.kind === 'unknown') pen.path([x - h, y - h, x + h, y - h, x + h, y + h, x - h, y + h, x - h, y - h])
  else pen.path([x - h, y - h, x + h, y - h, x, y + h, x - h, y - h])
}

// tracks are what the sensors hold. The chosen one stands larger with its own again
// within it once a shot would count, the displays' filled triangle; off the glass it is
// an arrow at the edge and how many degrees away it lies.
function tracks(pen: Pen, f: Seen): void {
  const chosen = f.target
  for (const one of f.contacts.filter((one) => !one.chosen).sort((a, b) => a.range - b.range).slice(0, 8)) {
    const at = lies(f, one.toward)
    if (at.ahead && inside(at.x, at.y, t(0.5))) mark(pen, one, at.x, at.y, t(0.28))
  }
  if (!chosen) return
  const at = lies(f, chosen.toward)
  if (at.ahead && inside(at.x, at.y, t(0.7))) {
    mark(pen, chosen, at.x, at.y, t(0.6))
    if (f.weapon?.ready && f.armed) mark(pen, chosen, at.x, at.y, t(0.3))
    return
  }
  const dot = (a: Vector) => a.x * chosen.toward.x + a.y * chosen.toward.y + a.z * chosen.toward.z
  const x = dot(f.body.right), y = dot(f.body.up), off = Math.hypot(x, y) || 1, middle = -7
  const [a, b] = [x / off, y / off], tip = { x: a * 5, y: middle + b * 5 }
  put(pen, a * 3.9, middle + b * 3.9, tip.x, tip.y)
  put(pen, tip.x - a * 0.45 - b * 0.3, tip.y - b * 0.45 + a * 0.3, tip.x, tip.y, tip.x - a * 0.45 + b * 0.3, tip.y - b * 0.45 - a * 0.3)
  say(pen, String(Math.round(Math.acos(within(dot(f.body.forward), -1, 1)) / D)), a * 3.3, middle + b * 3.3)
}

// reach is the scale at the right while a target is held: a round number of miles at
// its top, the shot's reach a bracket and the target a mark with its range.
function reach(pen: Pen, f: Flight): void {
  if (!f.target) return
  const miles = f.target.range * MILES, zone = f.mode === 'missile' ? f.zone : null
  const { x, top, bottom } = REACH, full = [5, 10, 20, 40, 80, 160].find((v) => v >= Math.max(miles, (zone?.most ?? 0) * MILES)) ?? 160
  const y = (m: number) => bottom + within((m * MILES) / full, 0, 1) * (top - bottom)
  put(pen, x + 0.3, top, x, top, x, bottom, x + 0.3, bottom)
  say(pen, String(full), x, top + 0.45)
  if (zone) {
    put(pen, x + 0.45, y(zone.most), x, y(zone.most))
    put(pen, x, y(zone.sure), x + 0.45, y(zone.sure), x + 0.45, y(zone.least), x, y(zone.least))
  }
  const v = y(f.target.range)
  put(pen, x - 0.4, v + 0.22, x - 0.06, v, x - 0.4, v - 0.22)
  say(pen, miles < 10 ? miles.toFixed(1) : String(Math.round(miles)), x - 0.55, v, SMALL, 'right') // i18n-format-ok: the jet's own display
  say(pen, String(Math.round(f.target.closure * KNOTS)), x, bottom - 0.5)
}

// gun is the two lines a fighter's wings touch at the range they fit, along where the
// rounds fired a moment ago are now, and the ring where they would pass the target.
const WING = 11 // m, a fighter's
function gun(pen: Pen, f: Seen): void {
  const rows = f.shots.map((shot) => ({ ...lies(f, shot.toward), half: WING / 2 / Math.max(shot.range, 1) / f.scale })).filter((shot) => shot.ahead)
  for (let i = 1; i < rows.length; i++) {
    const a = rows[i - 1], b = rows[i], long = Math.hypot(b.x - a.x, b.y - a.y) || 1, x = -(b.y - a.y) / long, y = (b.x - a.x) / long
    for (const side of [-1, 1]) pen.line(a.x + side * x * a.half, a.y + side * y * a.half, b.x + side * x * b.half, b.y + side * y * b.half)
  }
  const at = f.weapon?.toward && f.target && lies(f, f.weapon.toward)
  if (!at || !at.ahead) return
  pen.ring(at.x, at.y, t(0.6))
  pen.dot(at.x, at.y, t(0.07))
}

// nose is the jet's own line: a W, or with the gun chosen the cross its rounds leave by.
function nose(pen: Pen, f: Seen): void {
  const { y } = lies(f, f.body.forward), h = t(0.35)
  if (f.mode === 'gun') {
    pen.line(-h, y, h, y)
    pen.line(0, y - h, 0, y + h)
  } else pen.path([-0.6, 0, -0.3, 0, -0.15, -0.32, 0, -0.06, 0.15, -0.32, 0.3, 0, 0.6, 0].map((v, k) => (k % 2 ? y + t(v) : t(v))))
}

function weapon(pen: Pen, f: Seen): void {
  if (f.mode === 'navigation' || !f.weapon) return
  const { name, count, toward, time } = f.weapon, x = -DIAL.x
  say(pen, f.armed ? 'ARM' : 'SAFE', x, -13.4)
  say(pen, `${named(name)} ${name === 'gun' ? f.gun : count}`, x + 0.25, -14.2, SLIM)
  if (time !== null && Number.isFinite(time) && f.target) say(pen, String(Math.round(time)), x, -15) // none for a gun whose rounds never reach it
  if (f.mode === 'missile' && toward) { // where its seeker looks
    const at = lies(f, toward)
    if (at.ahead && inside(at.x, at.y, t(1.1))) for (let k = 0; k < 12; k += 2) pen.path([0, 1, 2].flatMap((i) => [at.x + t(1) * Math.sin((k + i / 2) * 30 * D), at.y + t(1) * Math.cos((k + i / 2) * 30 * D)]))
  }
  if (f.mode === 'gun') gun(pen, f)
  if (f.weapon.ready && f.armed && f.mode !== 'ground' && f.time % 0.5 < 0.36) say(pen, 'SHOOT', 0, -12.2) // within the ladder's gap
  f.rounds.filter((one) => one.time !== null).slice(0, 2).forEach((one, k) => say(pen, `${one.own ? 'A' : 'T'} ${Math.max(0, Math.round(one.time ?? 0))}`, 0, -14.2 - k * 0.8)) // s to go, A once its own seeker has the target
}

const ALARMS = { terrain: 'PULL UP', missile: 'MISSILE', gear: 'GEAR', stall: 'LOW SPEED' } as const

// draw puts the whole display on the glass. clutter is how much of it the pilot has
// taken off: 0 none, 1 the scales' small numbers and the ladder's, 2 all but the flight.
// The pen draws all it is given scale times larger than life about LEGIBLE's middle.
export function draw(pen: Pen, flight: Flight, clutter = 0, scale = 1): void {
  const f: Seen = { ...flight, scale }
  if (clutter < 2) heading(pen, f)
  numbers(pen, clutter ? { ...f, radar: null, steer: null } : f)
  nose(pen, f)
  ladder(pen, { ...f, ...(clutter ? { radar: null, steer: null } : {}), ...(clutter < 2 ? {} : { weapon: null, target: null }) })
  path(pen, f)
  if (clutter < 2 && f.mode === 'navigation') bank(pen, f)
  if (clutter < 2) {
    tracks(pen, f)
    reach(pen, f)
    weapon(pen, f)
  }
  if (f.alarm && f.time % 0.5 < 0.36) say(pen, ALARMS[f.alarm], 0, -8.6, LARGE)
}
