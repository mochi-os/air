// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The A-10C's round dials, attitude balls, course card and compass
// (claude/plans/air-a10.md, Displays). The scales, the numbers' places and the
// coloured marks were read off photos laid out square through their own cameras
// (tools/a10/references: commons-a10c-cockpit-2012 for the engine's and the flight
// dials, dvidsv953583 for the ball, the course card and the needles in flight,
// commons-a10a-nmusaf-cockpit-1 and commons-a10a-simulator-2021 for the fuel and what
// the others hide). Guessed: the hydraulic gauges' numbers, which no photo reads
// sharply, and the oxygen and cabin gauges' whole faces.
//
// Pure: the station says how the jet stands and gives a context for each.

import { box, lines, text as thin, type Context } from './panorama'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852, POUNDS = 2.20462, INCHES = 1 / 33.8639

export const DIALS = [
  'accelerometer', 'airspeed', 'altimeter', 'angle_of_attack', 'auxiliary_speed', 'auxiliary_temperature', 'cabin_altitude', 'climb', 'core_left', 'core_right', 'fan_left', 'fan_right', 'flaps', 'flow_left', 'flow_right',
  'fuel', 'hydraulic_left', 'hydraulic_right', 'oil_left', 'oil_right', 'oxygen_pressure', 'oxygen_quantity', 'temperature_left', 'temperature_right',
] as const
export type Dial = (typeof DIALS)[number]
export type Window = 'attitude' | 'course' | 'standby_attitude' | 'compass_card'

// A dial's canvas is a square its glass just fits in; a window's has eight or ten
// dots to a millimetre of its glass.
export const ROUND = 400
export const SIZE: Record<Window, { width: number; height: number }> = {
  attitude: { width: 904, height: 984 }, course: { width: 928, height: 784 }, standby_attitude: { width: 470, height: 470 }, compass_card: { width: 360, height: 260 },
}

export interface Engine { fan: number; core: number; heat: number; flow: number; oil: number } // shares, C, kg/s, psi
export interface State {
  powered: boolean // false shows the flags and stops what runs on current
  airspeed: number // m/s, as the dial shows it
  index: number // m/s: the marker the pilot sets
  limit: number // m/s: the most the airframe takes at this height
  altitude: number // m, by the setting
  pressure: number // hPa set
  pneumatic: boolean // the altimeter on its own capsule, its flag showing
  climb: number // m/s
  load: number // g, and the most and the least since they were set
  most: number
  least: number
  units: number // of angle of attack
  pitch: number // rad
  roll: number // rad, + right wing down
  heading: number // rad, magnetic
  side: number // g, + pushed to starboard
  turn: number // rad/s, + to the right
  trim: number // rad the ball's horizon is set up by its knob
  bars: { bank: number; pitch: number } | null // the steering bars' places, shares of their travel, + right and up
  glide: number | null // dots off the glide path, + above it
  course: { set: number; bearing: number | null; range: number | null; off: number | null; to: boolean } // rad; m; dots of the bar, + the course lies right; to the station or from it
  steer: number | null // rad: the bearing of the chosen steerpoint, magnetic
  bug: number // rad: the heading marker
  engines: readonly [Engine, Engine]
  auxiliary: { speed: number; heat: number } // share, C
  fuel: { total: number; left: number; right: number } // kg, the needles' as the selector has them
  hydraulics: readonly [number, number] // psi
  flaps: number // degrees
  oxygen: { left: number; pressure: number } // l; psi
  cabin: number // m
  clock: number // s since midnight
}

const C = { face: '#0c0d0f', ball: '#15191b', sky: '#b4c0bc', white: '#e9e7df', green: '#22b387', red: '#d8452f', yellow: '#dba93f', orange: '#e85a2b', dark: '#17181b', metal: '#2a2c30' }
const X = ROUND / 2
const degrees = (radians: number) => ((radians / D) % 360 + 360) % 360
const digits = (value: number, width: number) => String(Math.max(0, Math.round(value))).padStart(width, '0')
const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))

// text is the dials' lettering: the displays' font with a broader pen.
function text(c: Context, words: string, x: number, y: number, size: number, colour: string, align: CanvasTextAlign = 'left'): void {
  thin(c, words, x, y, size, colour, align)
  c.lineWidth = size * 0.09
  c.strokeText(words, x, y)
}

// ---- scales ----

type Scale = readonly (readonly [number, number])[]
// SCALES are each dial's [value, degrees clockwise from the top], straight between.
export const SCALES = {
  accelerometer: [[-4, 152], [10, 482.4]], // g
  airspeed: [[50, 13.6], [550, 347]], // kt
  climb: [[-6, 95], [-4, 137], [-2, 181], [-1, 220], [-0.5, 248], [0, 270], [0.5, 292], [1, 320], [2, 359], [4, 403], [6, 445]], // thousands of feet a minute
  units: [[0, 270], [30, 0]], // of angle of attack
  speed: [[0, 88], [120, 338]], // the auxiliary unit's, percent
  exhaust: [[0, 83], [10, 338]], // its heat, hundreds of C
  core: [[0, -5], [110, 297.5]], // percent
  fan: [[0, 24], [75, 171], [104, 384]], // percent
  flow: [[0, 141], [50, 451]], // hundreds of pounds an hour
  oil: [[0, 157], [100, 416]], // psi
  heat: [[1, 139], [12, 412]], // hundreds of C
  flaps: [[0, 90], [10, 110], [20, 137], [30, 167]], // degrees
  left: [[0, 188], [6, 351]], // thousands of pounds
  right: [[0, 172], [6, 9]],
  hydraulic: [[0, 200], [4, 413]], // thousands of psi
  oxygen: [[0, 240], [5, 480]], // l
  breath: [[0, 225], [500, 495]], // psi
  cabin: [[0, 220], [50, 500]], // thousands of feet
} as const satisfies Record<string, Scale>

// along reads a scale, held at its ends.
export function along(keys: Scale, value: number): number {
  for (let i = 1; i < keys.length; i++) {
    const [a, x] = keys[i - 1], [b, y] = keys[i]
    if (value <= b || i === keys.length - 1) return x + (y - x) * clamp((value - a) / (b - a), 0, 1)
  }
  return keys[0][1]
}

// ---- parts ----

type Place = readonly [number, number]
const at = (angle: number, radius: number, [x, y]: Place = [X, X]): [number, number] => [x + Math.sin(angle * D) * radius, y - Math.cos(angle * D) * radius]
function tick(c: Context, angle: number, from: number, to: number, colour: string = C.white, width = 4, middle?: Place): void {
  lines(c, [at(angle, from, middle), at(angle, to, middle)], colour, width)
}
function number(c: Context, words: string, angle: number, radius: number, size: number, colour: string = C.white, middle?: Place): void {
  const [x, y] = at(angle, radius, middle)
  text(c, words, x, y, size, colour, 'center')
}
function shape(c: Context, points: readonly Place[], colour: string): void {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  c.closePath()
  c.fillStyle = colour
  c.fill()
}
function disc(c: Context, x: number, y: number, radius: number, colour: string): void {
  c.beginPath()
  c.arc(x, y, radius, 0, Math.PI * 2)
  c.fillStyle = colour
  c.fill()
}
function face(c: Context, width = ROUND, height = ROUND): void {
  c.setLineDash([])
  c.fillStyle = C.face
  c.fillRect(0, 0, width, height)
}
// band is a coloured mark round the rim from one value to another.
function band(c: Context, keys: Scale, from: number, to: number, colour: string, width = 13): void {
  c.beginPath()
  c.arc(X, X, 192, (along(keys, from) - 90) * D, (along(keys, to) - 90) * D)
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}
const limit = (c: Context, keys: Scale, value: number) => tick(c, along(keys, value), 158, 199, C.red, 12)
// needle is a pointer: broad to near its end, then a point, with a cap on its shaft.
function needle(c: Context, angle: number, from: number, to: number, wide: number, colour: string = C.white, cap = 24, middle: Place = [X, X]): void {
  const side = (s: number, r: number): Place => [middle[0] + Math.sin(angle * D) * r + Math.cos(angle * D) * s, middle[1] - Math.cos(angle * D) * r + Math.sin(angle * D) * s]
  shape(c, [side(-wide, from), side(-wide, to - wide * 2.5), side(0, to), side(wide, to - wide * 2.5), side(wide, from)], colour)
  if (cap) disc(c, middle[0], middle[1], cap, C.dark)
}
// ticks marks a scale every small step, longer at every large one.
function ticks(c: Context, keys: Scale, from: number, to: number, small: number, large: number, short = 172, long = 158, width = 4): void {
  for (let k = 0; from + k * small <= to + 1e-6; k++) {
    const v = from + k * small
    tick(c, along(keys, v), Math.abs(v / large - Math.round(v / large)) < 1e-6 ? long : short, 188, C.white, width)
  }
}
function numbers(c: Context, keys: Scale, values: readonly number[], radius: number, size: number, words: (v: number) => string = String): void {
  for (const v of values) number(c, words(v), along(keys, v), radius, size)
}
// drums is a counter: its digits in white on black, the last rolling with `part`, the
// share of the way to the next.
function drums(c: Context, words: string, x: number, y: number, size: number, part = 0): void {
  const wide = size * 0.78
  ;[...words].forEach((letter, i) => {
    const middle = x + (i - (words.length - 1) / 2) * wide
    c.fillStyle = '#050506'
    c.fillRect(middle - wide / 2 + 1, y - size * 0.7, wide - 2, size * 1.4)
    if (letter === '/') for (let k = 0; k < 4; k++) lines(c, [[middle - wide / 2 + 3, y - size * 0.5 + (k + 0.8) * size * 0.3], [middle + wide / 2 - 3, y - size * 0.5 + k * size * 0.3]], C.white, 3)
    else if (part && i === words.length - 1) {
      c.save()
      c.beginPath()
      c.rect(middle - wide / 2, y - size * 0.7, wide, size * 1.4)
      c.clip()
      for (const k of [-1, 0, 1]) text(c, String((Number(letter) + k + 10) % 10), middle, y + (part - k) * size * 1.15, size, C.white, 'center')
      c.restore()
    } else text(c, letter, middle, y, size, C.white, 'center')
  })
}
function flag(c: Context, x: number, y: number, words: string, wide = 76, tall = 36, colour: string = C.orange): void {
  c.fillStyle = colour
  c.fillRect(x - wide / 2, y - tall / 2, wide, tall)
  if (words) text(c, words, x, y, tall * 0.68, C.dark, 'center')
}
const every = (from: number, to: number, step: number) => Array.from({ length: Math.round((to - from) / step) + 1 }, (_, i) => from + i * step)

// ---- the round dials ----

function airspeed(c: Context, s: State): void {
  const keys = SCALES.airspeed, now = s.airspeed * KNOTS
  face(c)
  ticks(c, keys, 50, 550, 10, 100, 176, 160)
  numbers(c, keys, [100, 200, 300, 400, 500], 128, 44, (v) => String(v / 100))
  text(c, '100 X KNOTS', X, X + 42, 19, C.white, 'center')
  // the drum turns once a hundred knots, under a mark
  c.save()
  c.beginPath()
  c.rect(X - 62, 92, 124, 56)
  c.clip()
  c.fillStyle = '#050506'
  c.fillRect(X - 62, 92, 124, 56)
  for (let k = Math.floor(now / 2) - 13; k <= Math.floor(now / 2) + 13; k++) {
    const x = X + (k * 2 - now) * 4.8, value = ((k * 2) % 100 + 100) % 100
    lines(c, [[x, 94], [x, value % 10 ? 101 : 107]], C.white, 3)
    if (value % 10 === 0) text(c, digits(value, 2), x, 128, 32, C.white, 'center')
  }
  c.restore()
  shape(c, [[X - 7, 80], [X + 7, 80], [X, 94]], C.white)
  // the striped needle is the airframe's limit, the marker on the rim the pilot's own
  const most = along(keys, s.limit * KNOTS)
  needle(c, most, 24, 170, 8, C.white, 0)
  for (let r = 40; r < 156; r += 22) tick(c, most, r, r + 10, C.dark, 18)
  const bug = along(keys, s.index * KNOTS)
  lines(c, [at(bug, 176), at(bug - 4, 198), at(bug + 4, 198)], C.yellow, 5, true)
  needle(c, along(keys, now), 0, 176, 7)
}

function altimeter(c: Context, s: State): void {
  face(c)
  for (let k = 0; k < 50; k++) tick(c, k * 7.2, k % 5 ? 178 : 164, 190, C.white, k % 5 ? 3 : 5)
  for (let k = 0; k < 10; k++) number(c, String(k), k * 36, 138, 42)
  const feet = s.altitude * FEET, up = Math.max(0, feet), hundreds = Math.floor(up / 100), thousands = Math.floor(hundreds / 10)
  text(c, 'ALT', 268, 124, 32, C.white, 'center')
  drums(c, `${thousands < 10 ? '/' : Math.floor(thousands / 10)}${thousands % 10}${hundreds % 10}`, 124, 204, 44, clamp(((up % 100) - 80) / 20, 0, 1))
  drums(c, '00', 212, 204, 44)
  box(c, 68, 172, 184, 64, C.white, 4)
  text(c, '1000 FT', 102, 248, 11, C.white, 'center')
  text(c, '100 FT', 160, 248, 11, C.white, 'center')
  drums(c, digits(s.pressure * INCHES * 100, 4), 274, 262, 27)
  if (s.pneumatic) flag(c, 142, 126, 'PNEU', 74, 28, C.yellow)
  needle(c, (((feet % 1000) + 1000) % 1000) * 0.36, 40, 184, 7, C.white, 0)
}

function climb(c: Context, s: State): void {
  const keys = SCALES.climb
  face(c)
  ticks(c, keys, -1, 1, 0.1, 0.5, 176, 164)
  for (const v of [1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 5.5, 6]) for (const side of [-1, 1]) tick(c, along(keys, side * v), v % 1 ? 174 : 158, 188, C.white, 5)
  for (const side of [-1, 1]) {
    for (const v of [1, 2, 4]) number(c, String(v), along(keys, side * v), 130, 42)
    number(c, '.5', along(keys, side * 0.5), 142, 24)
  }
  number(c, '6', 90, 142, 42)
  c.beginPath()
  c.arc(X, X, 186, -7 * D, 7 * D)
  c.strokeStyle = C.white
  c.lineWidth = 4
  c.stroke()
  text(c, '0', 60, X, 28, C.white, 'center')
  text(c, 'CLIMB', X, 116, 24, C.white, 'center')
  text(c, '1000 FT PER MIN', X, 138, 13, C.white, 'center')
  text(c, 'UP', 66, 172, 15, C.white, 'center')
  text(c, 'DOWN', 72, 230, 15, C.white, 'center')
  needle(c, along(keys, (s.climb * FEET * 60) / 1000), -20, 176, 7)
}

function alpha(c: Context, s: State): void {
  const keys = SCALES.units
  face(c)
  ticks(c, keys, 0, 30, 1, 5, 172, 162)
  numbers(c, keys, [0, 10, 20, 30], 128, 32)
  c.save()
  c.translate(X, X)
  c.rotate(-72 * D)
  ;[...'ANGLE OF ATTACK'].forEach((letter) => {
    text(c, letter, 0, -152, 18, C.white, 'center')
    c.rotate(5.6 * D)
  })
  c.restore()
  text(c, 'UNITS', X, X + 58, 18, C.white, 'center')
  // the band about the approach's twenty
  c.beginPath()
  c.arc(X, X, 180, (along(keys, 20.7) - 90) * D, (along(keys, 17.5) - 90) * D)
  c.strokeStyle = C.white
  c.lineWidth = 18
  c.stroke()
  if (!s.powered) flag(c, 300, X, 'OFF', 60, 30)
  needle(c, along(keys, s.powered ? s.units : 0), -56, 172, 8)
}

function accelerometer(c: Context, s: State): void {
  const keys = SCALES.accelerometer
  face(c)
  ticks(c, keys, -4, 10, 0.5, 1, 172, 156)
  numbers(c, keys, [-4, -2, 0, 2, 4, 6, 8, 10], 124, 34, (v) => String(Math.abs(v)))
  text(c, 'ACCELERATION', 232, 146, 15, C.white, 'center')
  text(c, 'G UNITS', 232, 166, 15, C.white, 'center')
  for (const v of [-2, -1, 4.5, 6.5]) limit(c, keys, v) // as the 2012 photo has them
  needle(c, along(keys, s.most), 20, 160, 4, C.white, 0)
  needle(c, along(keys, s.least), 20, 160, 4, C.white, 0)
  needle(c, along(keys, s.load), -10, 168, 8)
}

function heat(c: Context, s: State, e: Engine): void {
  const keys = SCALES.heat
  face(c)
  band(c, keys, 2.75, 8.65, C.green)
  ticks(c, keys, 1, 12, 0.5, 1, 170, 156, 6)
  numbers(c, keys, every(1, 12, 1), 128, 32)
  limit(c, keys, 8.65)
  text(c, 'TEMP', 172, 124, 24, C.white, 'center')
  text(c, 'C X 100', 172, 146, 19, C.white, 'center')
  // the little one turns once a hundred degrees
  const small: Place = [288, 218]
  for (let k = 0; k < 10; k++) {
    if (k % 2) tick(c, k * 36, 34, 44, C.white, 4, small)
    else number(c, String(k), k * 36, 42, 18, C.white, small)
  }
  if (!s.powered) flag(c, 188, 262, 'OFF', 70, 26)
  const shown = s.powered ? e.heat / 100 : 0
  needle(c, (shown % 1) * 360, -8, 32, 5, C.white, 6, small)
  needle(c, along(keys, shown), -14, 158, 9)
}

function fan(c: Context, e: Engine): void {
  const keys = SCALES.fan
  face(c)
  band(c, keys, 25, 98.5, C.green)
  band(c, keys, 98.5, 100.3, C.yellow)
  for (const v of every(0, 75, 5)) tick(c, along(keys, v), v % 25 ? 172 : 158, 184, C.white, 4)
  for (const v of every(76, 103, 1)) tick(c, along(keys, v), v % 5 ? 172 : 158, 184, C.white, 4)
  limit(c, keys, 100.6)
  numbers(c, keys, [0, 25, 50, 75, 80, 85, 90, 95, 100], 128, 32)
  text(c, 'FAN', X, 142, 32, C.white, 'center')
  text(c, 'PERCENT', X, 250, 20, C.white, 'center')
  text(c, 'RPM', X, 272, 20, C.white, 'center')
  needle(c, along(keys, e.fan * 100), -20, 168, 9)
}

function core(c: Context, e: Engine): void {
  const keys = SCALES.core, percent = e.core * 100
  face(c)
  band(c, keys, 56, 100.5, C.green)
  band(c, keys, 100.5, 103, C.yellow)
  ticks(c, keys, 0, 100, 2, 10, 172, 158, 4)
  numbers(c, keys, every(0, 100, 10), 130, 30)
  limit(c, keys, 104)
  text(c, 'CORE', 262, 156, 26, C.white, 'center')
  text(c, 'PERCENT', X, 248, 22, C.white, 'center')
  text(c, 'RPM', X, 274, 28, C.white, 'center')
  // the little one reads the last figure
  const small: Place = [126, 116]
  disc(c, small[0], small[1], 54, C.face)
  for (let k = 0; k < 10; k++) number(c, String(k), k * 36, 42, 16, C.white, small)
  needle(c, (percent % 10) * 36, -10, 32, 5, C.white, 6, small)
  needle(c, along(keys, percent), -20, 168, 9)
}

function flow(c: Context, e: Engine): void {
  const keys = SCALES.flow
  face(c)
  band(c, keys, 1.6, 42.5, C.green)
  ticks(c, keys, 0, 50, 1, 5, 172, 158, 4)
  numbers(c, keys, every(0, 50, 5), 126, 30)
  limit(c, keys, 1.2)
  text(c, 'FUEL', X, 142, 23, C.white, 'center')
  text(c, 'FLOW', X, 164, 23, C.white, 'center')
  text(c, 'PPH X 100', X, 250, 17, C.white, 'center')
  needle(c, along(keys, (e.flow * POUNDS * 3600) / 100), -20, 168, 9)
}

function oil(c: Context, e: Engine): void {
  const keys = SCALES.oil
  face(c)
  band(c, keys, 34, 55, C.yellow)
  band(c, keys, 55, 95, C.green)
  ticks(c, keys, 0, 100, 5, 20, 164, 152, 6)
  numbers(c, keys, every(0, 100, 20), 122, 34)
  for (const v of [32, 97]) limit(c, keys, v)
  text(c, 'PSI', X, 128, 26, C.white, 'center')
  text(c, 'OIL PRESS', X + 4, 262, 26, C.white, 'center')
  needle(c, along(keys, e.oil), -20, 160, 9)
}

function auxiliary(c: Context, s: State, which: 'speed' | 'exhaust'): void {
  const keys = SCALES[which], fast = which === 'speed'
  face(c)
  if (fast) {
    ticks(c, keys, 0, 120, 2, 20, 172, 158, 4)
    numbers(c, keys, every(0, 120, 20), 126, 30)
    limit(c, keys, 110)
    text(c, 'RPM', X, 262, 26, C.white, 'center')
    text(c, 'APU', 268, 146, 26, C.white, 'center')
  } else {
    band(c, keys, 2.15, 7.3, C.green)
    band(c, keys, 7.3, 7.9, C.yellow)
    ticks(c, keys, 0, 10, 0.2, 1, 172, 158, 4)
    numbers(c, keys, every(0, 10, 1), 126, 30)
    for (const v of [8.1, 9.7]) limit(c, keys, v)
    text(c, 'APU', 168, 134, 26, C.white, 'center')
    text(c, 'EGT', 262, 146, 22, C.white, 'center')
    text(c, 'C X 100', X, 256, 19, C.white, 'center')
  }
  needle(c, along(keys, fast ? s.auxiliary.speed * 100 : s.auxiliary.heat / 100), -20, 168, 9)
}

function fuel(c: Context, s: State): void {
  face(c)
  for (const keys of [SCALES.left, SCALES.right]) {
    ticks(c, keys, 0, 6, 0.1, 1, 174, 158, 3)
    ticks(c, keys, 0, 6, 0.5, 1, 166, 158, 4)
    numbers(c, keys, [1, 2, 3, 4, 5], 128, 30)
  }
  number(c, '6', 0, 144, 30)
  number(c, '0', 180, 146, 34)
  text(c, 'TOTAL LBS', X, 84, 16, C.white, 'center')
  const total = Math.round((s.fuel.total * POUNDS) / 100)
  drums(c, `${digits(total, total > 99 ? 3 : 2)}00`, X, 116, 30)
  text(c, 'L', 112, 192, 28, C.white, 'center')
  text(c, 'R', 288, 192, 28, C.white, 'center')
  text(c, 'FUEL', X, 262, 34, C.white, 'center')
  text(c, 'LBS X 1000', X, 288, 17, C.white, 'center')
  if (!s.powered) flag(c, X, 160, 'OFF', 60, 26)
  needle(c, along(SCALES.left, (s.fuel.left * POUNDS) / 1000), 0, 164, 8, C.white, 0)
  needle(c, along(SCALES.right, (s.fuel.right * POUNDS) / 1000), 0, 164, 8, C.white, 30)
}

function flaps(c: Context, s: State): void {
  const keys = SCALES.flaps
  face(c)
  text(c, 'FLAPS', 222, 76, 46, C.white, 'center')
  text(c, 'DEGREES', 222, 112, 28, C.white, 'center')
  const curve = (from: readonly number[], by: readonly number[], to: readonly number[]) => Array.from({ length: 13 }, (_, i) => [0, 1].map((k) => from[k] * (1 - i / 12) ** 2 + by[k] * 2 * (1 - i / 12) * (i / 12) + to[k] * (i / 12) ** 2))
  lines(c, [...curve([48, 182], [110, 162], [236, 206]), ...curve([52, 210], [28, 200], [48, 182])], C.white, 5)
  ticks(c, keys, 0, 30, 2, 10, 172, 160, 5)
  numbers(c, keys, [0, 10, 20, 30], 134, 34)
  if (!s.powered) flag(c, 70, 104, 'OFF', 54, 26)
  needle(c, along(keys, s.flaps), 60, 170, 14, C.white, 0)
}

const plain = (c: Context, keys: Scale, small: number, large: number, values: readonly number[], size: number, value: number, title: readonly [string, number, number][]): void => {
  ticks(c, keys, keys[0][0], keys[keys.length - 1][0], small, large, 170, 156, 5)
  numbers(c, keys, values, 122, size)
  for (const [words, y, tall] of title) text(c, words, X, y, tall, C.white, 'center')
  needle(c, along(keys, value), -20, 164, 10)
}

// draw puts a dial's face and needles on its canvas, ROUND dots square.
export function draw(c: Context, dial: Dial, s: State): void {
  const e = s.engines[dial.endsWith('_right') ? 1 : 0]
  switch (dial) {
    case 'accelerometer': return accelerometer(c, s)
    case 'airspeed': return airspeed(c, s)
    case 'altimeter': return altimeter(c, s)
    case 'angle_of_attack': return alpha(c, s)
    case 'auxiliary_speed': return auxiliary(c, s, 'speed')
    case 'auxiliary_temperature': return auxiliary(c, s, 'exhaust')
    case 'climb': return climb(c, s)
    case 'core_left': case 'core_right': return core(c, e)
    case 'fan_left': case 'fan_right': return fan(c, e)
    case 'flow_left': case 'flow_right': return flow(c, e)
    case 'oil_left': case 'oil_right': return oil(c, e)
    case 'temperature_left': case 'temperature_right': return heat(c, s, e)
    case 'flaps': return flaps(c, s)
    case 'fuel': return fuel(c, s)
    case 'hydraulic_left': case 'hydraulic_right':
      face(c)
      band(c, SCALES.hydraulic, 2.8, 3.35, C.green, 20)
      limit(c, SCALES.hydraulic, 3.45)
      return plain(c, SCALES.hydraulic, 0.5, 1, every(0, 4, 1), 52, s.hydraulics[dial === 'hydraulic_right' ? 1 : 0] / 1000, [['PSI X 1000', 268, 22]])
    case 'oxygen_quantity':
      face(c)
      return plain(c, SCALES.oxygen, 0.5, 1, every(0, 5, 1), 40, s.powered ? s.oxygen.left : 0, [['LIQUID OXYGEN', 262, 22], ['LITERS', 290, 22]])
    case 'oxygen_pressure':
      face(c)
      return plain(c, SCALES.breath, 50, 100, every(0, 500, 100), 34, s.oxygen.pressure, [['OXYGEN', 142, 22], ['PSI', 262, 24]])
    case 'cabin_altitude':
      face(c)
      return plain(c, SCALES.cabin, 1, 5, every(0, 50, 10), 38, (s.cabin * FEET) / 1000, [['CABIN PRESS', 140, 20], ['ALT', 250, 24], ['X 1000 FT', 278, 18]])
  }
}

// ---- the attitude balls ----

// ball is the sphere seen from in front, its poles turned by the pitch, so its lines
// bend and crowd toward the rim as the real one's do.
function ball(c: Context, middle: Place, radius: number, pitch: number, roll: number, words: number): void {
  const p = pitch, cos = Math.cos(p), sin = Math.sin(p)
  // place is where a point at an elevation and off to the side comes, and how near it is.
  const place = (up: number, side: number): [number, number, number] => [
    Math.cos(up) * Math.sin(side) * radius, -(Math.sin(up) * cos - Math.cos(up) * Math.cos(side) * sin) * radius, Math.sin(up) * sin + Math.cos(up) * Math.cos(side) * cos,
  ]
  const run = (points: [number, number, number][], colour: string, width: number) => {
    for (let i = 1; i < points.length; i++) if (points[i - 1][2] > 0.02 && points[i][2] > 0.02) lines(c, [points[i - 1], points[i]], colour, width)
  }
  c.save()
  c.beginPath()
  c.arc(middle[0], middle[1], radius, 0, Math.PI * 2)
  c.clip()
  c.translate(middle[0], middle[1])
  c.rotate(-roll)
  c.fillStyle = C.sky
  c.fillRect(-radius, -radius, radius * 2, radius * 2)
  const horizon = every(-90, 90, 6).map((k) => place(0, k * D)), low = every(0, 180, 6).map((k): Place => [Math.cos(k * D) * radius * 1.01, Math.sin(k * D) * radius * 1.01])
  shape(c, [...horizon.map(([x, y]): Place => [x, y]), ...low], C.ball)
  const unit = radius / 296
  for (let k = -84; k < 90; k += 12) run([place(0, k * D), place(0, (k + 6) * D)], C.white, 9 * unit)
  // the ground: lines running to the horizon and across it
  for (const side of [-60, -40, -20, 20, 40, 60]) run(every(-60, 0, 4).map((v) => place(v * D, side * (1 + v / 90) * D)), '#aeb6b4', 3 * unit)
  for (const v of [-6, -14, -26]) run(every(-80, 80, 5).map((k) => place(v * D, k * D)), '#aeb6b4', 3 * unit)
  for (let v = -80; v <= 80; v += 5) {
    if (!v) continue
    const colour = v > 0 ? C.dark : C.white, [, y, near] = place(v * D, 0), wide = (v % 30 === 0 ? 20 : v % 10 ? 4 : 14) * unit
    if (near < 0.15) continue
    lines(c, [[-wide, y], [wide, y]], colour, 4 * unit)
    if (v % 30 === 0) for (const side of [-1, 1]) text(c, side < 0 ? String(Math.abs(v / 10)) : '0', side * 42 * unit, y, 36 * unit * Math.sqrt(near), colour, 'center')
  }
  if (words) for (const [v, word] of [[45, 'CLIMB'], [-42, 'DIVE']] as const) {
    const [, y, near] = place(v * D, 0)
    if (near > 0.2) for (const [i, half] of [word.slice(0, v > 0 ? 3 : 2), word.slice(v > 0 ? 3 : 2)].entries()) text(c, half, (i ? 1 : -1) * 12 * unit, y, words, v > 0 ? C.dark : C.white, i ? 'left' : 'right')
  }
  c.restore()
}
const pointer = (c: Context, middle: Place, angle: number, tip: number, foot: number, half: number, colour: string = C.white) => shape(c, [at(angle, tip, middle), at(angle - half, foot, middle), at(angle + half, foot, middle)], colour)

function attitude(c: Context, s: State): void {
  const { width, height } = SIZE.attitude, m: Place = [452, 394], mm = 8
  face(c, width, height)
  disc(c, m[0], m[1], 47 * mm, C.metal)
  disc(c, m[0], m[1], 39 * mm, C.face)
  ball(c, m, 37 * mm, s.powered ? s.pitch + s.trim : 0.35, s.powered ? s.roll : 0.5, 34)
  // the bank's marks on the ring, below, and its pointer inside them
  for (const k of [-60, -30, 30, 60]) tick(c, 180 + k, 39.5 * mm, 45 * mm, C.white, 6, m)
  for (const k of [-20, -10, 10, 20]) tick(c, 180 + k, 40 * mm, 43.5 * mm, C.white, 5, m)
  for (const k of [-90, 0, 90]) tick(c, k, 40 * mm, 45 * mm, C.white, 6, m)
  pointer(c, m, 180, 39.5 * mm, 45 * mm, 2, C.white)
  const bank = s.powered ? degrees(s.roll) : 28
  for (const k of [0, 180]) pointer(c, m, k - bank, 38.5 * mm, 32.5 * mm, 3.4)
  // the aircraft, fixed to the case
  for (const side of [-1, 1]) {
    lines(c, [[m[0] + side * 9 * mm, m[1]], [m[0] + side * 24 * mm, m[1]]], '#101214', 13)
    lines(c, [[m[0] + side * 9 * mm, m[1]], [m[0] + side * 24 * mm, m[1]]], C.white, 8)
    lines(c, [[m[0], m[1]], [m[0] + side * 6 * mm, m[1] + 6.5 * mm], [m[0] + side * 11 * mm, m[1]]], C.white, 6)
  }
  disc(c, m[0], m[1], 6, C.white)
  // the glide path's dots down the left, and its pointer
  for (const k of [-2, -1, 1, 2]) disc(c, 26, m[1] + k * 60, 5, C.white)
  lines(c, [[10, m[1]], [46, m[1]]], C.white, 5)
  if (s.glide !== null) shape(c, [[60, m[1] + clamp(s.glide, -2.2, 2.2) * 60], [36, m[1] + clamp(s.glide, -2.2, 2.2) * 60 - 12], [36, m[1] + clamp(s.glide, -2.2, 2.2) * 60 + 12]], C.white)
  // the steering bars
  if (s.bars) {
    const x = m[0] + clamp(s.bars.bank, -1, 1) * 17 * mm, y = m[1] - clamp(s.bars.pitch, -1, 1) * 17 * mm
    lines(c, [[x, m[1] - 22 * mm], [x, m[1] + 24 * mm]], C.yellow, 7)
    lines(c, [[m[0] - 24 * mm, y], [m[0] + 24 * mm, y]], C.yellow, 7)
  }
  if (!s.powered) {
    c.save()
    c.translate(m[0] - 30 * mm, m[1] + 33 * mm)
    c.rotate(42 * D)
    flag(c, 0, 0, 'OFF', 112, 52)
    c.restore()
  }
  // the slip's ball in its tube, and the turn's needle under it
  const y = height - 9.6 * mm, x = m[0]
  c.fillStyle = '#08090a'
  c.fillRect(x - 17.5 * mm, y - 4.8 * mm, 35 * mm, 11.6 * mm)
  c.fillStyle = '#33383b'
  c.fillRect(x - 15 * mm, y - 4.4 * mm, 30 * mm, 4.4 * mm)
  disc(c, x + clamp(-s.side / 0.12, -1, 1) * 12.5 * mm, y - 2.2 * mm, 2.1 * mm, C.white)
  for (const side of [-1, 1]) lines(c, [[x + side * 2.9 * mm, y - 4.6 * mm], [x + side * 2.9 * mm, y + 0.2 * mm]], C.white, 4)
  c.fillStyle = C.white
  for (const k of [-2, 0, 2]) c.fillRect(x + k * 6 * mm - 3 * mm, y + 1.2 * mm, 6 * mm, 2.4 * mm)
  c.fillRect(x + (s.powered ? clamp(s.turn / (3 * D), -1.3, 1.3) : 0) * 12 * mm - 1.6 * mm, y + 3.8 * mm, 3.2 * mm, 2.6 * mm)
}

function standby(c: Context, s: State): void {
  const { width, height } = SIZE.standby_attitude, m: Place = [235, 235]
  face(c, width, height)
  disc(c, m[0], m[1], 232, C.metal)
  ball(c, m, 176, s.pitch, s.roll, 24)
  for (const k of [-90, -60, -30, 30, 60, 90]) tick(c, 180 + k, 182, 212, C.white, 5, m)
  for (const k of [-20, -10, 10, 20]) tick(c, 180 + k, 182, 200, C.white, 4, m)
  pointer(c, m, 180, 186, 212, 3)
  pointer(c, m, 180 - degrees(s.roll), 178, 152, 4)
  for (const side of [-1, 1]) {
    lines(c, [[m[0] + side * 44, m[1]], [m[0] + side * 124, m[1]]], C.white, 7)
    lines(c, [[m[0], m[1]], [m[0] + side * 26, m[1] + 24], [m[0] + side * 48, m[1]]], C.white, 5)
  }
}

// ---- the course card ----

function course(c: Context, s: State): void {
  const { width, height } = SIZE.course, m: Place = [464, 410], mm = 8, now = degrees(s.heading)
  face(c, width, height)
  for (let k = 0; k < 180; k++) tick(c, k * 2 - now, (k % 5 ? 32.4 : 30.8) * mm, 34.4 * mm, C.white, k % 5 ? 3 : 5, m)
  for (let k = 0; k < 12; k++) {
    const angle = k * 30 - now
    c.save()
    c.translate(...at(angle, 27 * mm, m))
    c.rotate(angle * D)
    text(c, k % 3 ? String(k * 3) : 'NESW'[k / 3], 0, 0, k % 3 ? 40 : 46, C.white, 'center')
    c.restore()
  }
  c.beginPath()
  c.arc(m[0], m[1], 35.2 * mm, 0, Math.PI * 2)
  c.strokeStyle = C.metal
  c.lineWidth = 4
  c.stroke()
  for (const k of every(0, 315, 45)) tick(c, k, k ? 41.5 * mm : 35 * mm, 45 * mm, C.white, 5, m)
  // the heading set: two blocks outside the card
  const bug = degrees(s.bug) - now
  for (const side of [-2.6, 2.6]) tick(c, bug + side, 34.8 * mm, 37.4 * mm, C.white, 22, m)
  // pointer one to the steerpoint, two to the station
  const rider = (bearing: number, name: string) => {
    const angle = degrees(bearing) - now
    shape(c, [at(angle, 41.5 * mm, m), at(angle - 3.6, 38.5 * mm, m), at(angle - 3.2, 35.6 * mm, m), at(angle + 3.2, 35.6 * mm, m), at(angle + 3.6, 38.5 * mm, m)], C.white)
    tick(c, angle + 180, 35.6 * mm, 40.4 * mm, C.white, 24, m)
    for (const [a, r] of [[angle, 37.6], [angle + 180, 38]]) number(c, name, a, r * mm, 20, C.dark, m)
  }
  if (s.powered && s.steer !== null) rider(s.steer, '1')
  if (s.powered && s.course.bearing !== null) rider(s.course.bearing, '2')
  // the course: its arrow, dots, bar and the triangle to or from
  c.save()
  c.translate(m[0], m[1])
  c.rotate((degrees(s.course.set) - now) * D)
  lines(c, [[0, -23.5 * mm], [0, -16 * mm]], C.white, 11)
  shape(c, [[0, -25.5 * mm], [-1.9 * mm, -21.5 * mm], [1.9 * mm, -21.5 * mm]], C.white)
  lines(c, [[0, 16 * mm], [0, 25.5 * mm]], C.white, 11)
  lines(c, [[-3.6 * mm, 22.4 * mm], [3.6 * mm, 22.4 * mm]], C.white, 11)
  for (const k of [-2, -1, 1, 2]) disc(c, k * 8 * mm, 0, 6, C.white)
  if (s.powered && s.course.off !== null) {
    lines(c, [[clamp(s.course.off, -2.2, 2.2) * 8 * mm, -15 * mm], [clamp(s.course.off, -2.2, 2.2) * 8 * mm, 15 * mm]], C.white, 9)
    const side = s.course.to ? -1 : 1
    shape(c, [[0, side * 12.4 * mm], [-1.9 * mm, side * 9 * mm], [1.9 * mm, side * 9 * mm]], C.white)
  } else {
    lines(c, [[0, -15 * mm], [0, 15 * mm]], C.white, 9)
    flag(c, -4 * mm, 12 * mm, '', 7.4 * mm, 4 * mm, C.yellow)
  }
  c.restore()
  // the aircraft
  lines(c, [[m[0], m[1] - 6 * mm], [m[0], m[1] + 6.6 * mm]], C.white, 6)
  lines(c, [[m[0] - 6.4 * mm, m[1]], [m[0] + 6.4 * mm, m[1]]], C.white, 6)
  lines(c, [[m[0] - 2.4 * mm, m[1] + 5.6 * mm], [m[0] + 2.4 * mm, m[1] + 5.6 * mm]], C.white, 6)
  // the two counters
  const range = s.course.range
  if (range === null || !s.powered) {
    drums(c, '000', 76, 92, 46)
    flag(c, 76, 92, '', 112, 22)
  } else drums(c, digits(Math.min(999, Math.floor(range * MILES)), 3), 76, 92, 46, (range * MILES) % 1 || 0.001)
  text(c, 'MILES', 76, 148, 26, C.white, 'center')
  drums(c, digits(Math.round(degrees(s.course.set)) % 360, 3), width - 76, 92, 46)
  text(c, 'COURSE', width - 76, 148, 26, C.white, 'center')
  if (!s.powered) flag(c, width - 60, 250, 'OFF', 86, 40)
}

function compass(c: Context, s: State): void {
  // the card is read from its far side, so its numbers fall to the left as the heading grows
  const { width, height } = SIZE.compass_card, now = degrees(s.heading)
  face(c, width, height)
  for (let k = Math.ceil((now - 45) / 5); k * 5 <= now + 45; k++) {
    const x = width / 2 + (now - k * 5) * 4.4, value = ((k * 5) % 360 + 360) % 360
    lines(c, [[x, 148], [x, k % 2 ? 166 : 178]], C.white, 4)
    if (value % 30 === 0) text(c, value % 90 ? String(value / 10) : 'NESW'[value / 90], x, 112, 46, C.white, 'center')
  }
  lines(c, [[width / 2, 30], [width / 2, height - 30]], C.white, 4)
}

// show puts a window's ball or card on its canvas.
export function show(c: Context, window: Window, s: State): void {
  if (window === 'attitude') attitude(c, s)
  else if (window === 'course') course(c, s)
  else if (window === 'standby_attitude') standby(c, s)
  else compass(c, s)
}
