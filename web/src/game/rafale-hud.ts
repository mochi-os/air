// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Rafale's head-up display (claude/plans/air-rafale.md, Displays). Where each
// thing stands was measured on two photos of a real one lit, by its own pitch lines
// (tools/rafale/references, ck-rfan-hud-2 and ck-rfan-ihm, 15 and 35 dots to the
// degree); they agree to half a degree, and the maker's own picture (ck-rfan-cockpit)
// with both. The field is the 30 by 22 degrees its maker gives, laid where the first
// photo sees the glass's coating end. Read there: the heading between its brackets, the
// speed and Mach, the height in its ring of ten dots, the height over the ground with
// its H, the angle of attack, the ladder, the horizon with a tick each ten degrees, the
// sign of the flight path between two marks that rise and fall with the jet's energy,
// the load, the scale at the right. What a mode adds past that is guessed from
// descriptions, and says so.
//
// Pure: the game says how the jet flies and gives a pen. Places are degrees off the
// jet's own line, x right and y up.

import { CAPITAL, tangents, type Contact, type Field, type Flight, type Pen, type Vector } from './station'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852
const t = (degrees: number) => Math.tan(degrees * D)

export const FIELD: Field = { left: t(-15), right: t(15), bottom: t(-16.6), top: t(5.4) }

// ONSPEED is the angle of attack the brackets show on the approach, the flight model's
// own (world/games/air/aircraft/rafale); a test pilot's report of the prototype gives 16.
export const ONSPEED = 14

const LARGE = 0.63, SMALL = 0.5 // letters' heights: the speed's figures, and the rest's, on ck-rfan-ihm (0.44 to 0.53 read)
export const LEGIBLE = { letter: t(SMALL), middle: t(-5.6) }

// World is where a direction in the world falls on the glass while the pen draws
// everything scale times larger than life about LEGIBLE's middle: brought in by as much,
// what lies on the world stays on it, and the marks on it grow.
interface World { scale: number; place: (toward: Vector) => ReturnType<typeof tangents> }
const HEADING = { y: 0.6, step: 1.42, half: 3.0 } // ten degrees of heading are 1.42 of the glass
const BAR = { inner: 1.15, outer: 3.4, tick: 0.3 }
const CHEVRON = 3.1 // how far the energy's marks stand off the flight path's
const SCALE = { x: 5.8, top: -7.7, bottom: -13.3 }
const RING = { x: 7.1, y: -1.5, radius: 1.8 }

const digits = (value: number, width: number) => String(value).padStart(width, '0')
const turned = (radians: number) => ((radians / D) % 360 + 360) % 360
const within = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))
const inside = (x: number, y: number, margin = 0) => x >= FIELD.left + margin && x <= FIELD.right - margin && y >= FIELD.bottom + margin && y <= FIELD.top - margin

// put draws a line through points in degrees, x and y in turn.
const put = (pen: Pen, ...points: number[]) => pen.path(points.map(t))
const say = (pen: Pen, words: string, x: number, y: number, size = SMALL, align: 'left' | 'center' | 'right' = 'center') => pen.text(words, t(x), t(y), t(size / CAPITAL), align, 0)
const box = (pen: Pen, x: number, y: number, wide: number, tall: number) => put(pen, x - wide, y - tall, x + wide, y - tall, x + wide, y + tall, x - wide, y + tall, x - wide, y - tall)

// NAMES are the stores as the display writes them.
export const NAMES: Record<string, string> = { gun: 'GUN', 'mica-infrared': 'MICA IR', 'mica-radar': 'MICA EM', meteor: 'METEOR', hammer: 'AASM', scalp: 'SCALP' }
export const named = (store: string): string => NAMES[store] ?? store.toUpperCase()

function heading(pen: Pen, f: Flight): void {
  const now = turned(f.heading - f.variation), { y, step, half } = HEADING
  for (const side of [-1, 1]) put(pen, side * half, y + 0.05, side * half, y + 0.55, side * (half - 0.55), y + 0.55)
  for (let k = Math.ceil((now - 20) / 5); k * 5 <= now + 20; k++) {
    const x = ((k * 5 - now) / 10) * step
    if (Math.abs(x) > half - 0.35) continue
    if (k % 2 === 0) say(pen, digits((((k / 2) % 36) + 36) % 36, 2), x, y)
    else put(pen, x, y - 0.12, x, y + 0.12)
  }
  put(pen, -0.3, y - 1.35, 0, y - 0.75, 0.3, y - 1.35)
  const marked = turned(f.selected.heading - f.variation), off = ((marked - now + 540) % 360) - 180 // the heading marker
  const x = within((off / 10) * step, -half, half)
  if (f.autopilot.on && f.autopilot.heading !== null) put(pen, x - 0.3, y - 0.45, x, y - 0.7, x + 0.3, y - 0.45)
}

// numbers are the speed, the height and what stands under each. The speed is boxed
// while the throttles hold it, the height while the autopilot does (guessed).
function numbers(pen: Pen, f: Flight): void {
  const speed = String(Math.round(Math.max(0, f.airspeed) * KNOTS)), feet = Math.max(0, f.altitude * FEET)
  say(pen, speed, -5.4, -0.65, LARGE)
  if (f.autopilot.throttle) box(pen, -5.4, -0.65, 0.98, 0.46)
  say(pen, f.mach.toFixed(2), -5.4, -1.55) // i18n-format-ok: the jet's own display

  const { x, y, radius } = RING
  for (let k = 0; k < 10; k++) pen.dot(t(x + radius * Math.sin(k * 36 * D)), t(y + radius * Math.cos(k * 36 * D)), t(0.07))
  const turn = ((feet % 1000) / 1000) * 2 * Math.PI, sin = Math.sin(turn), cos = Math.cos(turn)
  put(pen, x + sin * (radius - 0.5), y + cos * (radius - 0.5), x + sin * (radius - 0.12), y + cos * (radius - 0.12))
  say(pen, String(Math.round(feet / 10) * 10), x, y, SMALL)
  if (Math.abs(f.pressure - 1013.25) < 0.5) say(pen, 'STD', x, y - 0.75, 0.42)
  if (f.autopilot.on && f.autopilot.altitude !== null) box(pen, x, y, 1.15, 0.4)
  if (f.radar !== null) say(pen, `${Math.round((f.radar * FEET) / 10) * 10} H`, x, -4.05)

  say(pen, `AOA ${(f.alpha / D).toFixed(1).padStart(4)}`, -10.1, -12) // i18n-format-ok: the jet's own display
  pen.ring(t(10.8 + within(f.side, -0.4, 0.4)), t(-11.4), t(0.2)) // the slip's ball over the load
  say(pen, f.load.toFixed(1), 10.8, -12.2) // i18n-format-ok: the jet's own display
  if (!f.steer) return
  say(pen, `${digits(f.steer.number, 2)}`, 11.7, -5)
  box(pen, 11.7, -5, 0.75, 0.38)
  const miles = f.steer.range * MILES
  say(pen, `${miles < 10 ? miles.toFixed(1) : Math.round(miles)} NM`, 11.7, -6.1) // i18n-format-ok: the jet's own display
  if (f.steer.time !== null && f.steer.time < 36000) say(pen, `${Math.floor(f.steer.time / 60)}'${digits(Math.floor(f.steer.time % 60), 2)}"`, 11.7, -7.1)
}

// ladder is the horizon, a solid line with a tick each ten degrees of heading, and a
// pair of lines each five degrees about the flight path's own bearing, solid above and
// dashed below, turned toward the horizon at their outer ends, a number by each ten.
function ladder(pen: Pen, { place, scale }: World, f: Flight): void {
  const along = f.path && Math.hypot(f.path.x, f.path.z) > 0.02 ? f.path : f.body.forward
  const bearing = Math.atan2(along.z, along.x), aside = { x: -Math.sin(bearing), z: Math.cos(bearing) }
  const at = (elevation: number, wide: number, tall = 0) => {
    const out = wide * scale, up = tall * scale, c = Math.cos(elevation), s = Math.sin(elevation), forward = c - s * up
    return place({ x: forward * Math.cos(bearing) + aside.x * out, y: s + c * up, z: forward * Math.sin(bearing) + aside.z * out })
  }
  const span = (a: ReturnType<typeof at>, b: ReturnType<typeof at>) => a.ahead && b.ahead && pen.line(a.x, a.y, b.x, b.y)
  const level = { x: aside.x * f.body.right.x + aside.z * f.body.right.z, y: aside.x * f.body.up.x + aside.z * f.body.up.z }
  const turn = Math.atan2(level.y, level.x)

  for (let i = -12; i < 12; i++) span(at(0, t(i * 2)), at(0, t((i + 1) * 2)))
  const now = Math.atan2(along.x, -along.z) - f.variation // the way the ladder looks, by the compass
  for (let k = -3; k <= 3; k++) {
    const off = (Math.round(now / D / 10) + k) * 10 * D - now
    if (Math.abs(off) < 25 * D) span(at(0, Math.tan(off) / scale), at(0, Math.tan(off) / scale, -t(0.3)))
  }
  for (let step = -17; step <= 17; step++) {
    if (!step) continue
    const elevation = step * 5 * D, sign = Math.sign(step), middle = at(elevation, 0)
    if (!middle.ahead || !inside(middle.x, middle.y, -t(3))) continue
    for (const side of [-1, 1]) {
      const inner = side * t(BAR.inner), outer = side * t(BAR.outer)
      if (sign > 0) span(at(elevation, inner), at(elevation, outer))
      else for (let i = 0; i < 4; i++) span(at(elevation, inner + ((outer - inner) * i) / 4), at(elevation, inner + ((outer - inner) * (i + 0.62)) / 4))
      span(at(elevation, outer), at(elevation, outer, -sign * t(BAR.tick)))
      const note = at(elevation, side * t(BAR.outer + 0.75))
      if (step % 2 === 0 && note.ahead && inside(note.x, note.y, t(0.4))) pen.text(String(Math.abs(step * 5)), note.x, note.y, t(SMALL / CAPITAL), 'center', turn)
    }
  }
}

// path is where the jet goes: a ring with wings and a fin. The marks either side stand
// level with it while the speed holds, and above or below by the slope the engines could
// carry. With the wheels down a bracket on each side is level with it at the approach's
// angle of attack, and short lines stand at three degrees below the horizon.
function path(pen: Pen, world: World, f: Flight): void {
  const place = f.path && world.place(f.path)
  if (!place || !place.ahead) return
  const x = within(place.x, FIELD.left + t(1.2), FIELD.right - t(1.2)), y = within(place.y, FIELD.bottom + t(0.8), FIELD.top - t(0.8))
  const r = t(0.27), turn = f.roll, right = { x: Math.cos(turn), y: Math.sin(turn) }
  pen.ring(x, y, r)
  for (const side of [-1, 1]) pen.line(x + side * r, y, x + side * t(0.8), y)
  pen.line(x, y + r, x, y + t(0.58))
  if (f.grounded && f.groundspeed < 15) return
  const rise = Math.tan(Math.asin(within(f.acceleration, -0.35, 0.35))) / world.scale // along the world's own up, as the slope is
  for (const side of [-1, 1]) {
    const cx = x + side * t(CHEVRON) * right.x - rise * right.y, cy = y + side * t(CHEVRON) * right.y + rise * right.x
    pen.path([cx + side * t(0.4), cy + t(0.28), cx, cy, cx + side * t(0.4), cy - t(0.28)])
  }
  if (f.director) {
    const climb = f.director.pitch / world.scale
    const to = { x: x + f.director.roll * 0.12 * right.x - climb * right.y, y: y + f.director.roll * 0.12 * right.y + climb * right.x }
    for (const [a, b] of [[1, 0], [0, 1]]) pen.line(to.x - a * t(0.35), to.y - b * t(0.35), to.x + a * t(0.35), to.y + b * t(0.35))
  }
  if (f.gear < 0.5) return
  const middle = y + within(ONSPEED * D - f.alpha, -4 * D, 4 * D)
  for (const side of [-1, 1]) {
    const edge = x + side * t(1.5)
    pen.path([edge - side * t(0.3), middle + t(1), edge, middle + t(1), edge, middle - t(1), edge - side * t(0.3), middle - t(1)])
  }
  if (!f.path) return
  const bearing = Math.atan2(f.path.z, f.path.x)
  for (const side of [-1, 1]) {
    const mark = (out: number) => { const way = bearing + side * out * world.scale * D; return world.place({ x: Math.cos(3 * D) * Math.cos(way), y: -Math.sin(3 * D), z: Math.cos(3 * D) * Math.sin(way) }) }
    const a = mark(2), b = mark(3.2)
    if (a.ahead && b.ahead) pen.line(a.x, a.y, b.x, b.y)
  }
  if (f.landing) { // the beam: a cross that lies where the path should be steered
    const cx = x - within(f.landing.across, -2.5 * D, 2.5 * D), cy = y - within(f.landing.up, -1 * D, 1 * D)
    pen.line(cx - t(0.6), cy, cx + t(0.6), cy)
    pen.line(cx, cy - t(0.6), cx, cy + t(0.6))
  }
}

// tracks are what the sensors hold: a square on each, a ring on a friend, and corners
// round the one chosen; where that one lies off the glass, an arrow on its edge toward it
// and how many degrees away (the arrow guessed).
function tracks(pen: Pen, world: World, f: Flight): void {
  const chosen = f.target
  const mark = (one: Contact) => {
    const at = world.place(one.toward), h = t(0.24)
    if (!at.ahead || !inside(at.x, at.y, t(0.5))) return false
    if (one.kind === 'friend') pen.ring(at.x, at.y, h)
    else pen.path([at.x - h, at.y - h, at.x + h, at.y - h, at.x + h, at.y + h, at.x - h, at.y + h, at.x - h, at.y - h])
    return true
  }
  for (const one of f.contacts.filter((one) => !one.chosen).sort((a, b) => a.range - b.range).slice(0, 8)) mark(one)
  if (!chosen) return
  if (mark(chosen)) {
    const at = world.place(chosen.toward), h = t(0.7), k = t(0.28)
    for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) pen.path([at.x + a * (h - k), at.y + b * h, at.x + a * h, at.y + b * h, at.x + a * h, at.y + b * (h - k)])
    if (f.mode === 'missile' && f.zone) { // the reach: broken inside the most, whole where a turn away will not save it
      const y = at.y - h - t(0.35), range = chosen.range
      if (range <= f.zone.sure && range >= f.zone.least) pen.line(at.x - h, y, at.x + h, y)
      else if (range <= f.zone.most && range >= f.zone.least) for (const k of [-3, -1, 1, 3]) pen.line(at.x + (k * h) / 3.5 - h / 7, y, at.x + (k * h) / 3.5 + h / 7, y)
    }
    return
  }
  const dot = (a: Vector) => a.x * chosen.toward.x + a.y * chosen.toward.y + a.z * chosen.toward.z
  const x = dot(f.body.right), y = dot(f.body.up), off = Math.hypot(x, y) || 1, middle = -5.6
  const [a, b] = [x / off, y / off], tip = { x: a * 6, y: middle + b * 6 }
  put(pen, a * 4.8, middle + b * 4.8, tip.x, tip.y)
  put(pen, tip.x - a * 0.5 - b * 0.35, tip.y - b * 0.5 + a * 0.35, tip.x, tip.y, tip.x - a * 0.5 + b * 0.35, tip.y - b * 0.5 - a * 0.35)
  say(pen, String(Math.round(Math.acos(within(dot(f.body.forward), -1, 1)) / D)), a * 4.1, middle + b * 4.1)
}

// range is the scale at the right while a target is held: its top a round number of
// miles in a box, the target a mark with its distance, and the missile's reach a bracket.
function range(pen: Pen, f: Flight): void {
  if (!f.target) return
  const miles = f.target.range * MILES, most = f.mode === 'missile' ? (f.zone?.most ?? 0) * MILES : 0
  const { x, top, bottom } = SCALE, full = [5, 10, 20, 40, 80, 160].find((v) => v >= Math.max(miles, most)) ?? 160
  const y = (m: number) => bottom + within((m * MILES) / full, 0, 1) * (top - bottom)
  put(pen, x + 0.3, top, x, top, x, bottom, x + 0.3, bottom)
  say(pen, String(full), x - 1.7, top)
  box(pen, x - 1.7, top, 1.1, 0.36)
  if (f.mode === 'missile' && f.zone) {
    put(pen, x - 0.3, y(f.zone.most), x, y(f.zone.most))
    put(pen, x - 0.3, y(f.zone.sure), x - 0.3, y(f.zone.least), x, y(f.zone.least))
    put(pen, x - 0.3, y(f.zone.sure), x, y(f.zone.sure))
  }
  const v = y(f.target.range)
  put(pen, x + 0.45, v + 0.24, x + 0.08, v, x + 0.45, v - 0.24)
  say(pen, miles < 10 ? miles.toFixed(1) : String(Math.round(miles)), x + 0.7, v, SMALL, 'left') // i18n-format-ok: the jet's own display
  say(pen, `${Math.round(f.target.closure * KNOTS)} KT`, x, bottom - 0.75)
}

// gun is the two lines a fighter's wings touch at the range they fit, along where the
// rounds fired a moment ago are now, and the ring where they would pass the target.
const WING = 11 // m, a fighter's
function gun(pen: Pen, world: World, f: Flight): void {
  const rows = f.shots.map((shot) => ({ ...world.place(shot.toward), half: WING / 2 / Math.max(shot.range, 1) / world.scale })).filter((shot) => shot.ahead)
  for (let i = 1; i < rows.length; i++) {
    const a = rows[i - 1], b = rows[i], long = Math.hypot(b.x - a.x, b.y - a.y) || 1, x = -(b.y - a.y) / long, y = (b.x - a.x) / long
    for (const side of [-1, 1]) pen.line(a.x + side * x * a.half, a.y + side * y * a.half, b.x + side * x * b.half, b.y + side * y * b.half)
  }
  const at = f.weapon?.toward && f.target && world.place(f.weapon.toward)
  if (!at || !at.ahead) return
  pen.ring(at.x, at.y, t(0.55))
  pen.dot(at.x, at.y, t(0.07))
}

function weapon(pen: Pen, world: World, f: Flight): void {
  const mode = f.mode === 'ground' ? 'A/S' : f.scan?.mode === 'close' ? 'CLOSE' : f.target?.source === 'infrared' ? 'FSO' : f.target?.source === 'link' ? 'L16' : f.target || f.scan?.on ? 'RDR' : ''
  if (mode) say(pen, mode, -12.4, -5, LARGE)
  if (f.mode === 'navigation' || !f.weapon) return
  const { name, count, toward } = f.weapon, shoot = f.weapon.ready && f.armed
  say(pen, named(name), -10.1, -14.2)
  say(pen, String(name === 'gun' ? f.gun : count), -10.1, -15.2)
  if (!f.armed) say(pen, 'SAFE', -10.1, -13.2)
  if (f.mode === 'missile' && toward) { // where its seeker looks
    const at = world.place(toward)
    if (at.ahead && inside(at.x, at.y, t(0.9))) for (let k = 0; k < 12; k += 2) pen.path([0, 1, 2].flatMap((i) => [at.x + t(0.95) * Math.sin((k + i / 2) * 30 * D), at.y + t(0.95) * Math.cos((k + i / 2) * 30 * D)]))
  }
  if (f.mode === 'gun') gun(pen, world, f)
  if (f.mode === 'ground') bomb(pen, world, f)
  if (shoot && f.mode !== 'ground' && f.time % 0.5 < 0.36) say(pen, 'SHOOT', 0, -9.4, LARGE)
  f.rounds.filter((one) => one.time !== null).slice(0, 2).forEach((one, k) => say(pen, `${one.own ? 'A' : 'T'} ${Math.max(0, Math.round(one.time ?? 0))}`, 10.8, -14.2 - k)) // s to go, A once its own seeker has the target
}

// bomb marks where one let go now would fall: a cross in a ring, hung from the path by
// a line that stops at the glass's foot while the place is still below it. The mark is
// a guess at the real one's.
function bomb(pen: Pen, world: World, f: Flight): void {
  const at = f.weapon?.toward && world.place(f.weapon.toward), from = f.path && world.place(f.path)
  if (!at || !at.ahead || !from || !from.ahead) return
  const x = at.x - from.x, y = at.y - from.y, long = Math.hypot(x, y) || 1, low = FIELD.bottom + t(0.4), seen = at.y > low
  const most = seen || y >= 0 ? long - t(0.45) : Math.min(long, ((low - from.y) / y) * long)
  if (most > t(0.6)) pen.line(from.x + (x / long) * t(0.6), from.y + (y / long) * t(0.6), from.x + (x / long) * most, from.y + (y / long) * most)
  if (!seen) return
  pen.ring(at.x, at.y, t(0.45))
  pen.line(at.x - t(0.2), at.y, at.x + t(0.2), at.y)
  pen.line(at.x, at.y - t(0.2), at.x, at.y + t(0.2))
}

const ALARMS = { terrain: 'PULL UP', missile: 'MISSILE', gear: 'GEAR', stall: 'LOW SPEED' } as const // the last is a pilot's report's own words

// draw puts the whole display on the glass, for a pen that lays it scale times larger
// than life.
export function draw(pen: Pen, f: Flight, scale = 1): void {
  const { middle } = LEGIBLE, world: World = { scale, place(toward) {
    const at = tangents(f.body, toward)
    return { x: at.x / scale, y: middle + (at.y - middle) / scale, ahead: at.ahead }
  } }
  heading(pen, f)
  numbers(pen, f)
  ladder(pen, world, f)
  path(pen, world, f)
  tracks(pen, world, f)
  range(pen, f)
  weapon(pen, world, f)
  if (f.alarm && f.time % 0.5 < 0.36) say(pen, ALARMS[f.alarm], 0, -7.4, LARGE)
}
