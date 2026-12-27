// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-22A's head-up display (claude/plans/air-f22.md, Cockpit). Its field is 30 by 25
// degrees and it shows the symbols the Air Force's Instrument Flight Center laid down
// for every fighter (tools/f22/references, gs-cockpit). No picture of it lit is open to
// us, so those are drawn as a tri-service study of them has them (NASA TM 4665, TRISTAR I,
// figures 7 to 9): round scales of ten dots for speed and height with the number
// inside and a needle, a heading scale along the top that runs a quarter of life, a
// climb and dive marker caged to the middle with a small triangle where the jet truly
// goes, and a ladder whose lines shorten away from the horizon, straight above it and
// bent below. The targets' shapes are the displays' own (gs-cockpit). Where the rest
// stands, the reach scale and the weapon's words are guessed.
//
// Pure: the game says how the jet flies and gives a pen. Places are degrees off the
// jet's own line, x right and y up; from the design eye the glass shows 8 to each side,
// 2 up and 17 down.

import { CAPITAL, tangents, type Contact, type Field, type Flight, type Pen, type Vector } from './station'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852
const t = (degrees: number) => Math.tan(degrees * D)

export const FIELD: Field = { left: t(-15), right: t(15), bottom: t(-20), top: t(5) }

// ONSPEED is the angle of attack the approach is flown at, the flight core's own
// (world/games/air/aircraft/f22).
export const ONSPEED = 12

const LARGE = 0.85, SMALL = 0.62, SLIM = 0.52 // the font's sizes: a capital stands 0.7 of them high, 0.43 degrees for the small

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
const HEADING = { y: -0.35, half: 3.6, squeeze: 4 }
const DIAL = { x: 6.2, y: -3.1, radius: 1.3 }
const LADDER = { inner: 1.1, outer: 3.6, least: 2.2, tick: 0.35 } // the outer end draws in to the least at the zenith
const REACH = { x: 6.6, top: -8.4, bottom: -12.6 }

const digits = (value: number, width: number) => String(value).padStart(width, '0')
const turned = (radians: number) => ((radians / D) % 360 + 360) % 360
const within = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))
const inside = (x: number, y: number, margin = 0) => x >= FIELD.left + margin && x <= FIELD.right - margin && y >= FIELD.bottom + margin && y <= FIELD.top - margin

// put draws a line through points in degrees, x and y in turn.
const put = (pen: Pen, ...points: number[]) => pen.path(points.map(t))
const say = (pen: Pen, words: string, x: number, y: number, size = SMALL, align: 'left' | 'center' | 'right' = 'center') => pen.text(words, t(x), t(y), t(size), align, 0)
const box = (pen: Pen, x: number, y: number, wide: number, tall: number) => put(pen, x - wide, y - tall, x + wide, y - tall, x + wide, y + tall, x - wide, y + tall, x - wide, y - tall)

// NAMES are the stores as the displays write them.
export const NAMES: Record<string, string> = { gun: 'GUN', '9m': 'AIM-9M', '9x': 'AIM-9X', '120c': 'AIM-120C', tank: 'TANK' }
export const named = (store: string): string => NAMES[store] ?? store.toUpperCase()

function heading(pen: Pen, f: Flight): void {
  const now = turned(f.heading - f.variation), { y, half, squeeze } = HEADING
  for (let k = Math.ceil((now - half * squeeze) / 5); k * 5 <= now + half * squeeze; k++) {
    const x = (k * 5 - now) / squeeze
    put(pen, x, y - 0.75, x, y - (k % 2 ? 0.92 : 1.05))
    if (k % 2 === 0 && Math.abs(x) < half - 0.3) say(pen, digits((((k / 2) % 36) + 36) % 36, 2), x, y - 0.3)
  }
  put(pen, -0.25, y - 1.6, 0, y - 1.15, 0.25, y - 1.6)
  const mark = (to: number, wide: number) => {
    const off = ((turned(to - f.variation) - now + 540) % 360) - 180, x = within(off / squeeze, -half, half)
    put(pen, x - wide, y - 1.2, x - wide, y - 0.75, x + wide, y - 0.75, x + wide, y - 1.2)
  }
  if (f.steer) mark(f.steer.bearing, 0.12)
  if (f.autopilot.on && f.autopilot.heading !== null) mark(f.autopilot.heading, 0.28)
}

// dial is ten dots round a number, and a needle from the ring in: one turn to a hundred
// knots, or to a thousand feet.
function dial(pen: Pen, x: number, turn: number, words: string, held: boolean): void {
  const { y, radius } = DIAL, a = turn * 2 * Math.PI, sin = Math.sin(a), cos = Math.cos(a)
  for (let k = 0; k < 10; k++) pen.dot(t(x + radius * Math.sin(k * 36 * D)), t(y + radius * Math.cos(k * 36 * D)), t(0.055))
  const size = words.length > 5 ? SLIM : SMALL, wide = held ? 1.03 : words.length * 0.3 * size + 0.03, tall = held ? 0.37 : (CAPITAL * size) / 2 + 0.08
  const from = Math.max(radius - 0.62, Math.min(wide / Math.abs(sin), tall / Math.abs(cos))) // short beside the number, never on it
  put(pen, x + sin * (radius - 0.08), y + cos * (radius - 0.08), x + sin * from, y + cos * from)
  say(pen, words, x, y, size)
  if (held) box(pen, x, y, 1, 0.34)
}

function numbers(pen: Pen, f: Flight): void {
  const speed = Math.max(0, f.airspeed) * KNOTS, feet = f.altitude * FEET, { x, y } = DIAL
  dial(pen, -x, (speed % 100) / 100, String(Math.round(speed)), f.autopilot.throttle)
  dial(pen, x, (((feet % 1000) + 1000) % 1000) / 1000, String(Math.round(feet / 10) * 10), f.autopilot.on && f.autopilot.altitude !== null)
  const left = [`M ${f.mach.toFixed(2)}`, `G ${f.load.toFixed(1)}`, `AOA ${(f.alpha / D).toFixed(1)}`] // i18n-format-ok: the jet's own display
  left.forEach((words, k) => say(pen, words, -x, y - 2.1 - k * 0.8))
  if (f.radar !== null) say(pen, `R ${Math.round((f.radar * FEET) / 10) * 10}`, x, y - 2.1)
  const climb = within((f.climb * FEET * 60) / 6000, -1, 1) // an arc outside the height's dots, as far round as the climb: 6000 ft/min its end
  if (Math.abs(climb) > 0.02) put(pen, ...Array.from({ length: 9 }, (_, k) => 90 * D - (k / 8) * climb * 80 * D).flatMap((a) => [x + 1.62 * Math.sin(a), y + 1.62 * Math.cos(a)]))
  if (!f.steer) return
  const miles = f.steer.range * MILES, time = f.steer.time
  say(pen, `${digits(f.steer.number, 2)} ${miles < 10 ? miles.toFixed(1) : Math.round(miles)}`, x, -14.2) // i18n-format-ok: the jet's own display
  if (time !== null && time < 36000) say(pen, `${Math.floor(time / 60)}:${digits(Math.floor(time % 60), 2)}`, x, -15)
}

// ladder is the horizon and a pair of lines each five degrees, about the way the jet
// goes: straight and whole above, dashed below and bent toward the horizon by half
// their own angle, a tick at each outer end toward it and the angle beside the port one.
function ladder(pen: Pen, f: Seen): void {
  const along = f.path && Math.hypot(f.path.x, f.path.z) > 0.02 ? f.path : f.body.forward
  const bearing = Math.atan2(along.z, along.x), aside = { x: -Math.sin(bearing), z: Math.cos(bearing) }
  const middle = lies(f, along).x // caged with its marker to the glass's middle
  const at = (elevation: number, outward: number, upward = 0) => {
    const c = Math.cos(elevation), s = Math.sin(elevation), out = outward * f.scale, up = upward * f.scale, forward = c - s * up
    const place = lies(f, { x: forward * Math.cos(bearing) + aside.x * out, y: s + c * up, z: forward * Math.sin(bearing) + aside.z * out })
    return { ...place, x: place.x - middle }
  }
  const span = (a: ReturnType<typeof at>, b: ReturnType<typeof at>) => a.ahead && b.ahead && pen.line(a.x, a.y, b.x, b.y)
  const turn = Math.atan2(aside.x * f.body.up.x + aside.z * f.body.up.z, aside.x * f.body.right.x + aside.z * f.body.right.z)
  for (const side of [-1, 1]) span(at(0, side * t(1.1)), at(0, side * t(10)))
  for (let step = -17; step <= 17; step++) {
    const elevation = step * 5 * D, sign = Math.sign(step), here = at(elevation, 0)
    if (!step || !here.ahead || !inside(here.x, here.y, -t(3))) continue
    const outer = LADDER.outer + ((LADDER.least - LADDER.outer) * Math.abs(step)) / 17, bend = sign < 0 ? Math.tan(-elevation / 2) : 0
    for (const side of [-1, 1]) {
      const place = (out: number, up = 0) => at(elevation, side * t(out), t(out - LADDER.inner) * bend + up)
      if (sign > 0) span(place(LADDER.inner), place(outer))
      else for (let i = 0; i < 4; i++) span(place(LADDER.inner + ((outer - LADDER.inner) * i) / 4), place(LADDER.inner + ((outer - LADDER.inner) * (i + 0.6)) / 4))
      span(place(outer), place(outer, -sign * t(LADDER.tick)))
    }
    const note = at(elevation, -t(outer + 0.7), t(outer + 0.7 - LADDER.inner) * bend)
    if (note.ahead && inside(note.x, note.y, t(0.4))) pen.text(String(Math.abs(step * 5)), note.x, note.y, t(SMALL), 'center', turn)
  }
}

// path is the climb and dive marker, a ring with wings and a tail kept to the glass's
// middle, and a small triangle where the jet truly goes when the wind or a slip takes it
// aside. With the wheels down a bracket stands beside it for the angle of attack, and
// the beam's two bars lie where the marker should be flown.
function path(pen: Pen, f: Seen): void {
  const place = f.path && lies(f, f.path)
  if (!place || !place.ahead) return
  const y = within(place.y, FIELD.bottom + t(0.8), FIELD.top - t(0.8)), r = t(0.32)
  pen.ring(0, y, r)
  for (const side of [-1, 1]) pen.line(side * r, y, side * t(1), y)
  pen.line(0, y + r, 0, y + t(0.7))
  if (Math.abs(place.x) > t(0.35)) {
    const x = within(place.x, FIELD.left + t(0.5), FIELD.right - t(0.5)), h = t(0.2)
    pen.path([x - h, y - h, x + h, y - h, x, y + h, x - h, y - h])
  }
  if (f.grounded && f.groundspeed < 15) return
  if (f.director) {
    const c = Math.cos(f.roll), s = Math.sin(f.roll), aim = f.director.pitch / f.scale, x = f.director.roll * 0.12 * c - aim * s, up = y + f.director.roll * 0.12 * s + aim * c, h = t(0.3)
    pen.path([x - h, up, x, up + h, x + h, up, x, up - h, x - h, up])
  }
  if (f.gear < 0.5) return
  const edge = -t(1.7), middle = y + within(ONSPEED * D - f.alpha, -4 * D, 4 * D) / f.scale
  pen.path([edge + t(0.3), middle + t(1), edge, middle + t(1), edge, middle - t(1), edge + t(0.3), middle - t(1)])
  pen.line(edge, middle, edge + t(0.3), middle)
  if (!f.landing) return
  const x = -within(f.landing.across, -2.5 * D, 2.5 * D) / f.scale, up = y - within(f.landing.up, -1 * D, 1 * D) / f.scale
  pen.line(x, y - t(1.4), x, y + t(1.4))
  pen.line(-t(1.4), up, t(1.4), up)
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

function weapon(pen: Pen, f: Seen): void {
  if (f.mode === 'gun' || f.mode === 'missile') { // the gun's line
    const { y } = lies(f, f.body.forward), long = t(0.35)
    pen.line(-long, y, long, y)
    pen.line(0, y - long, 0, y + long)
  }
  if (f.mode === 'navigation' || !f.weapon) return
  const { name, count, toward, time } = f.weapon, x = -DIAL.x
  say(pen, f.armed ? 'ARM' : 'SAFE', x, -13.4)
  say(pen, `${named(name)} ${name === 'gun' ? f.gun : count}`, x, -14.2, SLIM)
  if (time !== null && f.target) say(pen, String(Math.round(time)), x, -15)
  if (f.mode === 'missile' && toward) { // where its seeker looks
    const at = lies(f, toward)
    if (at.ahead && inside(at.x, at.y, t(1.1))) for (let k = 0; k < 12; k += 2) pen.path([0, 1, 2].flatMap((i) => [at.x + t(1) * Math.sin((k + i / 2) * 30 * D), at.y + t(1) * Math.cos((k + i / 2) * 30 * D)]))
  }
  if (f.mode === 'gun') gun(pen, f)
  if (f.weapon.ready && f.armed && f.mode !== 'ground' && f.time % 0.5 < 0.36) say(pen, 'SHOOT', 0, -12.2, LARGE)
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
  ladder(pen, f)
  path(pen, f)
  if (clutter < 2) {
    tracks(pen, f)
    reach(pen, f)
    weapon(pen, f)
  }
  if (f.alarm && f.time % 0.5 < 0.36) say(pen, ALARMS[f.alarm], 0, -8.6, LARGE)
}
