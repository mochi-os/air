// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-16C's dials, tapes and counters (claude/plans/air-f16.md, Displays). The
// scales, their numbers' places, their colours and their red and green marks were
// read off photos of real cockpits (tools/f16/references/research/displays-2026-12-24:
// flickr4133245772 for the main panel and the engine's, flickr7323432014 for oxygen
// and emergency fuel, which it also has lit). Guessed: the cabin's scale, which no
// photo reads, the red marks' meaning, and the speedbrake's window.
//
// Pure: the engine says how the jet stands and gives a context for each.

import { box, lines, text, type Context } from './panorama'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852, POUNDS = 2.20462, INCHES = 1 / 33.8639

export type Dial =
  | 'airspeed' | 'altitude' | 'attitude' | 'course' | 'standby_attitude' | 'oil_pressure' | 'nozzle_position' | 'engine_speed' | 'engine_temperature'
  | 'fuel_quantity' | 'hydraulic_a' | 'hydraulic_b' | 'oxygen' | 'emergency_fuel' | 'cabin_altitude' | 'clock'
export type Window = 'alpha_tape' | 'vertical_speed_tape' | 'compass' | 'fuel_flow' | 'course_distance' | 'course_selected' | 'radio_preset' | 'speedbrake_indicator'

// A dial's canvas is a square its glass just fits in; a window's has ten dots to a
// millimetre, the smallest thirty.
export const ROUND = 400
export const SIZE: Record<Window, { width: number; height: number }> = {
  alpha_tape: { width: 218, height: 584 }, vertical_speed_tape: { width: 218, height: 584 }, compass: { width: 440, height: 312 }, fuel_flow: { width: 317, height: 101 },
  course_distance: { width: 366, height: 122 }, course_selected: { width: 366, height: 122 }, radio_preset: { width: 309, height: 254 }, speedbrake_indicator: { width: 348, height: 398 },
}

export interface State {
  powered: boolean // false shows the flags and stops what runs on current
  clock: number // s since midnight
  airspeed: number // m/s calibrated
  mach: number
  altitude: number // m, by the setting
  pressure: number // hPa set
  pitch: number // rad
  roll: number // rad, + right wing down
  heading: number // rad, magnetic
  alpha: number // rad
  climb: number // m/s
  course: { set: number; bearing: number | null; range: number | null; off: number | null; to: boolean } // rad; m; dots of the bar, + the course lies right; to the station or from it
  bug: number // rad: the heading marker
  engine: { speed: number; heat: number; nozzle: number; oil: number; flow: number } // share, C, share, psi, kg/s
  fuel: { total: number; forward: number; aft: number } // kg, the needles' as the selector has them
  hydraulics: [number, number] // psi
  oxygen: number // l
  emergency: number // share of the emergency power unit's fuel
  cabin: number // m
  channel: number
  speedbrake: number // share
}

const C = { face: '#0b0d10', blue: '#141a30', white: '#eceae2', red: '#e0392b', green: '#31b56a', yellow: '#e6c52e', orange: '#e2542c', sky: '#5b93b4', ground: '#59392f', dark: '#15161a' }
const X = ROUND / 2
const round = (radians: number) => ((radians / D) % 360 + 360) % 360
const digits = (value: number, width: number) => String(Math.max(0, Math.round(value))).padStart(width, '0')

// along reads a scale: [value, degrees clockwise from the top], straight between and
// held at its ends.
export function along(keys: readonly (readonly [number, number])[], value: number): number {
  for (let i = 1; i < keys.length; i++) {
    const [a, x] = keys[i - 1], [b, y] = keys[i]
    if (value <= b || i === keys.length - 1) return x + (y - x) * Math.max(0, Math.min(1, (value - a) / (b - a)))
  }
  return keys[0][1]
}

// The scales, each number where the photo has it.
export const SCALES = {
  oil: [[0, 135], [100, 405]], // psi
  nozzle: [[0, 48], [100, 293]], // percent open
  speed: [[0, -20], [60, 90], [110, 330]], // percent
  heat: [[200, 95], [700, 214], [1000, 382], [1200, 423]], // C
  fuel: [[0, 227], [4200, 483.2]], // lb
  hydraulic: [[0, 100], [4000, 420]], // psi
  oxygen: [[0, 262], [5, 437]], // l
  emergency: [[0, 235], [100, 485]], // percent
  cabin: [[0, 215], [50000, 505]], // ft
} as const satisfies Record<string, readonly (readonly [number, number])[]>

// swift is the airspeed's place on its dial: even steps for even ratios, 99.4 degrees
// to a doubling, which holds the photo's numbers from 1 to 7 within 4 degrees. The
// Mach disc turns under the same needle on the same steps.
export const swift = (knots: number) => 230 + 99.4 * Math.log2(Math.max(60, Math.min(850, knots)) / 400)

const at = (angle: number, radius: number): [number, number] => [X + Math.sin(angle * D) * radius, X - Math.cos(angle * D) * radius]
function tick(c: Context, angle: number, from: number, to: number, colour = C.white, width = 4): void {
  lines(c, [at(angle, from), at(angle, to)], colour, width)
}
function number(c: Context, words: string, angle: number, radius: number, size: number, colour = C.white): void {
  const [x, y] = at(angle, radius)
  text(c, words, x, y, size, colour, 'center')
}
function disc(c: Context, x: number, y: number, radius: number, colour: string): void {
  c.beginPath()
  c.arc(x, y, radius, 0, Math.PI * 2)
  c.fillStyle = colour
  c.fill()
}
function face(c: Context, colour = C.face): void {
  c.setLineDash([])
  c.fillStyle = colour
  c.fillRect(0, 0, ROUND, ROUND)
}
// needle is a pointer: broad to near its end, then a point, with a cap on its shaft.
function needle(c: Context, angle: number, from: number, to: number, wide: number, colour = C.white, cap = 26): void {
  const side = (s: number, r: number) => [X + Math.sin(angle * D) * r + Math.cos(angle * D) * s, X - Math.cos(angle * D) * r + Math.sin(angle * D) * s]
  c.beginPath()
  ;[side(-wide, from), side(-wide, to - wide * 2.5), side(0, to), side(wide, to - wide * 2.5), side(wide, from)].forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  c.closePath()
  c.fillStyle = colour
  c.fill()
  if (cap) disc(c, X, X, cap, C.dark)
}
// count is a drum counter's window: its digits in white on black, framed.
function count(c: Context, words: string, x: number, y: number, size: number, framed = true): void {
  const wide = size * 0.72
  ;[...words].forEach((letter, i) => {
    const middle = x + (i - (words.length - 1) / 2) * wide
    c.fillStyle = '#050506'
    c.fillRect(middle - wide / 2 + 1, y - size * 0.68, wide - 2, size * 1.36)
    if (letter === '/') for (let k = 0; k < 4; k++) lines(c, [[middle - wide / 2 + 3, y - size * 0.5 + (k + 0.8) * size * 0.3], [middle + wide / 2 - 3, y - size * 0.5 + k * size * 0.3]], C.white, 3)
    else text(c, letter, middle, y, size, C.white, 'center')
  })
  if (framed) box(c, x - (words.length * wide) / 2 - 4, y - size * 0.72, words.length * wide + 8, size * 1.44, C.white, 3)
}

type Scale = readonly (readonly [number, number])[]
interface Marks { small: number; large: number; numbers: [number, string][]; size: number; inner: number }
// plain is a dial of one needle on one scale.
function plain(c: Context, scale: Scale, marks: Marks, value: number, title: [string, number, number][], colour = C.face): void {
  face(c, colour)
  const low = scale[0][0], high = scale[scale.length - 1][0]
  for (let v = low; v <= high + 1e-6; v += marks.small) tick(c, along(scale, v), Math.abs(v / marks.large - Math.round(v / marks.large)) < 1e-6 ? 158 : 172, 190)
  for (const [v, words] of marks.numbers) number(c, words, along(scale, v), marks.inner, marks.size)
  for (const [words, y, size] of title) text(c, words, X, y, size, C.white, 'center')
  needle(c, along(scale, value), -20, 165, 9)
}
const every = (from: number, to: number, step: number, by = 1): [number, string][] => Array.from({ length: Math.round((to - from) / step) + 1 }, (_, i) => [from + i * step, String(Math.round((from + i * step) / by))])

function airspeed(c: Context, s: State): void {
  face(c, '#12171c')
  for (let v = 80; v <= 850; v += v < 200 ? 10 : v < 400 ? 10 : 20) tick(c, swift(v), v % 100 ? 176 : 164, 192, C.white, v % 100 ? 3 : 5)
  for (const [v, words] of [[100, '1'], [150, '15'], [200, '2'], [300, '3'], [400, '4'], [500, '5'], [600, '6'], [700, '7'], [800, '8']] as const) number(c, words, swift(v), 140, 40)
  const now = swift(s.airspeed * KNOTS), mach = (value: number) => now + 99.4 * Math.log2(value / Math.max(0.2, s.mach))
  disc(c, X, X, 112, '#20262b')
  for (let m = 5; m <= 22; m++) {
    const angle = mach(m / 10)
    if (Math.abs(angle - now) > 150) continue
    tick(c, angle, 98, 112, C.white, 3)
    if (m <= 10 || [12, 14, 16, 20].includes(m)) number(c, m < 10 ? `.${m}` : `${Math.floor(m / 10)}${m % 10 ? `.${m % 10}` : ''}`, angle, 80, 24)
  }
  text(c, 'MACH', X, X + 40, 22, C.white, 'center')
  tick(c, swift(800), 150, 192, C.red, 7) // the airframe's limit
  needle(c, now, 0, 184, 6, C.white, 16)
}

function altitude(c: Context, s: State): void {
  face(c, '#10170f')
  for (let k = 0; k < 50; k++) tick(c, k * 7.2, k % 5 ? 178 : 164, 192, C.white, k % 5 ? 3 : 5)
  for (let k = 0; k < 10; k++) number(c, String(k), k * 36, 138, 44)
  const feet = Math.max(0, s.altitude * FEET), whole = Math.floor(feet / 100)
  text(c, 'ALT', 258, 128, 28, C.white, 'center')
  const thousands = Math.floor(whole / 10)
  count(c, `${thousands < 10 ? '/' : Math.floor(thousands / 10)}${thousands % 10}${whole % 10}00`, 160, 200, 40)
  text(c, `${digits(s.pressure * INCHES * 100, 4)}`, 262, 262, 28, C.white, 'center')
  if (!s.powered) {
    c.fillStyle = C.yellow
    c.fillRect(96, 104, 74, 30)
    text(c, 'PNEU', 133, 120, 22, C.dark, 'center')
  }
  needle(c, ((feet % 1000) / 1000) * 360, 30, 184, 7, C.white, 0)
}

// ball is the attitude's: blue over brown, a line each 10 degrees, the aircraft fixed.
function ball(c: Context, s: State, radius: number, dots: number, words: boolean): void {
  c.save()
  c.beginPath()
  c.arc(X, X, radius, 0, Math.PI * 2)
  c.clip()
  c.translate(X, X)
  c.rotate(-s.roll)
  const y = (s.pitch / D) * dots
  c.fillStyle = C.sky
  c.fillRect(-ROUND, y - 90 * dots - ROUND, ROUND * 2, 90 * dots + ROUND)
  c.fillStyle = C.ground
  c.fillRect(-ROUND, y, ROUND * 2, 90 * dots + ROUND)
  lines(c, [[-ROUND, y], [ROUND, y]], C.white, 4)
  for (let k = -8; k <= 8; k++) {
    if (!k) continue
    const v = y - k * 10 * dots, half = k % 3 ? 44 : 74
    lines(c, [[-half, v], [half, v]], C.white, 3)
    if (k % 3 === 0 && k) for (const side of [-1, 1]) text(c, String(Math.abs(k * 10)), side * (half + 22), v, 22, C.white, 'center')
  }
  if (words) {
    text(c, 'CLIMB', 0, y - 15 * dots, 24, C.white, 'center')
    text(c, 'DIVE', 0, y + 15 * dots, 24, C.white, 'center')
  }
  c.restore()
}
function banked(c: Context, s: State, radius: number): void {
  for (const k of [-60, -45, -30, -20, -10, 0, 10, 20, 30, 45, 60]) tick(c, 180 + k, radius + 4, radius + (k % 30 ? 16 : 26), C.white, 4)
  const angle = 180 - round(s.roll)
  c.beginPath()
  ;[at(angle, radius + 2), at(angle - 5, radius - 20), at(angle + 5, radius - 20)].forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  c.closePath()
  c.fillStyle = C.white
  c.fill()
}
function attitude(c: Context, s: State): void {
  face(c, '#1c2126')
  ball(c, s, 158, 3.6, true)
  banked(c, s, 158)
  lines(c, [[70, X], [160, X]], C.yellow, 7)
  lines(c, [[240, X], [330, X]], C.yellow, 7)
  lines(c, [[165, X], [182, X + 16], [X, X], [218, X + 16], [235, X]], C.white, 5)
  if (!s.powered) flag(c, 84, 122, 'OFF')
}
function standby(c: Context, s: State): void {
  face(c, '#101322')
  ball(c, s, 176, 4.2, false)
  banked(c, s, 170)
  lines(c, [[60, X], [150, X], [170, X + 18], [230, X + 18], [250, X], [340, X]], '#f0762c', 8)
}
function flag(c: Context, x: number, y: number, words: string): void {
  c.fillStyle = C.orange
  c.fillRect(x - 38, y - 18, 76, 36)
  text(c, words, x, y, 24, C.dark, 'center')
}

// course is the horizontal situation: the card turned to the heading, the course's
// arrow with its bar, the bearing's pointer outside and the marker set.
function course(c: Context, s: State): void {
  face(c, '#12172b')
  const now = round(s.heading)
  for (let k = 0; k < 72; k++) tick(c, k * 5 - now, k % 2 ? 142 : 132, 152, C.white, 3)
  for (let k = 0; k < 12; k++) {
    const angle = k * 30 - now, words = k % 3 ? String(k * 3) : 'NESW'[k / 3]
    c.save()
    c.translate(...at(angle, 112))
    c.rotate(angle * D)
    text(c, words, 0, 0, 30, C.white, 'center')
    c.restore()
  }
  tick(c, 0, 154, 186, C.white, 5)
  for (const k of [45, 90, 135, 180, 225, 270, 315]) tick(c, k, 156, 168, C.white, 4)
  const bug = round(s.bug) - now
  for (const side of [-4, 4]) tick(c, bug + side, 146, 160, C.white, 9)
  if (s.course.bearing !== null) {
    const angle = round(s.course.bearing) - now
    lines(c, [at(angle, 188), at(angle - 6, 160), at(angle + 6, 160)], C.white, 5, true)
    tick(c, angle + 180, 158, 186, C.white, 7)
  }
  c.save()
  c.translate(X, X)
  c.rotate((round(s.course.set) - now) * D)
  lines(c, [[0, -96], [0, -50]], C.white, 7)
  lines(c, [[-12, -76], [0, -98], [12, -76]], C.white, 5)
  lines(c, [[0, 50], [0, 96]], C.white, 7)
  for (const k of [-2, -1, 1, 2]) {
    c.beginPath()
    c.arc(k * 27, 0, 5, 0, Math.PI * 2)
    c.fillStyle = C.white
    c.fill()
  }
  if (s.course.off !== null) {
    const x = Math.max(-2, Math.min(2, s.course.off)) * 27
    lines(c, [[x, -46], [x, 46]], C.white, 7)
    const y = s.course.to ? -1 : 1
    lines(c, [[50, 30 * y], [62, 48 * y], [38, 48 * y]], C.white, 4, true)
  }
  c.restore()
  lines(c, [[X, X - 22], [X, X + 26]], C.white, 5)
  lines(c, [[X - 22, X], [X + 22, X]], C.white, 5)
  lines(c, [[X - 10, X + 22], [X + 10, X + 22]], C.white, 4)
  if (!s.powered) flag(c, 262, 150, 'OFF')
}

function fuel(c: Context, s: State): void {
  const scale = SCALES.fuel
  face(c, C.blue)
  for (let v = 0; v <= 4200; v += 100) tick(c, along(scale, v), v % 500 ? 176 : 160, 192, C.white, v % 500 ? 3 : 5)
  for (const [v, words] of every(0, 4000, 500, 100)) number(c, words, along(scale, v), 134, 34)
  text(c, 'FUEL', X, 150, 24, C.white, 'center')
  text(c, 'QTY LBS X 100', X, 256, 19, C.white, 'center')
  count(c, `${digits((s.fuel.total * POUNDS) / 100, 3)}00`, X, 298, 38, false)
  text(c, 'TOTAL', X, 344, 24, C.white, 'center')
  needle(c, along(scale, s.fuel.aft * POUNDS), 0, 164, 9, C.white, 0)
  needle(c, along(scale, s.fuel.forward * POUNDS), 0, 164, 9, C.white, 22)
  number(c, 'A', along(scale, s.fuel.aft * POUNDS), 100, 20, C.dark)
  number(c, 'F', along(scale, s.fuel.forward * POUNDS), 100, 20, C.dark)
}

function hydraulic(c: Context, value: number): void {
  const scale = SCALES.hydraulic
  plain(c, scale, { small: 500, large: 1000, numbers: every(0, 4000, 1000, 1000), size: 58, inner: 118 }, value, [])
  for (let v = 2850; v <= 3250; v += 50) tick(c, along(scale, v), 184, 199, C.green, 12)
  tick(c, along(scale, 3500), 160, 199, C.red, 14)
}

function clock(c: Context, s: State): void {
  face(c)
  for (let k = 0; k < 60; k++) tick(c, k * 6, k % 5 ? 180 : 168, 192, C.white, k % 5 ? 3 : 6)
  for (let k = 1; k <= 12; k++) number(c, String(k), k * 30, 142, 34)
  const hours = s.clock / 3600
  needle(c, (hours % 12) * 30, -16, 100, 8, C.white, 0)
  needle(c, ((s.clock / 60) % 60) * 6, -16, 158, 6, C.white, 0)
  needle(c, (Math.floor(s.clock) % 60) * 6, -30, 170, 2, C.white, 12)
}

// draw puts a dial's face and needles on its canvas, ROUND dots square.
export function draw(c: Context, dial: Dial, s: State): void {
  const e = s.engine
  if (dial === 'airspeed') airspeed(c, s)
  else if (dial === 'altitude') altitude(c, s)
  else if (dial === 'attitude') attitude(c, s)
  else if (dial === 'standby_attitude') standby(c, s)
  else if (dial === 'course') course(c, s)
  else if (dial === 'fuel_quantity') fuel(c, s)
  else if (dial === 'hydraulic_a') hydraulic(c, s.hydraulics[0])
  else if (dial === 'hydraulic_b') hydraulic(c, s.hydraulics[1])
  else if (dial === 'clock') clock(c, s)
  else if (dial === 'oil_pressure') {
    plain(c, SCALES.oil, { small: 5, large: 10, numbers: every(0, 100, 20), size: 46, inner: 118 }, e.oil, [['OIL', 146, 26], ['PSI', 254, 26]])
    for (const v of [15, 65]) tick(c, along(SCALES.oil, v), 158, 199, C.red, 14)
  } else if (dial === 'nozzle_position') plain(c, SCALES.nozzle, { small: 10, large: 20, numbers: every(0, 100, 20), size: 42, inner: 118 }, e.nozzle * 100, [['NOZ POS', 66, 32], ['% OPEN', 104, 24]])
  else if (dial === 'engine_speed') {
    const keys = SCALES.speed
    face(c)
    for (let v = 0; v <= 110; v += v < 60 ? 5 : 1) tick(c, along(keys, v), v % 10 ? 172 : 158, 192, C.white, v < 60 ? 5 : 3)
    for (const v of [0, 20, 40, 60, 70, 80, 90, 100, 110]) number(c, String(v), along(keys, v) - (v === 110 ? 9 : 0), 128, 34) // 110 stands back from the 0
    text(c, 'RPM', X, 150, 26, C.white, 'center')
    text(c, 'PERCENT', X, 254, 20, C.white, 'center')
    tick(c, along(keys, 107.5), 158, 199, C.red, 12)
    needle(c, along(keys, e.speed * 100), -20, 172, 9)
  } else if (dial === 'engine_temperature') {
    const keys = SCALES.heat
    face(c, '#161a24')
    for (let v = 200; v <= 1200; v += v < 700 || v >= 1000 ? 50 : 10) tick(c, along(keys, v), v % 100 ? 172 : 154, 192, C.white, v < 700 || v >= 1000 ? 6 : 3)
    for (const v of [2, 3, 4, 5, 6, 7, 8, 9, 10, 12]) number(c, String(v), along(keys, v * 100), 128, 34)
    text(c, 'FTIT', X, 122, 28, C.white, 'center')
    text(c, 'C X 100', X, 154, 22, C.white, 'center')
    tick(c, along(keys, 950), 154, 199, C.red, 14)
    needle(c, along(keys, e.heat), -20, 172, 9)
  } else if (dial === 'oxygen') plain(c, SCALES.oxygen, { small: 0.5, large: 1, numbers: every(0, 5, 1), size: 42, inner: 128 }, s.oxygen, [['LIQUID OXYGEN', 262, 24], ['LITERS', 292, 22]])
  else if (dial === 'emergency_fuel') plain(c, SCALES.emergency, { small: 5, large: 20, numbers: every(0, 100, 20), size: 38, inner: 122 }, s.emergency * 100, [['EPU FUEL', 312, 30], ['PERCENT', 346, 20]])
  else plain(c, SCALES.cabin, { small: 2500, large: 10000, numbers: every(0, 50000, 10000, 1000), size: 40, inner: 122 }, s.cabin * FEET, [['CABIN', 146, 24], ['PRESS ALT', 248, 20], ['X 1000 FT', 274, 17]])
}

// tape is a strip moving past a fixed line: a number every `large`, a mark every `small`.
function tape(c: Context, window: Window, value: number, small: number, large: number, dots: number, colour: (v: number) => string, words: (v: number) => string): void {
  const { width, height } = SIZE[window], middle = height / 2, reach = middle / dots + large
  for (let k = Math.ceil((value - reach) / small); k * small <= value + reach; k++) {
    const v = k * small, y = middle - (v - value) * dots
    c.fillStyle = colour(v)
    c.fillRect(56, y - small * dots, width - 76, small * dots + 1)
    lines(c, [[56, y], [Math.round(v / large) * large === v ? 92 : 76, y]], C.white, 4)
    if (Math.round(v / large) * large === v) text(c, words(v), (width + 76) / 2, y, 40, C.white, 'center')
  }
}

// show puts a window's tape, card or counter on its canvas.
export function show(c: Context, window: Window, s: State): void {
  const { width, height } = SIZE[window]
  c.setLineDash([])
  c.fillStyle = '#07080a'
  c.fillRect(0, 0, width, height)
  if (window === 'alpha_tape') {
    // red above 15 degrees, yellow and green about the approach's 13 and 11
    if (s.powered) tape(c, window, Math.max(-5, Math.min(32, s.alpha / D)), 1, 5, 26, (v) => (v >= 15 ? '#8d241d' : v >= 13 ? '#8a7418' : v >= 9 ? '#1f6b3b' : '#14161a'), String)
    ;[...'AOA'].forEach((letter, i) => text(c, letter, 24, 110 + i * 40, 32, C.white, 'center'))
    ;[...'DEG'].forEach((letter, i) => text(c, letter, 24, 400 + i * 40, 32, C.white, 'center'))
    lines(c, [[44, height / 2], [width - 8, height / 2]], C.white, 6)
    if (!s.powered) flag(c, 136, 250, 'OFF')
  } else if (window === 'vertical_speed_tape') {
    // thousands of feet a minute, blue for climbing and red for sinking
    if (s.powered) tape(c, window, Math.max(-6, Math.min(6, (s.climb * FEET * 60) / 1000)), 0.5, 1, 92, (v) => (v >= 0 ? '#2d6f9e' : '#7d2a22'), (v) => String(Math.abs(v)))
    lines(c, [[width - 6, height / 2 - 18], [width - 40, height / 2], [width - 6, height / 2 + 18]], C.yellow, 6, true)
    if (!s.powered) flag(c, 128, 250, 'OFF')
  } else if (window === 'compass') {
    // the card is read from its far side, so its numbers fall to the left as the heading grows
    const now = round(s.heading)
    for (let k = Math.ceil((now - 45) / 5); k * 5 <= now + 45; k++) {
      const x = width / 2 + (now - k * 5) * 5.2, value = ((k * 5) % 360 + 360) % 360
      lines(c, [[x, 176], [x, k % 2 ? 196 : 210]], C.white, 5)
      if (value % 30 === 0) text(c, value % 90 ? String(value / 10) : 'NESW'[value / 90], x, 136, 54, C.white, 'center')
    }
    lines(c, [[width / 2, 40], [width / 2, height - 40]], C.white, 5)
  } else if (window === 'fuel_flow') count(c, `${digits((s.engine.flow * POUNDS * 3600) / 100, 3)}00`, width / 2, height / 2, 58, false)
  else if (window === 'course_distance') {
    if (s.course.range === null || !s.powered) {
      c.fillStyle = C.orange
      c.fillRect(0, height * 0.3, width, height * 0.4)
    } else count(c, digits(Math.min(999, s.course.range * MILES), 3), width / 2, height / 2, 80, false)
  } else if (window === 'course_selected') count(c, digits(Math.round(round(s.course.set)) % 360, 3), width / 2, height / 2, 80, false)
  else if (window === 'radio_preset') count(c, digits(s.channel, 2), width / 2, height / 2, 150, false)
  else if (!s.powered) for (let k = -4; k < 9; k++) lines(c, [[k * 60, height], [k * 60 + height, 0]], C.white, 14)
  else if (s.speedbrake < 0.02) text(c, 'CLOSED', width / 2, height / 2, 70, C.white, 'center')
  else for (let i = 0; i < 3; i++) for (let k = 0; k < 3; k++) disc(c, width / 2 + (k - 1) * 90, height / 2 + (i - 1) * 90, 26, C.white)
}
