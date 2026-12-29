// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The SR22's and SR22T's forward view as a head-up display (claude/plans/air-sr22.md,
// Decided 15): the flight display's own figures, tapes and modes with its picture
// taken away, and the horizon, the pitch ladder, the flight path, runways, airfields
// and traffic laid on the world itself. The factory fits none, so the cockpit view
// has none either.
//
// Pure: it draws one Face (perspective/primary.ts) and what stands in the world. The
// layout is in dots of a picture 900 high, from its middle, x right and y down, and
// fills the picture's height whatever its size and zoom (seat.ts enlarged); what lies
// on the world is brought in by as much.
import { theatre, type Place } from './earth'
import type { Airport, Runway } from './garmin/database'
import { ahead, signed, turned } from './garmin/path'
import { bearing, clamp, clock, D, decimals, far, FOOT, INCH, KNOT, MILE, MINUTE } from './garmin/draw'
import type { Face } from './perspective/primary'
import type { Unit, World } from './perspective/unit'
import { tangents, type Attitude, type Field, type Flight, type Pen, type Vector } from './station'

const TOP = Math.tan(30 * D) // half the forward view's height, unzoomed
const DOT = TOP / 450
export const FIELD: Field = { left: -1.6, right: 1.6, bottom: -TOP, top: TOP }
export const AMBER = '#ffc14d'
const APPROACH = 79 // knots, flaps full: the flight manual's landing reference speed

type Spot = readonly [number, number]
interface Room { left: number; top: number; right: number; bottom: number }
// The tapes and what is written round them, which nothing on the world crosses.
export const TAPES: readonly Room[] = [{ left: -314, top: -176, right: -222, bottom: 200 }, { left: 208, top: -200, right: 398, bottom: 200 }]
const COMPASS: Room = { left: -30, top: 252, right: 30, bottom: 282 }
export const ROSE = { middle: 455, radius: 165 } // the compass under it

// ---- what stands in the world ----

export interface Craft { toward: Vector; level: 'advisory' | 'near' | 'other'; height: number | null; trend: -1 | 0 | 1 }
export interface Sight {
  body: Attitude
  path: Vector | null // the way it goes, once it moves
  push: number // g along that way
  speed: number // m/s over the ground
  runways: readonly (readonly Vector[])[] // each one's corners from the pilot, m, in turn
  airports: readonly { name: string; toward: Vector }[]
  traffic: readonly Craft[]
}

const SHOWN = 4.5 * MILE // from which an airfield's runways are drawn, and its sign no longer
const SIGNED = 30 * MILE // from which its sign is
const LOW = 50 * FOOT // under which a runway is seen better than drawn
const ABOUT = 10 * MILE // how near traffic is drawn
const PLACES = new WeakMap<Runway, readonly Place[]>()

// corners is a runway's pavement, in turn.
export function corners(runway: Runway): readonly Place[] {
  let found = PLACES.get(runway)
  if (!found) {
    found = runway.ends.flatMap((end) => {
      const edge = { ...ahead(end.place, end.bearing, -end.displaced), altitude: end.place.altitude }
      return [-1, 1].map((side) => ({ ...ahead(edge, end.bearing + (side * Math.PI) / 2, runway.width / 2), altitude: edge.altitude }))
    })
    PLACES.set(runway, found)
  }
  return found
}

// sight is what lies about the aircraft now, from where the game has it.
export function sight(f: Flight, u: Unit, w: World): Sight {
  const own = { latitude: f.position.latitude * D, longitude: f.position.longitude * D, altitude: f.position.altitude }, eye = theatre.frame.position(own)
  const from = (place: Place): Vector => {
    const at = theatre.frame.position(place)
    return { x: at.x - eye.x, y: at.y - eye.y, z: at.z - eye.z }
  }
  const runways: Vector[][] = [], airports: { name: string; toward: Vector }[] = []
  const flown = u.navigator.plan.approach ? u.navigator.plan.destination?.identifier : null
  for (const { record, distance } of w.database?.within(own, SIGNED, ['airport']) ?? []) {
    const airport = record as Airport
    if (distance < SHOWN || (airport.identifier === flown && distance < 2 * SHOWN)) {
      if (!f.grounded && !(f.radar !== null && f.radar < LOW)) for (const runway of airport.runways) runways.push(corners(runway).map(from))
    } else airports.push({ name: airport.identifier, toward: from(airport.place) })
  }
  const traffic: Craft[] = []
  for (const c of u.contacts) {
    const seen = c.distance < ABOUT && f.contacts.find((other) => other.name === c.identifier)
    if (seen) traffic.push({ toward: seen.toward, level: c.level, height: c.height, trend: c.trend })
  }
  return { body: f.body, path: f.path, push: f.acceleration, speed: f.groundspeed, runways, airports, traffic }
}

// ---- lines and boxes ----

// outside is the parts of a line that lie in none of the rooms.
export function outside(a: Spot, b: Spot, rooms: readonly Room[]): [Spot, Spot][] {
  let parts: [number, number][] = [[0, 1]]
  const dx = b[0] - a[0], dy = b[1] - a[1]
  for (const room of rooms) {
    let from = 0, to = 1
    for (const [step, left] of [[-dx, a[0] - room.left], [dx, room.right - a[0]], [-dy, a[1] - room.top], [dy, room.bottom - a[1]]]) {
      if (step === 0) { if (left <= 0) to = -1 } else if (step < 0) from = Math.max(from, left / step)
      else to = Math.min(to, left / step)
    }
    if (from < to) parts = parts.flatMap(([p, q]): [number, number][] => [[p, Math.min(q, from)], [Math.max(p, to), q]]).filter(([p, q]) => p < q)
  }
  return parts.map(([p, q]) => [[a[0] + dx * p, a[1] + dy * p], [a[0] + dx * q, a[1] + dy * q]])
}
const FIGURES = (1.75 * D) / DOT // dots the headings' figures stand over the horizon
const inside = ([x, y]: Spot, room: Room, clear = 0) => x > room.left - clear && x < room.right + clear && y > room.top - clear && y < room.bottom + clear

// edge is a line between two places in the world, from the pilot, as the glass shows it: the part ahead of them.
function edge(body: Attitude, a: Vector, b: Vector): [Vector, Vector] | null {
  const deep = (v: Vector) => v.x * body.forward.x + v.y * body.forward.y + v.z * body.forward.z
  const p = deep(a), q = deep(b), near = 2 // m
  if (p < near && q < near) return null
  const mix = (t: number): Vector => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, z: a.z + (b.z - a.z) * t })
  return [p < near ? mix((near - p) / (q - p)) : a, q < near ? mix((near - p) / (q - p)) : b]
}

// ---- the whole ----

export function draw(on: Pen, f: Face, s: Sight, scale = 1): void {
  const line = (...points: Spot[]) => on.path(points.flatMap(([x, y]) => [x * DOT, -y * DOT]))
  const write = (words: string, x: number, y: number, align: 'left' | 'center' | 'right' = 'center', size = 17, turn = 0) => {
    const low = size * 0.06 // a capital's middle lies over its letter's
    on.text(words, (x + low * Math.sin(turn)) * DOT, -(y + low * Math.cos(turn)) * DOT, size * DOT, align, turn)
  }
  const ring = (x: number, y: number, radius: number) => on.ring(x * DOT, -y * DOT, radius * DOT)
  const flash = f.time % 1 < 0.5
  const amber = (g: () => void) => { on.ink?.(AMBER); g(); on.ink?.() }
  // spot is where a direction in the world stands, or null behind the pilot
  const spot = (toward: Vector): Spot | null => { const t = tangents(s.body, toward); return t.ahead ? [t.x / scale / DOT, -t.y / scale / DOT] : null }
  const across = (a: Spot, b: Spot) => { for (const [p, q] of outside(a, b, TAPES)) line(p, q) }

  world()
  bank()
  modes()
  airspeed()
  altitude()
  compass()

  // ---- laid on the world ----

  function world(): void {
    const { pitch, roll } = f.flight, c = Math.cos(roll), n = Math.sin(roll)
    // sky turns a place right of the nose and above it on the level into one on the glass
    const sky = (x: number, y: number): Spot => [x * c - y * n, -(x * n + y * c)]
    const at = (degrees: number) => Math.tan(degrees * D - pitch) / scale / DOT
    if (Math.abs(pitch) < 80 * D) across(sky(-1600, at(0)), sky(1600, at(0)))
    const north = f.flight.heading - f.variation
    for (let k = 0; k < 36; k++) { // the headings along the horizon
      const off = signed(k * 10 * D - north), way = f.flight.heading + off
      if (Math.abs(off) > 70 * D || Math.abs(pitch) > 45 * D) continue
      const mark = (up: number) => spot({ x: Math.sin(way) * Math.cos(up), y: Math.sin(up), z: -Math.cos(way) * Math.cos(up) })
      const foot = mark(0), head = mark(0.75 * D * scale), words = mark(FIGURES * DOT * scale)
      if (!foot || !head || !words) continue
      if (!TAPES.some((room) => inside(foot, room))) line(foot, head)
      if (!TAPES.some((room) => inside(words, room, 12))) write(String(k || 36).padStart(2, '0'), words[0], words[1], 'center', 14)
    }
    // the ladder, five degrees to a rung, its ends turned toward the horizon
    const degrees = pitch / D
    for (let step = Math.ceil((degrees - 20 * scale) / 5); step * 5 <= degrees + 20 * scale; step++) {
      const v = step * 5
      if (!v || Math.abs(v) > 90) continue
      const y = at(v), [mx, my] = sky(0, y), half = v % 10 ? 40 : 62, tip = y - Math.sign(v) * 7
      if (Math.abs(my) > 165 || Math.abs(mx) > 170) continue
      for (const side of [-1, 1]) {
        line(sky(side * half, tip), sky(side * half, y))
        if (v > 0) line(sky(side * half, y), sky(side * 26, y))
        else for (let k = 0; k < 4; k++) { const long = (half - 26) / 4, from = 26 + k * long; line(sky(side * from, y), sky(side * (from + long * 0.6), y)) }
        if (v % 10 === 0) write(String(Math.abs(v)), ...sky(side * (half + 15), y), 'center', 14, roll)
      }
    }
    for (const strip of s.runways) strip.forEach((corner, i) => {
      const seen = edge(s.body, corner, strip[(i + 1) % strip.length]), a = seen && spot(seen[0]), b = seen && spot(seen[1])
      if (a && b) across(a, b)
    })
    for (const { name, toward } of s.airports) { // a sign on a post, so that the field under it shows
      const foot = spot(toward)
      if (!foot) continue
      const over = -(foot[0] * n + foot[1] * c) - at(0), rise = Math.max(46, FIGURES + 8 - over) // over the horizon; its name clear of the headings along that
      const head: Spot = [foot[0] - rise * n, foot[1] - rise * c]
      if (TAPES.some((room) => inside(foot, room, 20) || inside(head, room, 30))) continue
      if ([foot, head].some(([x, y]) => Math.hypot(x, y - ROSE.middle) < ROSE.radius + 40)) continue // its name would stand among the compass's
      line(foot, head)
      write(name, head[0], head[1] - 11, 'center', 15)
    }
    for (const craft of s.traffic) {
      const p = spot(craft.toward)
      if (!p || TAPES.some((room) => inside(p, room, 12))) continue
      const put = () => {
        const [x, y] = p, hundreds = craft.height === null ? null : Math.round(craft.height / FOOT / 100), over = (craft.height ?? 0) >= 0 ? -1 : 1
        if (craft.level === 'advisory') on.dot(x * DOT, -y * DOT, 7 * DOT)
        else line([x, y - 9], [x + 8, y], [x, y + 9], [x - 8, y], [x, y - 9])
        if (craft.level === 'near') on.dot(x * DOT, -y * DOT, 3 * DOT)
        if (hundreds !== null) write(`${hundreds < 0 ? '–' : '+'}${String(Math.abs(hundreds)).padStart(2, '0')}`, x, y + over * 20, 'center', 14)
        if (craft.trend) {
          const at = x + 20, way = craft.trend
          line([at, y + over * 20 + way * 6], [at, y + over * 20 - way * 6])
          line([at - 4, y + over * 20 - way * 2], [at, y + over * 20 - way * 6], [at + 4, y + over * 20 - way * 2])
        }
      }
      if (craft.level === 'advisory') amber(put)
      else put()
    }

    // the aircraft's own line, and where it is really going
    line([-34, 0], [-12, 0], [-6, 9], [0, 0], [6, 9], [12, 0], [34, 0])
    const way = s.path && s.speed > 30 * KNOT ? spot(s.path) : null
    if (!way) return
    const x = clamp(way[0], -190, 190), y = clamp(way[1], -260, 210), true_ = x === way[0] && y === way[1]
    if (!true_ && !flash) return // it flashes where it is held at the edge, and is not the way
    ring(x, y, 9)
    line([x - 27, y], [x - 9, y])
    line([x + 9, y], [x + 27, y])
    line([x, y - 9], [x, y - 18])
    const d = f.director
    if (d.on && (d.autopilot || !d.guard || d.vertical !== 'PIT')) {
      const lift = clamp((d.command.pitch - pitch) / scale / DOT, -70, 70), lean = clamp((d.command.bank - roll) / (30 * D), -1, 1) * 45
      const [cx, cy] = sky(lean, lift)
      ring(x + cx, y + cy, 4.5)
    }
    // the climb its thrust would hold at this speed, beside the wing: level with it, the speed stands still
    const gain = clamp(Math.tan(clamp(s.push, -0.5, 0.5)) / scale / DOT, -60, 60)
    line([x - 38, y - gain - 5], [x - 32, y - gain], [x - 38, y - gain + 5])
    const wanted = d.on && d.vertical === 'FLC' ? d.airspeed / KNOT : f.flight.flap > 0.9 ? APPROACH : null
    if (wanted !== null && !f.flight.grounded) {
      const off = clamp((f.flight.airspeed / KNOT - wanted) * 3, -30, 30)
      if (Math.abs(off) > 1.5) line([x - 24, y], [x - 24, y - off], [x - 21, y - off], [x - 21, y])
    }
  }

  // ---- the bank and the slip ----

  function bank(): void {
    const roll = f.flight.roll / D, r = 235
    const q = (angle: number, away: number): Spot => [away * Math.sin(angle * D), -20 - away * Math.cos(angle * D)]
    for (const [angle, long] of [[10, 7], [20, 7], [30, 14], [45, 7], [60, 14]]) for (const side of [-1, 1]) {
      const a = signed((side * angle - roll) * D) / D
      if (Math.abs(a) < 75) line(q(a, r), q(a, r + long))
    }
    const level = signed(-f.flight.roll) / D
    if (Math.abs(level) < 75) line(q(level, r + 1), q(level - 2.2, r + 14), q(level + 2.2, r + 14), q(level, r + 1))
    line(q(0, r - 2), q(-2.2, r - 15), q(2.2, r - 15), q(0, r - 2))
    const slip = clamp(f.flight.slip / 0.12, -1.6, 1.6) * 20, y = -20 - r + 19
    line([slip - 10, y], [slip + 10, y], [slip + 11, y + 3], [slip - 11, y + 3], [slip - 10, y])
  }

  // ---- what flies it, and what is wrong ----

  function modes(): void {
    const d = f.director, n = d.notice, cells: { words: string; amber?: boolean; dark?: boolean }[] = []
    const held = (at: number) => d.time - at < 10 && !flash // a mode come to by itself flashes
    if (d.on) cells.push({ words: d.lateral, dark: held(d.changed.lateral) })
    const gone = !!n && n.what !== 'damper' && !d.autopilot
    const flown = [d.autopilot || gone ? 'AP' : d.on ? 'FD' : '', d.damper ? 'YD' : ''].filter(Boolean).join('  ')
    if (flown) cells.push({ words: flown, amber: gone, dark: gone && !flash })
    if (d.on) {
      const figure = d.vertical === 'VS' ? `${d.climb < 0 ? '–' : '+'}${Math.abs(Math.round(d.climb / MINUTE))}` : d.vertical === 'FLC' ? String(Math.round(d.airspeed / KNOT)) : ['ALT', 'ALTS', 'ALTV'].includes(d.vertical) ? String(Math.round(d.altitude / FOOT)) : ''
      cells.push({ words: figure ? `${d.vertical}  ${figure}` : d.vertical, dark: held(d.changed.vertical) })
      const armed = [d.waiting, ...f.armed.slice(0, 2)].filter(Boolean).join('  ')
      if (armed) cells.push({ words: armed })
    }
    const wide = cells.map((cell) => Math.max(90, cell.words.length * 11 + 24)), all = wide.reduce((a, b) => a + b, 0)
    let x = -all / 2
    if (cells.length) line([x, -404], [x, -368], [x + all, -368], [x + all, -404])
    cells.forEach((cell, i) => {
      if (i) line([x, -398], [x, -374])
      const put = () => write(cell.words, x + wide[i] / 2, -386, 'center', 18)
      if (!cell.dark) { if (cell.amber) amber(put); else put() }
      x += wide[i]
    })
    const calls = [...f.cries.filter((cry) => f.time - cry.since >= 5 || flash).map((cry) => cry.words), f.unsettled?.words, f.trim].filter((words): words is string => !!words)
    amber(() => calls.slice(0, 3).forEach((words, i) => write(words, 0, -334 + i * 24, 'center', 18)))
  }

  // ---- the speed ----

  function airspeed(): void {
    const x = -240, top = -160, foot = 160, v = Math.max(f.flight.airspeed / KNOT, 0), shown = Math.max(v, 20), at = (knots: number) => -(knots - shown) * 4
    line([x, top], [x, foot])
    for (let k = Math.max(20, Math.ceil((shown - 40) / 5) * 5); k <= shown + 40; k += 5) {
      const y = at(k)
      line([x - (k % 10 ? 7 : 12), y], [x, y])
      if (k % 10 === 0 && Math.abs(y) > 28 && y - top > 6 && foot - y > 6) write(String(k), x - 18, y, 'right', 16)
    }
    // barred where the wing nears its stall at this flap, and past the speed never to be exceeded
    const { slowest, white } = f.profile.tape, { never } = f.profile.limits(f.flight.pressure), least = slowest + (white[0] - slowest) * f.flight.flap
    for (const [from, to] of [[at(least), foot], [top, at(never)]]) {
      const a = Math.max(from, top), b = Math.min(to, foot)
      if (a >= b) continue
      for (let y = a + 8; y <= b; y += 8) line([x + 2, y], [x + 9, y - 8])
      line([x, from === top ? b : a], [x + 9, from === top ? b : a])
    }
    const marks = f.profile.speeds.filter((mark) => f.bugs.has(mark.name)).map((mark) => ({ speed: mark.speed, label: mark.label }))
    if (f.flight.flap > 0.9) marks.push({ speed: APPROACH, label: 'APP' })
    for (const mark of marks) {
      const y = at(mark.speed)
      if (y < top + 6 || y > foot - 6 || (f.flight.flap > 0.9 && Math.abs(mark.speed - APPROACH) < 4 && mark.label !== 'APP')) continue
      line([x, y], [x + 12, y])
      write(mark.label, x + 16, y, 'left', 13)
    }
    if (f.director.on && f.director.vertical === 'FLC') {
      const y = clamp(at(f.director.airspeed / KNOT), top, foot)
      line([x + 1, y], [x + 7, y - 6], [x + 13, y - 6], [x + 13, y + 6], [x + 7, y + 6], [x + 1, y])
    }
    const trend = clamp((f.flight.quickening / KNOT) * 24, -150, 150) // where it will stand in six seconds
    if (v > 20 && Math.abs(trend) > 2) line([x + 3, 0], [x + 3, -trend], [x + 6, -trend], [x + 6, 0])
    line([x - 66, -19], [x - 14, -19], [x - 14, -7], [x - 4, 0], [x - 14, 7], [x - 14, 19], [x - 66, 19], [x - 66, -19])
    const guard = f.director.guard
    write(v < 20 ? '– – –' : String(Math.round(v)), x - 21, 0, 'right', 24)
    if (guard && flash) amber(() => write(guard === 'slow' ? 'MINSPD' : 'MAXSPD', x - 32, top - 14, 'center', 14))
    write(`GS ${Math.round(f.flight.speed / KNOT)}`, x - 32, foot + 22, 'center', 16)
  }

  // ---- the height ----

  function altitude(): void {
    const x = 240, top = -160, foot = 160, v = f.altitude / FOOT, at = (feet: number) => -(feet - v) * 0.56
    line([x, top], [x, foot])
    for (let k = Math.ceil((v - 285) / 20) * 20; k <= v + 285; k += 20) {
      const y = at(k)
      line([x, y], [x + (k % 100 ? 6 : 12), y])
      if (k % 100 === 0 && Math.abs(y) > 28 && y - top > 6 && foot - y > 6) write(String(k).replace('-', '–'), x + 18, y, 'left', 16)
    }
    const bug = (y: number) => line([x + 1, y - 9], [x + 9, y - 9], [x + 9, y - 4], [x + 5, y], [x + 9, y + 4], [x + 9, y + 9], [x + 1, y + 9])
    const chosen = f.chosen.altitude === null ? null : f.chosen.altitude / FOOT
    if (chosen !== null) {
      if (Math.abs(at(chosen)) < foot) bug(at(chosen))
      line([x + 6, top - 28], [x + 18, top - 28], [x + 18, top - 24], [x + 13, top - 20], [x + 18, top - 16], [x + 18, top - 12], [x + 6, top - 12], [x + 6, top - 28])
      if (!(f.chosen.near < 5 && !flash)) write(String(Math.round(chosen)), x + 26, top - 20, 'left', 18)
    }
    const least = f.minimums ? f.minimums.altitude / FOOT : null
    if (least !== null && v < least + 2500) {
      const y = at(least), put = () => {
        if (y > top && y < foot) line([x - 1, y], [x - 10, y - 7], [x - 10, y + 7], [x - 1, y])
        write(`MIN ${Math.round(least)}`, x, foot + 45, 'left', 16)
      }
      if (v < least) amber(put)
      else put()
    }
    line([x + 82, -19], [x + 14, -19], [x + 14, -7], [x + 4, 0], [x + 14, 7], [x + 14, 19], [x + 82, 19], [x + 82, -19])
    write(String(Math.round(v / 10) * 10).replace('-', '–'), x + 76, 0, 'right', 24)
    const p = f.setting
    write(p.standard ? 'STD BARO' : p.hectopascals ? `${Math.round(p.pressure / 100)} HPA` : `${decimals(p.pressure / INCH, 2)} IN`, x, foot + 22, 'left', 16)

    // how fast it climbs, thousands of feet a minute, and the rate asked for
    const e = x + 100, up = (rate: number) => -clamp(rate / 1000, -2.2, 2.2) * 62, rate = f.flight.climb / MINUTE, words = Math.abs(rate) < 75 ? '' : `${rate < 0 ? '–' : '+'}${Math.abs(Math.round(rate / 50) * 50)}`
    for (const k of [-2, -1, 0, 1, 2]) {
      line([e, up(k * 1000)], [e + 8, up(k * 1000)])
      if (k && Math.abs(up(rate) - up(k * 1000)) > 13) write(String(Math.abs(k)), e + 14, up(k * 1000), 'left', 13)
    }
    line([e + 1, up(rate)], [e + 11, up(rate) - 6], [e + 11, up(rate) + 6], [e + 1, up(rate)])
    write(words, e + 15, up(rate), 'left', 15)
    if (f.director.on && f.director.vertical === 'VS') { const y = up(f.director.climb / MINUTE); line([e - 7, y - 6], [e - 1, y], [e - 7, y + 6]) }

    // the path down: a glidepath's diamond, or the plan's descent as a chevron
    if (!f.glide && !f.descent) return
    const g = x - 24, off = f.glide ? f.glide.deviation : f.descent!.deviation / (1000 * FOOT)
    write(f.glide?.kind ?? 'V', g, -92, 'center', 13)
    for (const k of [-2, -1, 1, 2]) ring(g, k * 34, 3)
    line([g - 7, 0], [g + 7, 0])
    if (off === null) return amber(() => write(`NO ${f.glide!.kind}`, g - 4, 92, 'center', 13))
    const y = clamp(off, -1.12, 1.12) * 68
    if (f.glide) line([g, y - 9], [g + 7, y], [g, y + 9], [g - 7, y], [g, y - 9])
    else line([g + 7, y - 7], [g - 2, y], [g + 7, y + 7])
  }

  // ---- the way it points, and the course ----

  function compass(): void {
    const { middle: cy, radius: r } = ROSE, north = turned(f.flight.heading - f.variation)
    const q = (angle: number, away: number): Spot => [away * Math.sin(angle), cy - away * Math.cos(angle)]
    line(...Array.from({ length: 45 }, (_, i) => q((-66 + i * 3) * D, r)))
    for (let k = 0; k < 72; k++) {
      const a = signed(k * 5 * D - north)
      if (Math.abs(a) > 66 * D) continue
      line(q(a, r), q(a, r - (k % 2 ? 6 : 11)))
      if (k % 6 === 0 && Math.abs(a) < 60 * D) write({ 0: 'N', 18: 'E', 36: 'S', 54: 'W' }[k] ?? String(k / 2), ...q(a, r - 24))
    }
    const { left, right, top, bottom } = COMPASS
    line([left + 3, top + 2], [right - 3, top + 2], [right - 3, bottom - 4], [6, bottom - 4], [0, bottom + 4], [-6, bottom - 4], [left + 3, bottom - 4], [left + 3, top + 2])
    write(`${bearing(north)}°`, 0, 266, 'center', 18)
    const edge_ = 63 * D, near = (angle: number) => clamp(signed(angle - north), -edge_, edge_), t = D
    const b = near(f.chosen.heading)
    line(q(b - 3.4 * t, r + 8), q(b - 3.4 * t, r + 1), q(b + 3.4 * t, r + 1), q(b + 3.4 * t, r + 8), q(b + 1 * t, r + 8), q(b, r + 3), q(b - 1 * t, r + 8), q(b - 3.4 * t, r + 8))
    if (s.speed > 15 * KNOT) { const a = near(f.flight.track - f.variation); line(q(a, r - 1), q(a - 1.8 * t, r - 9), q(a + 1.8 * t, r - 9), q(a, r - 1)) }

    const course = f.course, y = 396, side = -200
    const rows: string[] = []
    if (course) {
      const a = signed(course.course - north)
      if (Math.abs(a) < edge_) { line(q(a, r + 1), q(a, r + 10)); line(q(a - 1.3 * t, r + 6), q(a, r + 10), q(a + 1.3 * t, r + 6)) }
      for (const k of [-2, -1, 1, 2]) ring(k * 26, y, 3)
      line([0, y - 11], [0, y + 11])
      if (course.across !== null) { // which way the course lies, seen along the nose
        const x = clamp(-course.across / course.scale, -1.13, 1.13) * 52 * (Math.cos(a) < 0 ? -1 : 1)
        line([x - 1.5, y - 13], [x + 1.5, y - 13], [x + 1.5, y + 13], [x - 1.5, y + 13], [x - 1.5, y - 13])
      }
      rows.push(`${course.source}  ${course.held ?? course.label}`)
    }
    rows.forEach((words, i) => write(words, side, 392 + 23 * i, 'right', 16))
    const { wind } = f.flight, knots = wind.speed / KNOT
    if (knots >= 1) {
      const a = signed(wind.from + Math.PI - f.flight.heading), x = side - 46, wy = 392 + 28 * rows.length, sine = Math.sin(a), cosine = -Math.cos(a), tip: Spot = [x + 13 * sine, wy + 13 * cosine]
      line([x - 13 * sine, wy - 13 * cosine], tip)
      for (const k of [-1, 1]) line(tip, [x + 5 * sine - k * 5 * cosine, wy + 5 * cosine + k * 5 * sine])
      write(String(Math.round(knots)), side, wy, 'right', 16)
    }
    if (f.to) {
      write(`${f.to.name.split(' ')[0]}  ${far(f.to.distance)} NM`, -side, 392, 'left', 16)
      if (f.to.time !== null) write(clock(f.to.time, false), -side, 415, 'left', 16)
    }
  }
}

// LEGIBLE has it fill the forward view's height (station.ts Symbols).
export const LEGIBLE = { letter: 13 * DOT * 0.7, middle: 0, fills: true } as const
