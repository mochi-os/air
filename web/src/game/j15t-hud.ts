// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The J-15T's head-up display (claude/plans/air-j15t.md, Cockpit). No photo shows one
// lit. The layout is what a J-11B simulator's shows (tools/j15t/references/cockpit,
// j11b-sim-panel): the heading boxed at the top middle, the speed boxed to port with an
// upright scale beside it, the height to starboard, the ladder between them. Everything
// else is guessed: the marks, the field, sized to the glass from the pilot's eye, and
// what each mode adds. Metric: km/h, m, m/s, km.
//
// Pure: the game says how the jet flies and gives a pen. Places are degrees off the
// jet's own line, x right and y up.
import { ALARMS, launch, MODES, named, runs, say, SCANS, SHIP } from './j15t-words'
import { schedule, type Keys } from './joints'
import { CAPITAL, tangents, type Contact, type Field, type Flight, type Language, type Pen, type Vector } from './station'

const D = Math.PI / 180
const HOURLY = 3.6 // km/h of a m/s
const t = (degrees: number) => Math.tan(degrees * D)

// FIELD is what the glass can show: its foot stands 20 degrees under the eye's level
// and its rounded top 8 above (tools/j15t/facts.json, the combiner).
export const FIELD: Field = { left: t(-15), right: t(15), bottom: t(-18.5), top: t(6.5) }

// ONSPEED is the angle of attack the bracket shows on the approach, the flight model's
// own (world/games/air/aircraft/j15t).
export const ONSPEED = 11

const LARGE = 0.72, SMALL = 0.54 // the font's sizes, a capital CAPITAL of them

// LEGIBLE has the HUD view, which draws no glass to keep within, draw the display larger
// than life about its middle, till the small letters read (seat.ts enlarged).
export const LEGIBLE = { letter: t(SMALL) * CAPITAL, middle: (FIELD.bottom + FIELD.top) / 2 }
const HEADING = { y: 4.9, step: 2.1, half: 4.4 } // ten degrees of heading are 2.1 of the glass
const SIDE = { x: 8.6, y: 0.2, half: 1.35, scale: 6.7, reach: 2.6 } // the two boxes, and the upright scales inboard of them
const BAR = { inner: 1.2, outer: 3.6, tick: 0.35 }
const HORIZON = { pieces: 5, long: 1.2 } // each way, ending clear of what stands under the two boxes, whose height it crosses near level flight
const RANGE = { x: 8.2, top: -6.4, bottom: -12.6 }

const digits = (value: number, width: number) => String(value).padStart(width, '0')
const turned = (radians: number) => ((radians / D) % 360 + 360) % 360
const within = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))
const inside = (x: number, y: number, margin = 0) => x >= FIELD.left + margin && x <= FIELD.right - margin && y >= FIELD.bottom + margin && y <= FIELD.top - margin

// World is where a direction in the world falls on the display while that is drawn times
// larger than life: marks and letters grow, and what lies on the world stays on it.
interface World { times: number; place: (toward: Vector) => ReturnType<typeof tangents> }
const world = (f: Flight, times: number): World => ({ times, place: (toward) => {
  const at = tangents(f.body, toward)
  return { ...at, x: at.x / times, y: LEGIBLE.middle + (at.y - LEGIBLE.middle) / times }
} })

// put draws a line through points in degrees, x and y in turn.
const put = (pen: Pen, ...points: number[]) => pen.path(points.map(t))
const box = (pen: Pen, x: number, y: number, wide: number, tall: number) => put(pen, x - wide, y - tall, x + wide, y - tall, x + wide, y + tall, x - wide, y + tall, x - wide, y - tall)

// words writes a line in either language: the letters in the glass's font, a Chinese
// character, which the font lacks, by its strokes.
export function words(pen: Pen, what: string, x: number, y: number, size = SMALL, align: 'left' | 'center' | 'right' = 'center'): void {
  const line = runs(what), [u, v, high] = [t(x), t(y), t(size)]
  if (line.runs.every((run) => 'letters' in run)) return pen.text(what, u, v, high, align, 0)
  const left = u - (align === 'center' ? line.wide / 2 : align === 'right' ? line.wide : 0) * high
  for (const run of line.runs) {
    if ('letters' in run) pen.text(run.letters, left + run.left * high, v, high, 'left', 0)
    else for (const line of run.lines) pen.path(line.map((value, k) => (k % 2 ? v + value * high : left + (run.left + value) * high)))
  }
}

function heading(pen: Pen, f: Flight): void {
  const now = turned(f.heading - f.variation), { y, step, half } = HEADING
  box(pen, 0, y, 1.15, 0.5)
  words(pen, digits(Math.round(now) % 360, 3), 0, y, LARGE)
  for (let k = Math.ceil((now - 25) / 5); k * 5 <= now + 25; k++) { // the tape under it
    const x = ((k * 5 - now) / 10) * step
    if (Math.abs(x) > half) continue
    put(pen, x, y - 0.75, x, y - (k % 2 ? 0.95 : 1.15))
    if (k % 2 === 0 && Math.abs(x) < half - 0.4) words(pen, digits((((k / 2) % 36) + 36) % 36, 2), x, y - 1.55, 0.46)
  }
  const bearing = f.autopilot.heading ?? f.steer?.bearing ?? null // where it is to turn to
  if (bearing === null) return
  const off = ((turned(bearing - f.variation) - now + 540) % 360) - 180, x = within((off / 10) * step, -half, half)
  put(pen, x - 0.25, y - 0.35 - 0.75, x, y - 0.75, x + 0.25, y - 0.35 - 0.75)
}

// scale is an upright line with a tick each unit and an arrow at a value, the way the
// simulator's stands beside its speed.
function scale(pen: Pen, side: -1 | 1, value: number, most: number): void {
  const { scale: x, y, reach } = SIDE
  put(pen, side * x, y - reach, side * x, y + reach)
  for (let k = -2; k <= 2; k++) put(pen, side * x, y + (k * reach) / 2, side * (x - 0.3), y + (k * reach) / 2)
  const at = y + within(value / most, -1, 1) * reach
  put(pen, side * (x + 0.45), at + 0.25, side * x, at, side * (x + 0.45), at - 0.25)
}

// numbers are the speed and the height in their boxes and what stands under each: the
// speed's gain beside the one, the climb beside the other.
function numbers(pen: Pen, f: Flight, language: Language): void {
  const { x, y, half } = SIDE, english = language === 'english'
  box(pen, -x - 0.35, y, half, 0.52)
  words(pen, String(Math.round(Math.max(0, f.airspeed) * HOURLY)), -x + half - 0.55, y, LARGE, 'right')
  scale(pen, -1, f.acceleration * 9.81 * HOURLY, 40) // km/h a second
  words(pen, `M ${f.mach.toFixed(2)}`, -x - 0.35, y - 1.15) // i18n-format-ok: the jet's own display
  words(pen, `${english ? 'A' : '攻角'} ${(f.alpha / D).toFixed(1)}`, -x - 0.35, y - 3.4) // i18n-format-ok: the jet's own display
  words(pen, `${english ? 'G' : '过载'} ${f.load.toFixed(1)}`, -x - 0.35, y - 4.25) // i18n-format-ok: the jet's own display
  if (f.autopilot.throttle) words(pen, english ? 'A/T' : '自动油门', -x - 0.35, y + 1.1)

  box(pen, x + 0.35, y, half + 0.1, 0.52)
  words(pen, String(Math.round(f.altitude / 10) * 10), x + half + 0.25, y, LARGE, 'right')
  scale(pen, 1, f.climb, 100)
  if (f.radar !== null) words(pen, `${english ? 'R' : '雷高'} ${Math.round(f.radar)}`, x + 0.35, y - 1.15)
  if (f.radar !== null && f.radar < f.floor && !f.grounded) box(pen, x + 0.35, y - 1.15, 1.6, 0.42)
  if (f.autopilot.on) words(pen, english ? 'A/P' : '自驾', x + 0.35, y + 1.1)
  if (!f.steer) return
  words(pen, `${digits(f.steer.number, 2)}  ${kilometres(f.steer.range)}`, x + 0.35, y - 3.4)
  if (f.steer.time !== null && f.steer.time < 36000) words(pen, `${digits(Math.floor(f.steer.time / 60), 2)}:${digits(Math.floor(f.steer.time % 60), 2)}`, x + 0.35, y - 4.25)
}
const kilometres = (metres: number) => (metres < 20000 ? (metres / 1000).toFixed(1) : String(Math.round(metres / 1000))) // i18n-format-ok: the jet's own display

// ladder is the horizon and a pair of bars each five degrees about the flight path's
// own bearing, solid above and dashed below, turned toward the horizon at their outer
// ends, a number by each ten. Its bars are marks and grow, their heights are the world's.
function ladder(pen: Pen, f: Flight, { times, place }: World): void {
  const along = f.path && Math.hypot(f.path.x, f.path.z) > 0.02 ? f.path : f.body.forward
  const bearing = Math.atan2(along.z, along.x), aside = { x: -Math.sin(bearing), z: Math.cos(bearing) }
  const at = (elevation: number, across: number, above = 0) => {
    const c = Math.cos(elevation), s = Math.sin(elevation), out = across * times, up = above * times, forward = c - s * up
    return place({ x: forward * Math.cos(bearing) + aside.x * out, y: s + c * up, z: forward * Math.sin(bearing) + aside.z * out })
  }
  const span = (a: ReturnType<typeof at>, b: ReturnType<typeof at>) => a.ahead && b.ahead && pen.line(a.x, a.y, b.x, b.y)
  const turn = Math.atan2(aside.x * f.body.up.x + aside.z * f.body.up.z, aside.x * f.body.right.x + aside.z * f.body.right.z)
  const clear = f.gear > 0.5 ? 1.2 : 0.9 // the gap the flight path's mark flies in
  for (const side of [-1, 1]) for (let i = 0; i < HORIZON.pieces; i++) span(at(0, side * t(clear + i * HORIZON.long)), at(0, side * t(clear + (i + 1) * HORIZON.long)))
  for (let step = -17; step <= 17; step++) {
    if (!step) continue
    const elevation = step * 5 * D, up = step > 0, middle = at(elevation, 0)
    if (!middle.ahead || !inside(middle.x, middle.y, -t(3))) continue
    for (const side of [-1, 1]) {
      const inner = side * t(BAR.inner), outer = side * t(BAR.outer)
      if (up) span(at(elevation, inner), at(elevation, outer))
      else for (let i = 0; i < 4; i++) span(at(elevation, inner + ((outer - inner) * i) / 4), at(elevation, inner + ((outer - inner) * (i + 0.6)) / 4))
      span(at(elevation, outer), at(elevation, outer, (up ? -1 : 1) * t(BAR.tick)))
      const note = at(elevation, side * t(BAR.outer + 0.7))
      if (step % 2 === 0 && note.ahead && inside(note.x, note.y, t(0.4))) pen.text(String(Math.abs(step * 5)), note.x, note.y, t(SMALL), 'center', turn)
    }
  }
}

// path is where the jet goes: a ring with wings and a fin. With the wheels down a
// bracket stands to port of it, level at the approach's angle of attack, and the
// landing beam is a cross that lies where the path should be steered.
function path(pen: Pen, f: Flight, { times, place }: World): void {
  const way = f.path && place(f.path)
  if (!way || !way.ahead) return
  const x = within(way.x, FIELD.left + t(1.2), FIELD.right - t(1.2)), y = within(way.y, FIELD.bottom + t(0.8), FIELD.top - t(0.8)), r = t(0.28)
  pen.ring(x, y, r)
  for (const side of [-1, 1]) pen.line(x + side * r, y, x + side * t(0.85), y)
  pen.line(x, y + r, x, y + t(0.6))
  if (f.grounded && f.groundspeed < 15) return
  if (f.director) {
    const c = Math.cos(f.roll), s = Math.sin(f.roll), u = x + f.director.roll * 0.12 * c - f.director.pitch * s, v = y + f.director.roll * 0.12 * s + f.director.pitch * c
    for (const [a, b] of [[1, 0], [0, 1]]) pen.line(u - a * t(0.35), v - b * t(0.35), u + a * t(0.35), v + b * t(0.35))
  }
  if (f.gear < 0.5) return
  const middle = y + within(ONSPEED * D - f.alpha, -4 * D, 4 * D), edge = x - t(1.45)
  pen.path([edge + t(0.3), middle + t(0.9), edge, middle + t(0.9), edge, middle - t(0.9), edge + t(0.3), middle - t(0.9)])
  pen.line(edge, middle, edge + t(0.2), middle)
  if (f.path) { // 3.5 degrees down, the slope to a deck
    const bearing = Math.atan2(f.path.z, f.path.x)
    for (const side of [-1, 1]) {
      const mark = (out: number) => place({ x: Math.cos(3.5 * D) * Math.cos(bearing + side * out * times * D), y: -Math.sin(3.5 * D), z: Math.cos(3.5 * D) * Math.sin(bearing + side * out * times * D) })
      const a = mark(2), b = mark(3.4)
      if (a.ahead && b.ahead) pen.line(a.x, a.y, b.x, b.y)
    }
  }
  if (f.landing) {
    const u = x - within(f.landing.across, -2.5 * D, 2.5 * D), v = y - within(f.landing.up, -1 * D, 1 * D)
    pen.line(u - t(0.7), v, u + t(0.7), v)
    pen.line(u, v - t(0.7), u, v + t(0.7))
  }
}

// tracks are what the sensors hold: a square on each, a ring on a friend, a larger
// square round the one chosen; where that one lies off the glass, a line toward it from
// the jet's own mark and how many degrees away.
function tracks(pen: Pen, f: Flight, { place }: World): void {
  const mark = (one: Contact, h: number) => {
    const at = place(one.toward)
    if (!at.ahead || !inside(at.x, at.y, t(0.5))) return null
    if (one.kind === 'friend') pen.ring(at.x, at.y, h)
    else pen.path([at.x - h, at.y - h, at.x + h, at.y - h, at.x + h, at.y + h, at.x - h, at.y + h, at.x - h, at.y - h])
    return at
  }
  for (const one of f.contacts.filter((one) => !one.chosen).sort((a, b) => a.range - b.range).slice(0, 8)) mark(one, t(0.22))
  const chosen = f.target
  if (!chosen || mark(chosen, t(0.62))) return
  const dot = (a: Vector) => a.x * chosen.toward.x + a.y * chosen.toward.y + a.z * chosen.toward.z
  const x = dot(f.body.right), y = dot(f.body.up), off = Math.hypot(x, y) || 1, middle = -5.5, [a, b] = [x / off, y / off]
  put(pen, a * 1.2, middle + b * 1.2, a * 4.2, middle + b * 4.2)
  put(pen, a * 3.7 - b * 0.35, middle + b * 3.7 + a * 0.35, a * 4.2, middle + b * 4.2, a * 3.7 + b * 0.35, middle + b * 3.7 - a * 0.35)
  words(pen, String(Math.round(Math.acos(within(dot(f.body.forward), -1, 1)) / D)), a * 5, middle + b * 5)
}

// range is the scale at the right while a target is held: its top a round number of
// kilometres, the target a mark with its distance, and the missile's reach beside it.
function range(pen: Pen, f: Flight): void {
  if (!f.target) return
  const { x, top, bottom } = RANGE, zone = f.mode === 'missile' ? f.zone : null, far = Math.max(f.target.range, zone?.most ?? 0)
  const full = [5, 10, 20, 40, 80, 160, 320].find((v) => v * 1000 >= far) ?? 320
  const y = (metres: number) => bottom + within(metres / 1000 / full, 0, 1) * (top - bottom)
  put(pen, x + 0.3, top, x, top, x, bottom, x + 0.3, bottom)
  words(pen, String(full), x + 0.6, top, SMALL, 'left')
  if (zone) {
    put(pen, x - 0.35, y(zone.most), x, y(zone.most))
    put(pen, x, y(zone.sure), x - 0.35, y(zone.sure), x - 0.35, y(zone.least), x, y(zone.least))
  }
  const v = y(f.target.range)
  put(pen, x + 0.45, v + 0.24, x + 0.08, v, x + 0.45, v - 0.24)
  words(pen, kilometres(f.target.range), x + 0.7, v, SMALL, 'left')
  words(pen, String(Math.round(f.target.closure * HOURLY)), x, bottom - 0.7) // closing, km/h
}

// gun is the two lines a fighter's wings touch at the range they fit, along where the
// rounds fired a moment ago are now, and the ring where they would pass the target.
const WING = 11 // m, a fighter's
function gun(pen: Pen, f: Flight, { times, place }: World): void {
  const rows = f.shots.map((shot) => ({ ...place(shot.toward), half: WING / 2 / Math.max(shot.range, 1) / times })).filter((shot) => shot.ahead)
  for (let i = 1; i < rows.length; i++) {
    const a = rows[i - 1], b = rows[i], long = Math.hypot(b.x - a.x, b.y - a.y) || 1, x = -(b.y - a.y) / long, y = (b.x - a.x) / long
    for (const side of [-1, 1]) pen.line(a.x + side * x * a.half, a.y + side * y * a.half, b.x + side * x * b.half, b.y + side * y * b.half)
  }
  const at = f.weapon?.toward && f.target && place(f.weapon.toward)
  if (!at || !at.ahead) return
  pen.ring(at.x, at.y, t(0.6))
  pen.dot(at.x, at.y, t(0.07))
}

const flashing = (f: Flight) => f.time % 0.5 < 0.36

function weapon(pen: Pen, f: Flight, language: Language, world: World): void {
  words(pen, say(MODES[f.mode], language), -SIDE.x - 0.35, -8.6, LARGE)
  if (f.scan?.on && f.mode !== 'navigation') words(pen, say(SCANS[f.scan.mode], language), -SIDE.x - 0.35, -9.6)
  if (f.mode === 'navigation' || !f.weapon) return
  const { name, count, toward, ready } = f.weapon
  words(pen, `${named(name, language)} ${name === 'gun' ? f.gun : count}`, -SIDE.x - 0.35, -10.5)
  if (!f.armed) words(pen, language === 'english' ? 'SAFE' : '保险', -SIDE.x - 0.35, -11.4)
  if (f.mode === 'missile' && toward) { // where its seeker looks
    const at = world.place(toward)
    if (at.ahead && inside(at.x, at.y, t(1))) for (let k = 0; k < 12; k += 2) pen.path([0, 1, 2].flatMap((i) => [at.x + t(1) * Math.sin((k + i / 2) * 30 * D), at.y + t(1) * Math.cos((k + i / 2) * 30 * D)]))
  }
  if (f.mode === 'gun') gun(pen, f, world)
  if (f.mode === 'ground' && name === SHIP && f.armed && (!ready || flashing(f))) words(pen, say(launch(f), language), 0, -9.6, LARGE)
  if (ready && f.armed && f.mode !== 'ground' && flashing(f)) words(pen, language === 'english' ? 'SHOOT' : '允许发射', 0, -9.6, LARGE)
  f.rounds.filter((one) => one.time !== null).slice(0, 2).forEach((one, k) => words(pen, `${one.own ? 'A' : 'T'} ${Math.max(0, Math.round(one.time ?? 0))}`, 0, -11.6 - k * 0.9)) // s to go, A once its own seeker has the target
}

// draw puts the whole display on the glass; less leaves things off it: 1 the scale of
// range and every track but the one chosen, 2 the ladder too. The pen draws all it is
// given times larger than life about LEGIBLE's middle.
export function draw(pen: Pen, f: Flight, language: Language, less = 0, times = 1): void {
  const on = world(f, times)
  heading(pen, f)
  numbers(pen, f, language)
  if (less < 2) ladder(pen, f, on)
  path(pen, f, on)
  tracks(pen, less ? { ...f, contacts: f.contacts.filter((one) => one.chosen) } : f, on)
  if (!less) range(pen, f)
  weapon(pen, f, language, on)
  if (f.alarm && flashing(f)) words(pen, say(ALARMS[f.alarm], language), 0, -7.6, 0.95)
}

// ---- the helmet's sight ----

// SIGHT is what the helmet shows, about where the head points, and OFF how far that lies
// from the jet's own line before it does, clear of the head-up display's glass.
export const SIGHT: Field = { left: t(-9), right: t(9), bottom: t(-9), top: t(9) }
export const OFF = 17 * D

// outside is whether the head points out of the cockpit: over the sill, the height
// the view out begins at by the bearing off the nose, which the cockpit's build
// measures (tools/j15t/interior.py), so nothing is drawn over the instruments.
export function outside(f: Flight, sill: Keys): boolean {
  const { forward } = f.head, along = (line: Vector) => forward.x * line.x + forward.y * line.y + forward.z * line.z
  const ahead = along(f.body.forward)
  if (Math.acos(within(ahead, -1, 1)) < OFF) return false
  return !sill.length || Math.asin(within(along(f.body.up), -1, 1)) > schedule(sill, Math.atan2(Math.abs(along(f.body.right)), ahead))
}

// glance is the helmet's sight: a cross to aim by, the speed and the height, the target
// boxed or an arrow toward it, and where the missile looks. Guessed: no photo shows one.
export function glance(pen: Pen, f: Flight, language: Language, sill: Keys = []): void {
  if (!outside(f, sill)) return
  for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) put(pen, a * 0.4, b * 0.4, a * 1.2, b * 1.2)
  words(pen, String(Math.round(Math.max(0, f.airspeed) * HOURLY)), -5, 4)
  words(pen, String(Math.round(f.altitude / 10) * 10), 5, 4)
  const shown = (toward: Vector) => { const at = tangents(f.head, toward); return at.ahead && Math.hypot(at.x, at.y) < SIGHT.right - t(0.8) ? at : null }
  if (f.target) {
    const at = shown(f.target.toward), h = t(0.6)
    if (at) {
      pen.path([at.x - h, at.y - h, at.x + h, at.y - h, at.x + h, at.y + h, at.x - h, at.y + h, at.x - h, at.y - h])
      words(pen, kilometres(f.target.range), Math.atan(at.x) / D, Math.atan(at.y) / D - 1.2)
    } else {
      const { toward } = f.target, dot = (a: Vector) => a.x * toward.x + a.y * toward.y + a.z * toward.z
      const x = dot(f.head.right), y = dot(f.head.up), off = Math.hypot(x, y) || 1, [a, b] = [x / off, y / off]
      put(pen, a * 2, b * 2, a * 3.6, b * 3.6)
      put(pen, a * 3.1 - b * 0.35, b * 3.1 + a * 0.35, a * 3.6, b * 3.6, a * 3.1 + b * 0.35, b * 3.1 - a * 0.35)
    }
  }
  if (f.mode !== 'missile' || !f.weapon) return
  const seeker = f.weapon.toward && shown(f.weapon.toward)
  if (seeker) pen.ring(seeker.x, seeker.y, t(1))
  words(pen, `${named(f.weapon.name, language)} ${f.weapon.count}`, 0, -5)
  if (f.weapon.ready && f.armed && flashing(f)) words(pen, language === 'english' ? 'SHOOT' : '允许发射', 0, -6.2, LARGE)
}
