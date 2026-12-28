// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The GI 275's ADI page (30 to 49): the horizon and its ladder, the roll scale, the
// airspeed and altitude tapes against the edge of the glass, the climb, the heading and
// what the small knob sets.

import { box, clamp, type Context, counter, D, decimals, fall, FOOT, INK, KNOT, line, MINUTE, put, shape, width, within, write } from '../paint'
import { unread } from '../suite'
import type { Widget } from '../touch'
import { altitude as high, type Figure, pressure, speed, temperature, wind } from '../units'
import { bug, cardinal, diamond, MIDDLE, press, TONE, tone } from './glass'
import { airspeed, type At, attitude, card, deviation, focused, headed, located, nose, path, radar, titled, type Unit, written } from './state'
import { vision } from './vision'

const EDGE = 232, BAND = 238 // the tapes' outer edge, and the coloured strip's
const FAST = 3.33 // dots a knot
const TALL = 0.378 // dots a foot
export const STEEP = 11.7, PLAIN = 8.9 // dots a degree, with the ground drawn and without
export const pitched = (u: Unit): number => (u.vision.on ? STEEP : PLAIN)
const rim = (y: number, r = EDGE): number => MIDDLE - Math.sqrt(Math.max(0, r * r - (y - MIDDLE) ** 2)) // the glass's left edge at a height
// unusual is an attitude in which all but what is needed to recover goes from the page (65).
export const unusual = (x: At): boolean => { const f = x.s.flight; return attitude(x.u) && (f.pitch > 30 * D || f.pitch < -20 * D || Math.abs(f.roll) > 65 * D) }

// field is one value of the Misc. Field (270).
export function field(x: At, name: string): Figure | null {
  const { s, u } = x, f = s.flight, kelvin = f.outside + 273.15, mach = f.true / (20.0468 * Math.sqrt(kelvin)), air = !u.failed.air
  switch (name) {
    case 'TAS': return speed(air && airspeed(u, s) !== null ? f.true : air ? 0 : null, u.units)
    case 'GS': return speed(located(u) ? f.speed : null, u.units)
    case 'OAT': return temperature(air ? f.outside : null, u.units)
    case 'TAT': return temperature(air ? kelvin * (1 + 0.2 * mach * mach) - 273.15 : null, u.units)
    case 'ISA': { const off = f.outside - (15 - f.pressure * 0.0065); return !air ? { text: '___', unit: '°C' } : { text: `${off > 0 ? '+' : ''}${Math.round(u.units.temperature === 'celsius' ? off : off * 1.8)}`, unit: u.units.temperature === 'celsius' ? '°C' : '°F' } }
    case 'G Meter': return { text: decimals(f.load, 1), unit: '' }
    case 'Wind': return wind(located(u) && air && headed(u) && f.wind.speed > 0.5 ? f.wind.speed : located(u) && air ? 0 : null, u.units)
  }
  return null
}
const SHORT: Record<string, string> = { 'G Meter': 'G' }
// breeze is the wind in one of three ways: its two parts, an arrow with its strength, or an arrow with where it comes from (272).
function breeze(c: Context, x: At, across: number, y: number): void {
  const { s, u } = x, f = s.flight, blown = f.wind.from + Math.PI - nose(u, s), arrow = (at: number, down: number, turn: number, size: number) => {
    c.save()
    c.translate(at, down)
    c.rotate(turn)
    line(c, [[0, size], [0, -size * 0.3]], INK.white, 2.4)
    shape(c, [[0, -size], [size * 0.5, -size * 0.1], [-size * 0.5, -size * 0.1]], INK.white)
    c.restore()
  }
  if (f.wind.speed < 0.5 || !located(u) || u.failed.air) { write(c, f.wind.speed < 0.5 ? 'CALM' : '___', across, y, 13, INK.white, 'center'); return }
  if (u.wind === 1) {
    const head = -Math.cos(blown) * f.wind.speed, side = Math.sin(blown) * f.wind.speed
    arrow(across - 9, y - 9, head >= 0 ? Math.PI : 0, 7)
    write(c, wind(Math.abs(head), u.units).text, across + 1, y - 9, 16, INK.white)
    arrow(across - 9, y + 9, side >= 0 ? Math.PI / 2 : -Math.PI / 2, 7)
    write(c, wind(Math.abs(side), u.units).text, across + 1, y + 9, 16, INK.white)
    return
  }
  if (u.wind === 2) { arrow(across, y - 9, blown, 9); write(c, wind(f.wind.speed, u.units).text, across, y + 10, 16, INK.white, 'center'); return }
  put(c, written(u, s, f.wind.from), across, y - 9, 14, INK.white, 'center')
  put(c, wind(f.wind.speed, u.units), across, y + 9, 14, INK.white, 'center')
}

// ---- the horizon ----

function horizon(c: Context, x: At): void {
  const { s, u } = x, f = s.flight, scale = pitched(u), pitch = f.pitch / D
  c.save()
  c.translate(MIDDLE, MIDDLE)
  c.rotate(-f.roll)
  const seen = u.vision.on && vision(c, x, scale)
  const y = clamp(pitch * scale, -178, 152) // some of each is always left in sight (65)
  if (!seen) {
    c.fillStyle = fall(c, y - 260, 260, TONE.sky, TONE.haze)
    c.fillRect(-420, -420, 840, 420 + y)
    c.fillStyle = fall(c, y, 230, TONE.soil, TONE.earth)
    c.fillRect(-420, y, 840, 420 - y)
  }
  if (Math.abs(pitch * scale) < 260) line(c, [[-420, pitch * scale], [420, pitch * scale]], INK.white, seen ? 1.4 : 2.4)
  c.restore()
}
function ladder(c: Context, x: At): void {
  const { s, u } = x, f = s.flight, scale = pitched(u), pitch = f.pitch / D
  c.save()
  c.beginPath()
  c.rect(108, 84, 264, 272)
  c.clip()
  c.translate(MIDDLE, MIDDLE)
  c.rotate(-f.roll)
  for (let n = -90; n <= 90; n += 2.5) {
    const y = (pitch - n) * scale
    if (n === 0 || Math.abs(y) > 175 || (Math.abs(n) > 20 && n % 5)) continue
    const half = n % 10 === 0 ? 37 : n % 5 === 0 ? 24 : 15
    line(c, [[-half, y], [half, y]], INK.white, n % 5 === 0 ? 2.2 : 1.8)
    if (n % 10 && (scale === PLAIN || n % 5)) continue
    for (const side of [-1, 1]) write(c, String(Math.abs(n)), side * (half + 9), y, 21, INK.white, side < 0 ? 'right' : 'left')
  }
  // the chevrons point back to the horizon (65)
  for (const n of [45, 56, 67, 78]) if (pitch > 28) chevron(c, (pitch - n) * scale, scale, 1)
  for (const n of [-25, -36, -47, -58, -69, -80]) if (pitch < -12) chevron(c, (pitch - n) * scale, scale, -1)
  c.restore()
}
const chevron = (c: Context, y: number, scale: number, way: 1 | -1): void => {
  const h = 4.6 * scale * way
  shape(c, [[-36, y - h], [-16, y - h], [0, y + h * 0.5], [16, y - h], [36, y - h], [10, y + h], [-10, y + h]], TONE.red, '#7c0a0a', 1)
}
// rolls is the bank scale, which leans with the horizon, over the pointer and the slip bar, which do not.
function rolls(c: Context, x: At): void {
  const { s, u } = x, f = s.flight
  c.save()
  c.translate(MIDDLE, MIDDLE)
  c.save()
  c.rotate(-f.roll)
  for (const n of [10, 20, 30, 60]) for (const side of [-1, 1]) { const a = n * side * D; line(c, [[(n > 20 ? 222 : 205) * Math.sin(a), -(n > 20 ? 222 : 205) * Math.cos(a)], [191 * Math.sin(a), -191 * Math.cos(a)]], INK.white, n > 20 ? 2.6 : 2) }
  for (const side of [-45, 45]) { c.save(); c.rotate(side * D); shape(c, [[0, -197], [7, -211], [-7, -211]], null, INK.white, 1.6); c.restore() }
  shape(c, [[0, -194], [15, -223], [-15, -223]], INK.white)
  // where a turn of three degrees a second needs the bank (35)
  if (airspeed(u, s) !== null && !unusual(x)) for (const side of [-1, 1]) {
    c.save()
    c.rotate(side * Math.atan((f.true * 3 * D) / 9.80665))
    line(c, [[0, -205], [0, -219]], INK.white, 3)
    line(c, [[-14, -210], [14, -210]], INK.white, 3)
    line(c, [[-5, -219], [5, -219]], INK.white, 2.4)
    c.restore()
  }
  c.restore()
  shape(c, [[0, -194], [14, -175], [-14, -175]], INK.white, INK.black, 0.8)
  const slip = clamp(Math.atan(f.slip) / (7 * D), -1, 1) * 28
  shape(c, [[slip - 14, -170], [slip + 14, -170], [slip + 17, -164], [slip - 17, -164]], INK.white, INK.black, 0.8)
  c.restore()
}
function symbol(c: Context, u: Unit): void {
  const bright = '#ffe81f', shade = '#b8960a'
  if (u.symbol === 'Standard') {
    for (const side of [-1, 1]) shape(c, [[MIDDLE + side * 126, 237], [MIDDLE + side * 53, 237], [MIDDLE + side * 53, 261], [MIDDLE + side * 59, 261], [MIDDLE + side * 59, 243], [MIDDLE + side * 126, 243]], bright, INK.black, 1.2)
    c.beginPath()
    c.arc(MIDDLE, 240, 5.5, 0, 7)
    c.fillStyle = bright
    c.fill()
    c.strokeStyle = INK.black
    c.lineWidth = 1.2
    c.stroke()
    return
  }
  for (const side of [-1, 1]) {
    shape(c, [[MIDDLE, 240], [MIDDLE + side * 92, 282], [MIDDLE + side * 70, 282]], bright, INK.black, 1.2)
    shape(c, [[MIDDLE, 240], [MIDDLE + side * 70, 282], [MIDDLE + side * 60, 282]], shade, INK.black, 0.8)
    shape(c, [[MIDDLE + side * 123, 234], [MIDDLE + side * 92, 234], [MIDDLE + side * 85, 240], [MIDDLE + side * 92, 246], [MIDDLE + side * 123, 246]], bright, INK.black, 1.2)
  }
}

// ---- the tapes ----

// strip is a tape's dark ground: between the edge of the glass and a circle inside it.
function strip(c: Context, side: 1 | -1): void {
  const half = Math.asin(98.5 / 165), across = (n: number) => MIDDLE + side * n
  c.beginPath()
  c.moveTo(across(250), 110)
  c.lineTo(across(133), 110)
  c.lineTo(across(133), 141)
  if (side < 0) c.arc(MIDDLE, MIDDLE, 165, Math.PI + half, Math.PI - half, true)
  else c.arc(MIDDLE, MIDDLE, 165, -half, half)
  c.lineTo(across(133), 348)
  c.lineTo(across(250), 348)
  c.closePath()
  c.fillStyle = TONE.mist
  c.fill()
}
// edged follows the edge of the glass between two heights.
function edged(c: Context, side: 1 | -1, from: number, to: number, r: number, colour: string, thick: number): void {
  const a = Math.asin(clamp((clamp(from, 110, 348) - MIDDLE) / r, -1, 1)), b = Math.asin(clamp((clamp(to, 110, 348) - MIDDLE) / r, -1, 1))
  if (Math.abs(a - b) < 0.004) return
  c.beginPath()
  if (side > 0) c.arc(MIDDLE, MIDDLE, r, Math.min(a, b), Math.max(a, b))
  else c.arc(MIDDLE, MIDDLE, r, Math.PI - Math.max(a, b), Math.PI - Math.min(a, b))
  c.strokeStyle = colour
  c.lineWidth = thick
  c.stroke()
}
const window = (c: Context, points: readonly (readonly [number, number])[], red = false): void => shape(c, points, red ? TONE.red : INK.black, '#c9ced3', 1.6)
const STRIP = { green: '#14a33c', yellow: '#ffe800', red: '#e8201c', white: '#ffffff' } as const

function speeds(c: Context, x: At): void {
  const { s, u } = x, f = s.flight, knots = airspeed(u, s) === null ? 0 : f.airspeed / KNOT, at = (n: number) => MIDDLE - (n - Math.max(knots, 0)) * FAST, never = s.profile.tape.never(f.pressure, f.outside)
  strip(c, -1)
  within(c, 0, 110, 116, 238, () => {
    for (const m of s.profile.tape.marks(f.pressure, f.outside)) edged(c, -1, at(m.to), at(Math.max(m.from, s.profile.tape.least)), BAND - 4, STRIP[m.colour], 11)
    edged(c, -1, at(never + 200), at(never), BAND - 4, STRIP.red, 11)
    for (let n = Math.max(20, Math.ceil((knots - 40) / 5) * 5); n <= knots + 45; n += 5) {
      const y = at(n), left = rim(y, EDGE - 5)
      line(c, [[left, y], [left + (n % 10 ? 13 : 22), y]], INK.white, n % 10 ? 1.8 : 2.4)
      if (n % 20 === 0 && n >= s.profile.tape.least) write(c, String(n), Math.min(110, left + 66), y, 25, INK.white, 'right')
    }
    // the reference speeds the pilot has not turned off (37)
    const marks = new Map<number, string>() // those at one speed share a flag
    for (const v of s.profile.speeds) if (!u.speeds.off.includes(v.label)) { const n = u.speeds.set[v.label] ?? v.speed; marks.set(n, marks.has(n) ? `${marks.get(n)} ${v.label}` : v.label) }
    for (const [n, label] of marks) {
      const y = at(n)
      if (y < 104 || y > 354) continue
      const left = rim(y, EDGE - 6), wide = 12 + width(c, label, 15, 600)
      shape(c, [[left, y], [left + 8, y - 8], [left + wide, y - 8], [left + wide, y + 8], [left + 8, y + 8]], INK.black, INK.white, 1.2)
      write(c, label, left + 9, y, 15, TONE.value, 'left', 600)
    }
  })
  if (airspeed(u, s) !== null) edged(c, -1, MIDDLE, at(knots + (f.quickening * 6) / KNOT), EDGE - 10, TONE.magenta, 4) // where it will be in six seconds (36)
  const over = airspeed(u, s) !== null && knots > never, soon = !over && airspeed(u, s) !== null && knots + (f.quickening * 6) / KNOT > never
  window(c, [[4, 240], [20, 222], [84, 222], [84, 198], [116, 198], [116, 285], [84, 285], [84, 258], [20, 258]], over)
  if (airspeed(u, s) === null) line(c, [[48, 241], [106, 241]], INK.white, 3)
  else counter(c, knots, 111, 240, 34, 1, soon ? TONE.yellow : INK.white, 84)
}
// rolling is the altitude as its window shows it: thousands large, hundreds smaller, and the last two figures on a drum of twenties.
function rolling(c: Context, value: number, colour: string): void {
  const v = Math.abs(value), step = 20, at = v / step, whole = Math.floor(at)
  within(c, 429, 200, 34, 84, () => {
    for (let k = -2; k <= 2; k++) if (whole + k >= 0) write(c, String(((whole + k) * step) % 100).padStart(2, '0'), 461, MIDDLE + (at - whole - k) * 27 * (value < 0 ? -1 : 1), 25, colour, 'right', 500)
  })
  const carry = clamp((v % 100) / step - 4, 0, 1), hundred = Math.floor(v / 100)
  within(c, 371, 224, 58, 33, () => {
    const digit = hundred % 10, first = hundred === 0
    if (!first || carry > 0) for (const [d, y] of [[digit, carry], [(digit + 1) % 10, carry - 1]] as const) if (!(d === digit && first)) write(c, String(d), 429, MIDDLE + y * 28 * (value < 0 ? -1 : 1), 26, colour, 'right')
    const turn = digit === 9 ? carry : 0, thousand = Math.floor(hundred / 10)
    if (thousand > 0 || turn > 0) for (const [d, y] of [[thousand, turn], [thousand + 1, turn - 1]] as const) if (d > 0 && Math.abs(y) < 1) write(c, String(d), 413, MIDDLE + y * 33 * (value < 0 ? -1 : 1), 33, colour, 'right')
    if (value < 0 && Math.round(v) > 0) write(c, '−', thousand > 0 ? 392 : hundred > 0 ? 412 : 428, MIDDLE, 28, colour, 'right')
  })
}
function heights(c: Context, x: At): void {
  const { s, u } = x, f = s.flight, metres = u.units.altitude === 'metres', size = metres ? 1 : FOOT, value = (u.failed.air ? f.place.altitude : u.altitude) / size, dots = metres ? TALL / 0.3048 : TALL
  const at = (n: number) => MIDDLE - (n - value) * dots, right = (y: number) => 2 * MIDDLE - rim(y, EDGE), colour = u.failed.air ? TONE.magenta : INK.white, apart = metres ? 20 : 50
  strip(c, 1)
  within(c, 366, 110, 114, 238, () => {
    // the ground, by the radar altimeter (284)
    const under = radar(u, s)
    if (under !== null) { const y = at(value - under / size); if (y < 348) { c.fillStyle = '#7a4a1c'; c.fillRect(366, y, 114, 348 - y); line(c, [[366, y], [480, y]], '#d9a066', 2) } }
    for (let n = Math.ceil((value - 130 / dots) / apart) * apart; n <= value + 130 / dots; n += apart) {
      const y = at(n), edge = right(y), whole = n % (apart * 2) === 0
      line(c, [[edge, y], [edge - (whole ? 24 : 13), y]], INK.white, whole ? 2.4 : 1.8)
      if (n % (apart * 4)) continue
      const v = Math.abs(Math.round(n)), thousand = Math.floor(v / 1000), hundred = metres ? String(v % 1000).padStart(3, '0') : String((v % 1000) / 100), end = Math.max(368 + (metres ? 40 : 24), edge - 32), small = metres ? 15 : 19
      write(c, metres && !thousand ? String(v) : hundred, end, y + (thousand ? 2 : 0), small, colour, 'right')
      if (thousand) write(c, String(thousand), end - (metres ? 30 : 11), y, 25, colour, 'right')
      if (n < 0) write(c, '−', end - (thousand ? 28 : metres ? 26 : 12), y, 18, colour, 'right')
    }
    const chosen = s.bugs.altitude
    if (chosen !== null) { const y = clamp(at(chosen / size), 122, 336); c.save(); c.translate(right(y) - 1, y); c.rotate(-Math.PI / 2); bug(c, 0, 13); c.restore() }
    // the minimum is cyan far off, white within a hundred feet and yellow once reached (61)
    const m = s.minimum
    if (m.kind !== 'off') {
      const height = m.kind === 'altitude' ? u.altitude - m.altitude : f.height === null ? Infinity : f.height - m.altitude, y = clamp(at(m.kind === 'altitude' ? m.altitude / size : height === Infinity ? -1e6 : value - height / size), 120, 338), edge = right(y)
      const ink = height <= 0 && !f.grounded ? TONE.yellow : height < 100 * FOOT ? INK.white : TONE.value
      line(c, [[edge - 2, y - 14], [edge - 2, y - 7], [edge - 14, y], [edge - 2, y + 7], [edge - 2, y + 14]], ink, 3.4)
    }
  })
  edged(c, 1, MIDDLE, at(value + (f.climb * 6) / size), EDGE - 3, TONE.magenta, 4)
  window(c, [[476, 240], [463, 255], [463, 285], [428, 285], [428, 258], [370, 258], [370, 222], [428, 222], [428, 198], [463, 198], [463, 225]])
  rolling(c, value, colour)
  if (u.failed.air) write(c, 'GSL', 398, 212, 17, TONE.magenta, 'center', 600)
  if (u.overlay) { box(c, 366, 172, 78, 24, 3, INK.black, '#c9ced3', 1.2); put(c, high(u.failed.air ? f.place.altitude : u.altitude, { ...u.units, altitude: metres ? 'feet' : 'metres' }), 440, 184, 20, INK.white, 'right') } // in the other unit (44)
  // the climb in thousands of feet a minute
  const climb = metres ? f.climb : f.climb / MINUTE / 1000, text = decimals(Math.abs(climb), 1)
  box(c, 370, 263, 56, 29, 3, fall(c, 263, 29, '#5b636a', '#33393e'), '#c9ced3', 1.4)
  if (Number(text) === 0) { write(c, 'V', 379, 272, 12, INK.white, 'center'); write(c, 'S', 379, 284, 12, INK.white, 'center') } else write(c, climb > 0 ? '↑' : '↓', 379, 277, 22, INK.white, 'center')
  write(c, u.failed.air ? '_._' : text, 422, 278, text.length > 3 ? 19 : 23, INK.white, 'right')
}

// ---- the foot of the page ----

// tape is the heading along the foot, 2.72 dots a degree (39).
function tape(c: Context, x: At): void {
  const { s, u } = x, known = headed(u), up = card(u, s, nose(u, s)) / D, scale = 2.72, off = (bearing: number) => ((((bearing - up) % 360) + 540) % 360) - 180
  c.fillStyle = 'rgba(0, 0, 0, 0.5)'
  c.fillRect(0, 383, 480, 51)
  within(c, 0, 383, 480, 51, () => {
    for (let n = Math.ceil((up - 72) / 5) * 5; n <= up + 72; n += 5) {
      const at = MIDDLE + (n - up) * scale
      line(c, [[at, 384], [at, n % 10 ? 394 : 405]], INK.white, n % 10 ? 1.8 : 2.4)
      if (n % 30 === 0) write(c, cardinal(n), at, 422, 23, INK.white, 'center')
    }
    const marked = clamp(off(card(u, s, s.bugs.heading, true) / D) * scale, -150, 150), along = off(card(u, s, s.flight.track) / D) * scale
    c.save(); c.translate(MIDDLE + marked, 384); bug(c, 0, 13); c.restore()
    if (located(u) && s.flight.speed > 2 && Math.abs(along) < 200) { c.save(); c.translate(MIDDLE + along, 394); diamond(c, 0); c.restore() }
  })
  shape(c, [[MIDDLE, 386], [MIDDLE + 7, 397], [MIDDLE - 7, 397]], INK.white, INK.black, 0.8)
  if (!known && !located(u)) return
  box(c, MIDDLE - (known ? 34 : 53), 398, known ? 68 : 106, 35, 5, INK.black, INK.white, 2)
  if (!known) write(c, 'TRK', MIDDLE - 48, 417, 20, INK.white)
  put(c, written(u, s, nose(u, s)), known ? MIDDLE : MIDDLE + 20, 416, 28, known ? INK.white : TONE.magenta, 'center', 600)
}
// across is the needle laid flat over the foot of a page: its source, its scale and how far off (47).
export function across(c: Context, x: At, y: number, ground = 'rgba(0, 0, 0, 0.72)'): void {
  const { s, u } = x, n = deviation(u, s), colour = tone(u.source), r = u.source === 'gps' && located(u) ? s.navigator : null
  c.fillStyle = ground
  c.fillRect(52, y - 12, 378, 26)
  write(c, titled(s, u.source), 100, y + 1, 23, colour, 'center')
  for (const side of [-1, 1]) { line(c, [[MIDDLE + side * 88, y - 11], [MIDDLE + side * 88, y + 12]], INK.white, 2); for (const k of [36, 72]) { c.beginPath(); c.arc(MIDDLE + side * k, y, 6, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 2; c.stroke() } }
  line(c, [[MIDDLE, y - 11], [MIDDLE, y + 12]], INK.white, 2)
  if (n.across !== null) {
    const at = clamp(-n.across, -1.1, 1.1) * 80
    shape(c, n.from ? [[MIDDLE + at - 9, y - 8], [MIDDLE + at + 9, y - 8], [MIDDLE + at, y + 10]] : [[MIDDLE + at - 9, y + 9], [MIDDLE + at + 9, y + 9], [MIDDLE + at, y - 9]], colour, INK.black, 1)
  }
  const words = r?.observed != null ? 'OBS' : r?.suspended ? 'SUSP' : n.phase === 'VOR' || n.phase === 'LOC' ? '' : n.phase
  if (words) write(c, words, 380, y + 1, 21, colour, 'center')
}
// glide is the way down beside the altitude (51): a green diamond for a glideslope, magenta for the navigator's own.
export function glide(c: Context, x: At, left: number, middle: number, ground = 'rgba(0, 0, 0, 0.6)'): void {
  const p = path(x.u, x.s)
  if (!p) {
    if (x.u.source !== 'gps' && x.s.heard[x.u.source]?.kind === 'LOC') { box(c, left - 15, middle - 24, 32, 48, 3, INK.black, TONE.yellow, 1); write(c, 'NO', left + 1, middle - 10, 18, TONE.yellow, 'center'); write(c, 'GS', left + 1, middle + 11, 18, TONE.yellow, 'center') }
    return
  }
  box(c, left - 13, middle - 100, 26, 200, 2, ground, ground === INK.black ? '#9aa4ac' : null, 1.2)
  write(c, p.kind[0], left, middle - 89, 16, p.kind === 'GS' ? TONE.green : TONE.magenta, 'center', 600)
  for (const k of [-72, -36, 36, 72]) { c.beginPath(); c.arc(left, middle + k, 5.5, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 2; c.stroke() }
  line(c, [[left - 11, middle], [left + 11, middle]], INK.white, 2)
  const y = middle + clamp(p.deviation, -1.15, 1.15) * 72
  shape(c, [[left, y - 10], [left + 9, y], [left, y + 10], [left - 9, y]], p.kind === 'GS' ? TONE.green : TONE.magenta, INK.black, 1)
}
function failure(c: Context, x: number, y: number, w: number, h: number, words: string, size: number): void {
  within(c, x, y, w, h, () => {
    c.fillStyle = 'rgba(120, 16, 14, 0.92)'
    c.fillRect(x, y, w, h)
    line(c, [[x, y], [x + w, y + h]], TONE.red, 3)
    line(c, [[x + w, y], [x, y + h]], TONE.red, 3)
    words.split('\n').forEach((t, i, all) => write(c, t, x + w / 2, y + h / 2 + (i - (all.length - 1) / 2) * size * 1.1 - h * 0.05, size, INK.white, 'center', 500))
  })
}

// raised is how far the needle's strip lifts what stands over the foot (39).
const raised = (u: Unit): number => (u.deviations ? 27 : 0)
// paint is the page as it stands, under its keys.
export function paint(c: Context, x: At): void {
  const { s, u } = x, f = s.flight, odd = unusual(x), foot = u.fitted.heading ? 383 : 434
  if (attitude(u)) { horizon(c, x); ladder(c, x); rolls(c, x); symbol(c, u) } else {
    c.fillStyle = '#23292c'
    c.fillRect(0, 0, 480, 480)
    if (u.failed.attitude) failure(c, 118, 110, 246, 262, 'ATTITUDE\nFAIL', 32)
    else { write(c, 'AHRS ALIGN', MIDDLE, 210, 27, INK.white, 'center', 600); write(c, 'KEEP WINGS LEVEL', MIDDLE, 244, 22, INK.white, 'center', 600) }
  }
  if (u.failed.air) failure(c, 0, 110, 108, 238, 'AIRSPD\nFAIL', 25); else speeds(c, x)
  if (u.failed.air && u.failed.position) failure(c, 372, 110, 108, 238, 'ALT\nFAIL', 25); else heights(c, x)
  if (u.fitted.heading && !odd) { if (u.failed.heading && !located(u)) failure(c, 0, 383, 480, 51, 'HDG\nFAIL', 22); else tape(c, x) }
  if (odd) return
  if (u.deviations) { across(c, x, foot - 15); glide(c, x, 352, 232) }
  if (unread(s, 'navigator')) { box(c, 56, foot - 48, 38, 19, 2, INK.white, INK.black, 1); write(c, 'MSG', 75, foot - 38, 15, INK.black, 'center', 700) } // the navigator has something to say (58)
  const name = u.field.ADI
  if (name && u.fitted.field) {
    const left = u.fitted.heading ? (raised(u) ? 106 : 128) : 118, top = 345 - raised(u)
    box(c, left, top, name === 'Wind' ? 46 : 38, 39, 4, 'rgba(5, 8, 10, 0.88)', '#4c555c', 1)
    if (name === 'Wind') breeze(c, x, left + 23, top + 19)
    else { const v = field(x, name); write(c, SHORT[name] ?? name, left + 19, top + 10, 14, INK.white, 'center'); write(c, v?.text ?? '', left + 19, top + 27, 18, INK.white, 'center') }
  }
  const beside = u.deviations && path(u, s) ? 28 : 0 // clear of the way down's scale
  if (s.minimum.kind !== 'off') { box(c, 306 - beside, 262, 58, 34, 3, 'rgba(5, 8, 10, 0.75)'); write(c, s.minimum.kind === 'altitude' ? 'BARO MIN' : 'RA MIN', 335 - beside, 271, 11, TONE.value, 'center'); put(c, high(s.minimum.altitude, u.units), 335 - beside, 285, 16, TONE.value, 'center') }
  if (s.minimum.stage === 'called' && !f.grounded && Math.floor(s.time * 2) % 4) { box(c, 176, 118, 128, 26, 3, INK.black, TONE.yellow, 1.4); write(c, 'MINIMUMS', MIDDLE, 131, 20, TONE.yellow, 'center', 600) }
  const under = radar(u, s)
  if (under !== null && s.minimum.kind === 'height') { box(c, 296 - beside, 300, 68, 34, 3, 'rgba(5, 8, 10, 0.75)', '#4c555c', 1); write(c, 'RA', 306 - beside, 317, 13, INK.white, 'center'); put(c, high(under, u.units), 360 - beside, 317, 17, TONE.green, 'right') }
}
export const barometer = (u: Unit): Figure | string => (u.failed.air ? { text: '', unit: '' } : u.baro.standard ? 'STD' : pressure(u.baro.pressure, u.units))
// keys are the page's: the fields the small knob sets, by touch (43).
export function keys(x: At, set: (focus: 'baro' | 'heading' | 'altitude') => void, standard: () => void): Widget[] {
  const { s, u } = x, on = focused(u), out: Widget[] = []
  if (unusual(x)) return out
  if (!u.failed.air) out.push(press('baro', raised(u) ? 352 : 334, 351 - raised(u), 108, 32, { value: barometer(u), size: 23, chosen: u.sheets.length === 0 && on === 'baro' && s.time - u.used < 5, tint: on === 'baro' && s.time - u.used < 5 ? '#c9fbff' : TONE.value, curved: false }, () => set('baro'), { hold: standard }))
  if (u.fitted.heading) out.push(press('heading', 26, 351 - raised(u), raised(u) ? 78 : 99, 32, { value: written(u, s, s.bugs.heading, true), size: 23, chosen: on === 'heading' }, () => set('heading')))
  if (u.fitted.altitude) {
    const a = s.bugs.altitude, off = a === null ? Infinity : Math.abs(a - u.altitude), flash = a !== null && !s.flight.grounded && off < 1000 * FOOT && off > 200 * FOOT, ink = flash ? INK.white : TONE.value // (60)
    out.push(press('altitude', 340, 82, 112, 31, { value: a === null ? '----' : { text: String(Math.round(u.units.altitude === 'feet' ? a / FOOT : a)), unit: '' }, size: 23, chosen: on === 'altitude', tint: ink }, () => set('altitude')))
  }
  return out
}
