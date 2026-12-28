// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Perspective Touch+'s flight display: attitude, airspeed, altitude,
// vertical speed, the horizontal situation and what stands round them. Places
// are the dots of the pilot's guide's own capture of the full screen, 764 by
// 478 (190-02955-03 Rev A, page 88); scales, colours and what appears when are
// its section 2. Pure: it draws one Face and keeps nothing.

import { signed, turned } from '../garmin/path'
import { type Context } from '../garmin/map'
import { type Director, type Vertical } from './director'
import { type Flight, type Profile } from './flight'
import { bearing, box, clamp, clock, counter, D, decimals, fahrenheit, fall, far, figure, FOOT, INCH, INK, KNOT, line, MILE, MINUTE, shape, softkeys, width, within, write, type Key } from './paint'

export const WIDE = 764
export const HIGH = 477.5
export const NARROW = 466 // its width beside a pane
const SHIFT = 167 // how far left its instruments stand then

// Course is what the needle shows. Directions are magnetic.
export interface Course {
  source: 'GPS' | 'VOR1' | 'VOR2' | 'LOC1' | 'LOC2'
  course: number
  across: number | null // m right of it, null without a signal
  scale: number // m, or for a radio the share of full scale against which across is measured
  label: string // "RNP 1.00", "LNAV", "LPV"
  from: boolean
  held: 'OBS' | 'SUSP' | null
}
export interface Pointer { source: string; name: string; distance: number | null; direction: number | null }
export interface Alert { words: string; level: 'warning' | 'caution' | 'advisory'; fresh: boolean }
export interface Face {
  flight: Flight
  profile: Profile
  variation: number // east positive
  altitude: number // as the altimeter reads
  setting: { pressure: number; standard: boolean; hectopascals: boolean; preview: number | null }
  chosen: { heading: number; altitude: number | null; near: number } // heading magnetic; near: s since the altitude chosen was come to
  asked: { heading: number; course: number } // s since each was last changed
  director: Director
  trim: 'PTRM' | '↑ELE' | '↓ELE' | null // the pitch trim out of work, or the servo long holding the elevator up or down for it
  armed: readonly Vertical[]
  course: Course | null
  glide: { kind: 'GS' | 'GP'; deviation: number | null } | null // full scale 1, above the path positive
  descent: { deviation: number; climb: number; altitude: number } | null // m above the path, the climb rate it takes, and the altitude it comes to
  to: { name: string; direct: boolean; distance: number; time: number | null } | null
  pointers: readonly [Pointer | null, Pointer | null]
  minimums: { altitude: number; kind: 'BARO' | 'TEMP' } | null
  bugs: ReadonlySet<string>
  settings: { wind: 0 | 1 | 2 | 3; attack: 'on' | 'off' | 'automatic'; rose: 'dial' | 'map'; celsius: boolean; metric: boolean }
  attack: number // the angle of attack as its dial shows it, 1 at the stall
  marker: 'O' | 'M' | 'I' | null
  radio: { name: string; frequency: string; receiving: boolean; mode: string; code: string }
  timer: number
  messages: 'new' | 'some' | null
  alerts: readonly Alert[]
  cries: readonly { words: string; level: 'warning' | 'caution' | 'advisory'; since: number }[] // "TRAFFIC", "TERRAIN", "PULL UP"
  unsettled?: { words: string; level: 'warning' | 'caution' } | null // what is wrong with the approach
  surface?: { call: { words: string; level: 'warning' | 'caution' } | null; box: readonly string[] } // the runway it is on or coming to, and what is wrong with it
  notes: readonly string[] // what the plan is about to do, under the fix flown to: "TOD within 1 minute"
  keys: readonly (Key | null)[]
  time: number // s, for what flashes
  narrow?: boolean // it stands beside a pane
  inset?: (c: Context, x: number, y: number, radius: number, up: number) => void // the map inside the rose
  behind?: (c: Context) => void // synthetic vision, in place of the plain sky and ground
}

const MIDDLE = 382, LEVEL = 163 // the aircraft symbol
const PITCH = 4.8 // dots a degree
const ROSE = { x: 382, y: 344, r: 85 }
const flash = (time: number, rate = 1) => (time * rate) % 1 < 0.5

export function draw(c: Context, f: Face): void {
  const wide = f.narrow ? NARROW : WIDE, moved = (g: () => void) => { c.save(); if (f.narrow) c.translate(-SHIFT, 0); g(); c.restore() }
  within(c, 0, 0, wide, HIGH, () => {
    c.lineJoin = 'round'
    c.lineCap = 'butt'
    c.fillStyle = INK.black
    c.fillRect(0, 0, wide, HIGH)
    within(c, 0, 0, wide, 414, () => moved(() => attitude(c, f)))
    moved(() => {
      airspeed(c, f)
      altimeter(c, f)
      vertical(c, f)
    })
    foot(c, f)
    moved(() => {
      situation(c, f) // its rose stands in front of the strip at the foot
      status(c, f)
    })
    corner(c, f)
    moved(() => { beside(c, f); surface(c, f) })
    crew(c, f)
    softkeys(c, f.keys, 0, 446, WIDE, HIGH - 446, f.narrow ? 7 : 12)
  })
}

// ---- attitude ----

function attitude(c: Context, f: Face): void {
  const pitch = f.flight.pitch / D, roll = f.flight.roll
  c.save()
  c.translate(MIDDLE, LEVEL)
  if (f.behind) {
    c.save()
    c.translate(-MIDDLE, -LEVEL)
    f.behind(c)
    c.restore()
    c.rotate(-roll)
    c.translate(0, pitch * PITCH)
  } else {
    c.rotate(-roll)
    // past the top of the display a strip of the lost half stays, to show which way is level
    const at = clamp(pitch * PITCH, -LEVEL + 22, 414 - LEVEL - 22)
    c.translate(0, at)
    const sky = c.createLinearGradient(0, -190, 0, 0)
    sky.addColorStop(0, '#0055b0'); sky.addColorStop(0.55, '#2b74cf'); sky.addColorStop(1, '#8fa9e0')
    c.fillStyle = sky
    c.fillRect(-900, -1400, 1800, 1400)
    const ground = c.createLinearGradient(0, 0, 0, 130)
    ground.addColorStop(0, '#ab5322'); ground.addColorStop(1, '#613c1b')
    c.fillStyle = ground
    c.fillRect(-900, 0, 1800, 1400)
    c.translate(0, pitch * PITCH - at)
  }
  line(c, [[-900, 0], [900, 0]], INK.white, 1.1)
  c.restore()

  // the pitch marks, inside the roll arc
  c.save()
  c.beginPath()
  c.rect(MIDDLE - 80, LEVEL - 86, 160, 146)
  c.clip()
  c.translate(MIDDLE, LEVEL)
  c.rotate(-roll)
  c.translate(0, pitch * PITCH)
  for (let k = -36; k <= 36; k++) {
    const deg = k * 2.5
    if (k === 0 || Math.abs(deg - pitch) > 24) continue
    const ten = k % 4 === 0, five = k % 2 === 0
    if (!ten && Math.abs(deg) > 20) continue
    const half = ten ? 31 : five ? 15.5 : 7.5, y = -deg * PITCH
    line(c, [[-half, y], [half, y]], INK.white, 1.1)
    if (ten) {
      write(c, String(Math.abs(deg)), -half - 3, y, 9, INK.white, 'right')
      write(c, String(Math.abs(deg)), half + 3, y, 9, INK.white, 'left')
    }
  }
  // steep attitudes are pointed out of by red chevrons
  for (const [deg, way] of [[50, 1], [70, 1], [-30, -1], [-50, -1], [-70, -1]] as const) {
    const y = -deg * PITCH
    shape(c, [[-22, y - 14 * way], [0, y + 14 * way], [22, y - 14 * way], [22, y - 26 * way], [0, y + 2 * way], [-22, y - 26 * way]], INK.red)
  }
  c.restore()

  // the roll scale, fixed to the sky, and the pointer fixed to the aircraft
  const r = 113
  c.save()
  c.translate(MIDDLE, LEVEL)
  c.rotate(-roll)
  c.strokeStyle = INK.white
  c.lineWidth = 1.3
  c.beginPath()
  c.arc(0, 0, r, -Math.PI / 2 - 60 * D, -Math.PI / 2 + 60 * D)
  c.stroke()
  for (const a of [10, 20, 30, 45, 60]) for (const s of [-1, 1]) {
    const w = -Math.PI / 2 + s * a * D, out = a === 30 || a === 60 ? 14 : 8
    line(c, [[r * Math.cos(w), r * Math.sin(w)], [(r + out) * Math.cos(w), (r + out) * Math.sin(w)]], INK.white, 1.3)
  }
  shape(c, [[0, -r], [-6, -r - 11], [6, -r - 11]], INK.white)
  c.restore()
  const slip = clamp(f.flight.slip / 0.12, -1.6, 1.6) * 13
  shape(c, [[MIDDLE, LEVEL - r + 1], [MIDDLE - 6, LEVEL - r + 11], [MIDDLE + 6, LEVEL - r + 11]], INK.white)
  shape(c, [[MIDDLE - 7 + slip, LEVEL - r + 13], [MIDDLE + 7 + slip, LEVEL - r + 13], [MIDDLE + 8.5 + slip, LEVEL - r + 16.5], [MIDDLE - 8.5 + slip, LEVEL - r + 16.5]], INK.white)

  // the flight director's bars, then the aircraft over them
  const d = f.director
  if (d.on && (d.autopilot || !d.guard || d.vertical !== 'PIT')) {
    c.save()
    c.translate(MIDDLE, LEVEL)
    c.rotate(clamp(d.command.bank - roll, -45 * D, 45 * D))
    c.translate(0, clamp((pitch - d.command.pitch / D) * PITCH, -70, 95))
    for (const s of [-1, 1]) {
      shape(c, [[0, 0.5], [s * 85, 11], [s * 85, 18]], INK.magenta, INK.black, 0.6)
      shape(c, [[s * 85, 11], [s * 78, 18.6], [s * 85, 18]], '#8f3fa8', INK.black, 0.4)
    }
    c.restore()
  }
  for (const s of [-1, 1]) {
    shape(c, [[MIDDLE, LEVEL], [MIDDLE + s * 75, LEVEL + 18.5], [MIDDLE + s * 53, LEVEL + 18.5]], '#c9a800', INK.black, 0.7)
    shape(c, [[MIDDLE, LEVEL], [MIDDLE + s * 75, LEVEL + 18.5], [MIDDLE + s * 64, LEVEL + 18.5]], INK.yellow)
    shape(c, [[MIDDLE + s * 96, LEVEL], [MIDDLE + s * 99, LEVEL - 2.6], [MIDDLE + s * 123, LEVEL - 2.6], [MIDDLE + s * 123, LEVEL + 2.6], [MIDDLE + s * 99, LEVEL + 2.6]], INK.yellow, INK.black, 0.7)
  }
  if (f.marker) {
    const paint = { O: '#2f8fe0', M: INK.amber, I: INK.white }[f.marker]
    if (flash(f.time, 1.5)) { box(c, 508, 60, 13, 13, 2, paint, INK.black, 0.6); write(c, f.marker, 514.5, 66.5, 10, INK.black, 'center', 700) }
  }
  if (f.unsettled) {
    const w = width(c, f.unsettled.words, 10, 700) + 8, red = f.unsettled.level === 'warning'
    box(c, 281, 180, w, 13, 3, red ? INK.red : INK.yellow)
    write(c, f.unsettled.words, 285, 186.7, 10, red ? INK.white : INK.black, 'left', 700)
  }
  if (f.surface?.call) { // the runway's, in the middle, larger
    const { words, level } = f.surface.call, w = width(c, words, 15, 700) + 14
    box(c, MIDDLE - w / 2, 183.5, w, 20, 3, level === 'warning' ? INK.red : INK.yellow)
    write(c, words, MIDDLE, 194, 15, level === 'warning' ? INK.white : INK.black, 'center', 700)
  }
  f.cries.forEach((cry, i) => { // what the surveillance has to say, over the ground at the left
    if (f.time - cry.since < 5 && !flash(f.time)) return // new traffic flashes for five seconds
    const w = width(c, cry.words, 9, 600) + 7
    box(c, 277, 218 - i * 14, w, 12, 1.5, { warning: INK.red, caution: INK.amber, advisory: INK.white }[cry.level])
    write(c, cry.words, 280.5, 224 - i * 14, 9, cry.level === 'warning' ? INK.white : INK.black, 'left', 600)
  })
}

// ---- airspeed ----

const TAPE = { left: 188, right: 240, top: 62, foot: 265, strip: 232 }
const KNOTS = 203 / 60 // dots a knot
function airspeed(c: Context, f: Face): void {
  const { left, right, top, foot, strip } = TAPE
  const v = Math.max(f.flight.airspeed / KNOT, 0), shown = Math.max(v, 20)
  const at = (knots: number) => LEVEL - (knots - shown) * KNOTS
  const { slowest, white } = f.profile.tape, { normal, never } = f.profile.limits(f.flight.pressure)
  box(c, left, top, right - left, foot - top, 4, INK.shade, 'rgba(255,255,255,0.28)', 0.7)
  within(c, left, top, right - left + 26, foot - top, () => {
    const band = (from: number, to: number, colour: string, x: number, w: number) => { c.fillStyle = colour; c.fillRect(x, at(to), w, at(from) - at(to)) }
    band(20, slowest, INK.red, strip, 7)
    band(slowest, normal, '#4c9a3c', strip, 7)
    band(normal, never, INK.yellow, strip, 7)
    band(...white, INK.white, strip, 3)
    // past the speed never to be exceeded the strip is barred red and white
    c.fillStyle = INK.red
    c.fillRect(strip, top - 10, 7, Math.max(0, at(never) - top + 10))
    for (let y = at(never) - 7; y > top - 14; y -= 14) shape(c, [[strip, y], [strip + 7, y - 7], [strip + 7, y], [strip, y + 7]], INK.white)
    for (let k = Math.max(20, Math.floor((shown - 32) / 5) * 5); k <= shown + 32; k += 5) {
      line(c, [[strip - (k % 10 ? 4 : 6), at(k)], [strip, at(k)]], INK.white, 1)
      if (k % 10 === 0) write(c, String(k), strip - 9, at(k), 12, INK.white, 'right')
    }
    // the bugs stand to the right of the tape; those of a flight still on the ground wait at its foot
    for (const s of f.profile.speeds) {
      if (!f.bugs.has(s.name) || Math.abs(s.speed - shown) > 30) continue
      const y = at(s.speed)
      shape(c, [[right + 1, y], [right + 5, y - 5], [right + 14, y - 5], [right + 14, y + 5], [right + 5, y + 5]], INK.black, INK.cyan, 0.5)
      write(c, s.label, right + 9.5, y, 8, INK.cyan, 'center')
    }
    if (f.director.on && f.director.vertical === 'FLC') {
      const y = clamp(at(f.director.airspeed / KNOT), top + 4, foot - 4)
      shape(c, [[strip, y], [strip + 4, y - 6], [strip + 9, y - 6], [strip + 9, y + 6], [strip + 4, y + 6]], INK.cyan, INK.black, 0.5)
    }
  })
  // where the speed will be in six seconds
  const ahead = clamp((f.flight.quickening / KNOT) * 6 * KNOTS, LEVEL - foot, LEVEL - top)
  if (v > 20 && Math.abs(ahead) > 1.5) { c.fillStyle = INK.magenta; c.fillRect(right, Math.min(LEVEL, LEVEL - ahead), 2.2, Math.abs(ahead)) }
  const over = v >= never, soon = v + (f.flight.quickening / KNOT) * 6
  const red = over || (v > 20 && v < slowest && !f.flight.grounded)
  const amber = !red && soon > never
  const fill = red && (v < slowest || flash(f.time, 1)) ? INK.red : amber ? INK.amber : INK.black
  shape(c, [[left + 2, LEVEL - 9.5], [left + 32, LEVEL - 9.5], [left + 32, LEVEL - 18], [left + 43, LEVEL - 18], [left + 43, LEVEL - 4], [left + 47, LEVEL], [left + 43, LEVEL + 4], [left + 43, LEVEL + 18], [left + 32, LEVEL + 18], [left + 32, LEVEL + 9.5], [left + 2, LEVEL + 9.5]], fill, '#c8ccce', 0.8)
  if (v >= 20) counter(c, v, left + 42, LEVEL, 16, 1, amber ? INK.black : INK.white, 35)
  else write(c, '---', left + 38, LEVEL, 16, INK.white, 'right')
  // the reference stands above while a mode holds a speed, and whichever speed is being guarded
  const guard = f.director.guard
  if (guard && flash(f.time)) {
    box(c, left, top - 28, 52, 12, 1.5, INK.amber)
    write(c, guard === 'slow' ? 'MINSPD' : 'MAXSPD', left + 26, top - 22, 10, INK.black, 'center', 600)
  }
  if (f.director.on && f.director.vertical === 'FLC') {
    box(c, left, top - 15, 52, 14, 2, INK.black, '#6b7276', 0.6)
    figure(c, String(Math.round(f.director.airspeed / KNOT)), 'KT', left + 26, top - 8, 12, INK.cyan, 'center')
  }
}

// ---- altitude ----

const TALL = 0.34 // dots a foot
function altimeter(c: Context, f: Face): void {
  const left = 525, right = 588, top = 63, foot = 250
  const h = f.altitude / FOOT
  const at = (feet: number) => LEVEL - (feet - h) * TALL
  box(c, left, top - 20, right - left, 237, 4, INK.shade, 'rgba(255,255,255,0.28)', 0.7)
  within(c, left, top, right - left, foot - top, () => {
    for (let k = Math.floor((h - 340) / 20) * 20; k <= h + 340; k += 20) {
      line(c, [[left, at(k)], [left + (k % 100 ? 4 : 7), at(k)]], INK.white, 0.9)
      if (k % 100) continue
      const whole = Math.trunc(k / 100)
      const small = '00'
      write(c, small, right - 5, at(k) + 0.6, 10, INK.white, 'right')
      write(c, k < 0 && whole === 0 ? '-0' : String(whole || ''), right - 5 - width(c, small, 10), at(k), 12, INK.white, 'right')
    }
    // the ground under the aircraft, where the radar altimeter or the terrain gives it
    if (f.flight.height !== null) {
      const y = at(h - f.flight.height / FOOT)
      if (y < foot) {
        c.fillStyle = '#6b4a20'
        c.fillRect(left + 8, y, right - left - 8, foot - y)
        for (let x = left - 20; x < right; x += 9) line(c, [[x, foot + 6], [x + (foot + 6 - y), y]], '#c98f3e', 1.4)
        line(c, [[left + 8, y], [right, y]], INK.amber, 1)
      }
    }
    if (f.minimums) {
      const y = at(f.minimums.altitude / FOOT)
      const ink = h > f.minimums.altitude / FOOT + 100 ? INK.cyan : h > f.minimums.altitude / FOOT ? INK.white : INK.amber
      line(c, [[left + 10, y - 9], [left + 6, y - 5], [left + 6, y - 3], [left + 1, y], [left + 6, y + 3], [left + 6, y + 5], [left + 10, y + 9]], ink, 1.4)
    }
    if (f.descent) { // the altitude the plan comes down to
      const y = at(f.descent.altitude / FOOT)
      line(c, [[left + 6, y - 7], [left + 1, y - 7], [left + 1, y + 7], [left + 6, y + 7]], INK.magenta, 1.4)
    }
    const ahead = clamp((f.flight.climb / FOOT) * 6 * TALL, LEVEL - foot, LEVEL - top)
    if (Math.abs(ahead) > 1.5) { c.fillStyle = INK.magenta; c.fillRect(left, Math.min(LEVEL, LEVEL - ahead), 2.2, Math.abs(ahead)) }
    if (f.chosen.altitude !== null) {
      const y = clamp(at(f.chosen.altitude / FOOT), top + 1, foot - 1)
      shape(c, [[left, y - 8], [left + 6, y - 8], [left + 6, y - 3.5], [left + 2.5, y], [left + 6, y + 3.5], [left + 6, y + 8], [left, y + 8]], INK.cyan, INK.black, 0.4)
    }
  })
  shape(c, [[left + 7, LEVEL], [left + 11, LEVEL - 4], [left + 11, LEVEL - 9.5], [left + 41, LEVEL - 9.5], [left + 41, LEVEL - 18], [right - 1, LEVEL - 18], [right - 1, LEVEL + 18], [left + 41, LEVEL + 18], [left + 41, LEVEL + 9.5], [left + 11, LEVEL + 9.5], [left + 11, LEVEL + 4]], INK.black, '#c8ccce', 0.8)
  const near = f.minimums ? h - f.minimums.altitude / FOOT : Infinity
  counter(c, h, right - 3, LEVEL, 15, 20, near < 0 ? INK.amber : INK.white, 35)

  // the altitude chosen: black on cyan within a thousand feet, flashing as it comes within two hundred, amber when it is left again
  const chosen = f.chosen.altitude
  const off = chosen === null ? Infinity : Math.abs(chosen - f.altitude) / FOOT
  const close = off < 1000 && off > 200, blink = f.chosen.near < 5 && !flash(f.time, 2)
  box(c, left, top - 20, right - left, 19, [4, 4, 0, 0], close ? INK.cyan : INK.black, '#6b7276', 0.6)
  const ink = close ? INK.black : INK.cyan
  shape(c, [[left + 5, top - 16.5], [left + 10, top - 16.5], [left + 10, top - 13], [left + 7.5, top - 10.5], [left + 10, top - 8], [left + 10, top - 4.5], [left + 5, top - 4.5]], ink)
  if (!blink) {
    if (chosen === null) write(c, '----', right - 5, top - 10.5, 14, ink, 'right')
    else {
      const feet = String(Math.round(chosen / FOOT))
      const w = width(c, feet.slice(-2), 12)
      write(c, feet.slice(-2), right - 5, top - 10, 12, ink, 'right')
      write(c, feet.slice(0, -2), right - 5 - w, top - 10.5, 15, ink, 'right')
    }
  }
  // the setting, and one made ready for coming down through the transition level
  const s = f.setting
  c.fillStyle = 'rgba(16,42,48,0.9)'
  c.fillRect(left + 0.5, foot + 1, right - left - 1, 28.5)
  write(c, f.settings.metric ? 'METERS' : 'FEET', left + 40, foot + 8, 8.5, INK.cyan, 'center')
  if (s.standard) write(c, 'STD BARO', left + 31.5, foot + 22, 11, INK.cyan, 'center')
  else pressure(c, s.pressure, s.hectopascals, left + 31.5, foot + 22, INK.cyan)
  if (s.standard && s.preview !== null) {
    box(c, left, foot + 32, right - left, 14, 2, INK.black, '#6b7276', 0.6)
    pressure(c, s.preview, s.hectopascals, left + 31.5, foot + 39, INK.white)
  }
  if (f.minimums) {
    const m = f.minimums.altitude / FOOT, tone = h > m + 100 ? INK.cyan : h > m ? INK.white : INK.amber
    if (h < m + 2500) {
      box(c, left - 75, foot + 13, 70, 16, 2, INK.black, '#6b7276', 0.6)
      write(c, f.minimums.kind, left - 72, foot + 17.5, 7, INK.white)
      write(c, 'MIN', left - 72, foot + 24.5, 7, INK.white)
      figure(c, String(Math.round(m)), 'FT', left - 8, foot + 21, 12, tone, 'right')
    }
  }
  // the path down: a glidepath's diamond, or the plan's descent as a chevron
  if (f.glide || f.descent) {
    const x = left - 13, span = 48
    box(c, x - 6, LEVEL - 66, 14, 132, 2, INK.shade, 'rgba(255,255,255,0.28)', 0.6)
    const letter = f.glide ? 'G' : 'V', tone = f.glide?.kind === 'GS' ? INK.green : INK.magenta
    write(c, letter, x + 1, LEVEL - 59, 10, tone, 'center')
    for (const k of [-2, -1, 1, 2]) { c.strokeStyle = INK.white; c.lineWidth = 1; c.beginPath(); c.arc(x + 1, LEVEL + (k * span) / 2, 2.2, 0, 7); c.stroke() }
    line(c, [[x - 4, LEVEL], [x + 6, LEVEL]], INK.white, 1)
    if (f.glide && f.glide.deviation === null) ['N', 'O', f.glide.kind[0], f.glide.kind[1]].forEach((t, i) => write(c, t, x + 1, LEVEL - 20 + i * 13 + (i > 1 ? 4 : 0), 10, INK.amber, 'center'))
    else if (f.glide) {
      const y = LEVEL + clamp(f.glide.deviation!, -1.12, 1.12) * span
      shape(c, [[x + 1, y - 6], [x + 6, y], [x + 1, y + 6], [x - 4, y]], tone, INK.black, 0.6)
    } else if (f.descent) {
      const y = LEVEL + clamp(f.descent.deviation / (1000 * FOOT), -1.12, 1.12) * span
      line(c, [[x + 5, y - 5], [x - 2, y], [x + 5, y + 5]], INK.magenta, 2)
    }
  }
}
function pressure(c: Context, p: number, hectopascals: boolean, x: number, y: number, ink: string): void {
  if (hectopascals) figure(c, String(Math.round(p / 100)), 'HPA', x, y, 11, ink, 'center')
  else figure(c, decimals(p / INCH, 2), 'IN', x, y, 11, ink, 'center')
}

function vertical(c: Context, f: Face): void {
  const left = 588, right = 620, top = 72, foot = 253
  const rate = f.flight.climb / MINUTE
  const at = (fpm: number) => LEVEL - clamp(fpm, -2200, 2200) * 0.0403
  shape(c, [[left, top], [right - 3, top], [right, top + 3], [right, LEVEL - 9], [left + 8, LEVEL], [right, LEVEL + 9], [right, foot - 3], [right - 3, foot], [left, foot]], INK.shade, 'rgba(255,255,255,0.28)', 0.7)
  for (const k of [500, 1000, 1500, 2000]) for (const s of [-1, 1]) {
    line(c, [[left, at(k * s)], [left + (k % 1000 ? 5 : 9), at(k * s)]], INK.white, 1)
    if (k % 1000 === 0) write(c, String(k / 1000), left + 17, at(k * s), 11, INK.white, 'center')
  }
  const d = f.director
  if (d.on && d.vertical === 'VS') {
    const y = at(d.climb / MINUTE)
    shape(c, [[left, y - 7], [left + 5, y - 7], [left + 5, y - 3], [left + 2, y], [left + 5, y + 3], [left + 5, y + 7], [left, y + 7]], INK.cyan, INK.black, 0.4)
    box(c, left, top - 9 - 8, 38, 13, 2, INK.black, '#6b7276', 0.6)
    write(c, String(Math.round(d.climb / MINUTE)), left + 35, top - 10.5, 11, INK.cyan, 'right')
  }
  if (f.descent && f.descent.climb < 0) { // the rate that meets the altitude ahead
    const y = at(f.descent.climb / MINUTE)
    line(c, [[left + 9, y - 6], [left + 2, y], [left + 9, y + 6]], INK.magenta, 2)
  }
  const y = at(rate), words = Math.abs(rate) < 100 ? '' : String(Math.round(rate / 50) * 50)
  shape(c, [[left, y], [left + 8, y - 6.5], [left + 40, y - 6.5], [left + 40, y + 6.5], [left + 8, y + 6.5]], INK.black, '#c8ccce', 0.6)
  if (words) write(c, words, left + 38, y, 11, INK.white, 'right')
}

// surface is the runway's box, left of the rose: the guide's place for it, its size ours.
function surface(c: Context, f: Face): void {
  const rows = f.surface?.box ?? []
  if (!rows.length) return
  const w = 108, h = rows.length * 13 + 5, x = ROSE.x - ROSE.r - 18 - w, y = 404 - h, red = f.surface?.call?.level === 'warning'
  box(c, x, y, w, h, 3, 'rgba(12,16,18,0.85)', f.surface?.call ? (red ? INK.red : INK.amber) : '#6b7276', f.surface?.call ? 1.4 : 0.6)
  rows.forEach((words, i) => write(c, words, x + w / 2, y + 9.5 + i * 13, 10.5, /^RWY/.test(words) ? INK.white : INK.cyan, 'center'))
}

// ---- the horizontal situation ----

const INKS = { GPS: INK.magenta, VOR1: INK.bright, VOR2: INK.bright, LOC1: INK.bright, LOC2: INK.bright }
function situation(c: Context, f: Face): void {
  const { x, y, r } = ROSE, map = f.settings.rose === 'map'
  const heading = turned(f.flight.heading - f.variation)
  const angle = (bearing_: number) => signed(bearing_ - heading) - Math.PI / 2
  const ray = (a: number, near: number, away: number): [number, number][] => [[x + near * Math.cos(a), y + near * Math.sin(a)], [x + away * Math.cos(a), y + away * Math.sin(a)]]
  // the turn's scale, half and standard rate marked, over the rose
  c.save()
  c.beginPath()
  c.arc(x, y, r + 14, -Math.PI / 2 - 32 * D, -Math.PI / 2 + 32 * D)
  c.arc(x, y, r + 1, -Math.PI / 2 + 32 * D, -Math.PI / 2 - 32 * D, true)
  c.closePath()
  c.fillStyle = 'rgba(0,0,0,0.38)'
  c.fill()
  c.restore()
  c.beginPath()
  c.arc(x, y, r, 0, 7)
  c.fillStyle = f.inset && map ? '#1c2a14' : 'rgba(40,30,18,0.55)'
  c.fill()
  if (map && f.inset) {
    c.save()
    c.beginPath()
    c.arc(x, y, r, 0, 7)
    c.clip()
    f.inset(c, x, y, r, f.flight.heading)
    c.restore()
  }
  // a standard turn is three degrees a second: the marks stand where six seconds of it reach
  for (const k of [9, 18]) for (const s of [-1, 1]) line(c, ray(-Math.PI / 2 + s * k * D, r + 3, r + 12), INK.white, 1.2)
  const rate = f.flight.turn / D
  if (Math.abs(rate) > 0.05) {
    const to = -Math.PI / 2 + clamp(rate * 6, -25, 25) * D
    c.strokeStyle = INK.magenta
    c.lineWidth = 3
    c.beginPath()
    c.arc(x, y, r + 3.6, Math.min(-Math.PI / 2, to), Math.max(-Math.PI / 2, to))
    c.stroke()
    if (Math.abs(rate) > 4) {
      const s = Math.sign(rate), p = (a: number, q: number): [number, number] => [x + q * Math.cos(a), y + q * Math.sin(a)]
      shape(c, [p(to + s * 5 * D, r + 3.6), p(to, r), p(to, r + 7.2)], INK.magenta)
    }
  }
  for (let k = 0; k < 72; k++) line(c, ray(angle(k * 5 * D), r - (k % 2 ? 4.5 : 8), r), INK.white, k % 2 ? 0.9 : 1.2)
  for (const k of [45, 90, 135, 180, 225, 270, 315]) line(c, ray(-Math.PI / 2 + k * D, r + 3, r + 11), INK.white, 1.2)
  for (let k = 0; k < 12; k++) {
    const [[a, b]] = ray(angle(k * 30 * D), r - 17, r)
    write(c, ['N', '3', '6', 'E', '12', '15', 'S', '21', '24', 'W', '30', '33'][k], a, b, k % 3 ? 10.5 : 13, INK.white, 'center')
  }
  // the heading chosen
  const h = angle(f.chosen.heading)
  c.save()
  c.translate(x, y)
  c.rotate(h + Math.PI / 2)
  shape(c, [[-7, -r - 1], [-7, -r + 6], [7, -r + 6], [7, -r - 1], [3, -r - 1], [0, -r + 3], [-3, -r - 1]], INK.cyan, INK.black, 0.5)
  c.restore()
  // where it is really going
  if (f.flight.speed > 15 * KNOT) {
    const a = angle(turned(f.flight.track - f.variation))
    c.save()
    c.translate(x, y)
    c.rotate(a + Math.PI / 2)
    shape(c, [[0, -r - 1.5], [3.4, -r + 4], [0, -r + 9.5], [-3.4, -r + 4]], INK.magenta, INK.black, 0.4)
    c.setLineDash([3, 3])
    line(c, [[0, -r + 11], [0, -8]], 'rgba(210,210,210,0.75)', 1.3)
    c.setLineDash([])
    c.restore()
  }
  pointers(c, f, angle)
  const course = f.course
  if (course) {
    const ink = INKS[course.source], a = angle(course.course) + Math.PI / 2
    const share = course.across === null ? null : course.across / course.scale
    const span = map ? 0 : 38
    c.save()
    c.translate(x, y)
    c.rotate(a)
    if (!map) {
      line(c, [[0, -r + 20], [0, -38]], ink, 2.2)
      line(c, [[0, 38], [0, r - 14]], ink, 2.2)
      for (const k of [-1, -0.5, 0.5, 1]) { c.strokeStyle = INK.white; c.lineWidth = 1; c.beginPath(); c.arc(k * span, 0, 2.6, 0, 7); c.stroke() }
      if (share !== null) {
        const at = clamp(-share, -1.13, 1.13) * span
        line(c, [[at, -35], [at, 35]], ink, 2.2)
        shape(c, course.from ? [[0, 38], [-6, 29], [6, 29]] : [[0, -38], [-6, -29], [6, -29]], ink)
      }
    }
    shape(c, [[0, -r + 3], [-6.5, -r + 17], [6.5, -r + 17]], ink, INK.black, 0.4)
    c.restore()
    const name = course.source
    if (map) { // the needle lies level above the rose instead
      const mx = x, my = 239 - 17
      box(c, mx - 38, my - 6, 76, 12, 1.5, INK.shade, 'rgba(255,255,255,0.4)', 0.6)
      for (const k of [-1, -0.5, 0.5, 1]) { c.strokeStyle = INK.white; c.lineWidth = 1; c.beginPath(); c.arc(mx + k * 28, my, 2, 0, 7); c.stroke() }
      if (share !== null) shape(c, course.from ? [[mx - clamp(share, -1.2, 1.2) * 28, my + 5], [mx - clamp(share, -1.2, 1.2) * 28 - 5, my - 4], [mx - clamp(share, -1.2, 1.2) * 28 + 5, my - 4]] : [[mx - clamp(share, -1.2, 1.2) * 28, my - 5], [mx - clamp(share, -1.2, 1.2) * 28 - 5, my + 4], [mx - clamp(share, -1.2, 1.2) * 28 + 5, my + 4]], ink)
      write(c, name, mx - 43, my, 9, ink, 'right')
      write(c, course.held ?? course.label, mx + 43, my, 9, ink)
    } else {
      write(c, name, x - 27, y - 20, 10.5, ink, 'center')
      const [first, ...rest] = course.label.split(' ')
      write(c, first, x + 27, y - (rest.length ? 25 : 20), 10.5, ink, 'center')
      if (rest.length) write(c, rest.join(' '), x + 27, y - 14, 10.5, ink, 'center')
      if (course.held) write(c, course.held, x + 23, y + 37, 10.5, ink, 'center')
      if (share !== null && Math.abs(share) > 1 && course.source === 'GPS') figure(c, `XTK ${decimals(Math.abs(course.across!) / MILE, 2)}`, 'NM', x, y + 22, 10, ink, 'center')
    }
  }
  // the aircraft, at its middle
  line(c, [[x, y - 6], [x, y + 7]], INK.white, 2)
  line(c, [[x - 8, y - 0.5], [x + 8, y - 0.5]], INK.white, 2)
  line(c, [[x - 3.5, y + 6], [x + 3.5, y + 6]], INK.white, 1.5)
  // the heading itself, and the two selections for a while after each is made
  shape(c, [[x, y - r + 4], [x - 6, y - r - 8], [x + 6, y - r - 8]], INK.white, INK.black, 0.5)
  box(c, x - 25, 232, 50, 20, 3, INK.black, '#c8ccce', 0.9)
  write(c, `${bearing(heading)}°`, x + 1, 242, 16, INK.white, 'center')
  const choice = (words: string, value: number, ink: string, at: number) => {
    box(c, at, 252, 52, 14, 2, INK.shade)
    write(c, words, at + 3, 259, 9, INK.white)
    write(c, `${bearing(value)}°`, at + 49, 259, 11, ink, 'right')
  }
  if (map || f.asked.heading < 3) choice('HDG', f.chosen.heading, INK.cyan, x - 105)
  if (course && (map ? course.source !== 'GPS' || course.held === 'OBS' : f.asked.course < 3)) choice('CRS', course.course, INKS[course.source], x + 53)
}
function pointers(c: Context, f: Face, angle: (b: number) => number): void {
  const { x, y, r } = ROSE
  if (!f.pointers[0] && !f.pointers[1]) return
  if (f.settings.rose === 'dial') { c.strokeStyle = INK.white; c.lineWidth = 1; c.beginPath(); c.arc(x, y, 46, 0, 7); c.stroke() }
  f.pointers.forEach((p, i) => {
    if (!p) return
    const left = i === 0
    if (p.direction !== null) {
      c.save()
      c.translate(x, y)
      c.rotate(angle(p.direction) + Math.PI / 2)
      if (left) {
        line(c, [[0, -r + 10], [0, -46]], INK.cyan, 1.5)
        line(c, [[-6, -r + 20], [0, -r + 10], [6, -r + 20]], INK.cyan, 1.5)
        line(c, [[0, 46], [0, r - 10]], INK.cyan, 1.5)
      } else {
        line(c, [[-3, -46], [-3, -r + 20], [-7, -r + 20], [0, -r + 10], [7, -r + 20], [3, -r + 20], [3, -46]], INK.cyan, 1.3)
        line(c, [[-3, 46], [-3, r - 10], [3, r - 10], [3, 46]], INK.cyan, 1.3)
      }
      c.restore()
    }
    // its window, in the strip at the foot, smaller and nearer the rose where a pane takes the room
    const s = left ? -1 : 1, at = x + s * 6, k = f.narrow ? 0.85 : 1, side = left ? 'right' : 'left'
    const sign = left ? '↑' : '⇑'
    write(c, left ? `${p.source} ${sign}` : `${sign} ${p.source}`, at, 438.5, 8.5 * k, INK.cyan, side)
    const w = width(c, `${sign} ${p.source}`, 8.5 * k) + 5 * k
    write(c, p.name, at + s * w, 438.5, 10.5 * k, INK.white, side)
    const v = width(c, p.name, 10.5 * k) + 5 * k
    const ink = p.source === 'GPS' ? INK.magenta : INK.white
    write(c, p.direction === null ? '---°' : `${bearing(p.direction)}°`, at + s * (w + v), 438.5, 10.5 * k, ink, side)
    if (p.distance !== null) figure(c, far(p.distance), 'NM', x + s * (f.narrow ? 49 : r - 5), 423, 10 * k, ink, side)
  })
}

// ---- round the edges ----

function status(c: Context, f: Face): void {
  const left = 279, w = 207, d = f.director
  box(c, left, -4, w, 33, [0, 0, 4, 4], fall(c, 0, 29, '#20304c', '#3d4854'), '#6b7276', 0.6)
  for (const x of [left + 43, left + 97]) line(c, [[x, 2], [x, 26]], '#7b8488', 0.6)
  if (f.trim) { // before the box, over the airspeed and the attitude
    const failed = f.trim === 'PTRM'
    box(c, left - 45, -1, 41, 15, 1, failed ? INK.red : INK.amber)
    write(c, f.trim, left - 24.5, 7, 12, failed ? INK.white : INK.black, 'center', 700)
  }
  if (!d.on && !d.notice && !d.damper) return
  const lit = (mode: string, x: number, changed: number) => { // a mode come to by itself flashes for ten seconds
    const w2 = width(c, mode, 13) + 3
    if (d.time - changed < 10 && flash(d.time)) {
      box(c, x - w2 / 2, 2.5, w2, 12.5, 1, INK.green)
      write(c, mode, x, 9, 13, INK.black, 'center')
    } else write(c, mode, x, 9, 13, INK.green, 'center')
  }
  const held = d.guard === 'slow'
  if (d.on) {
    const gone = d.time - d.lost.time < 10 && flash(d.time)
    if (d.lost.lateral && gone) { box(c, left + 4, 2.5, 36, 12.5, 1, INK.amber); write(c, d.lost.lateral, left + 22, 9, 13, INK.black, 'center') }
    else if (held && f.flight.lift > 0.97) write(c, d.lateral, left + 22, 9, 13, INK.white, 'center')
    else lit(d.lateral, left + 22, d.changed.lateral)
    if (d.waiting) write(c, d.waiting, left + 22, 22, 11, INK.white, 'center')
    const mid = left + 129
    if (d.lost.vertical && gone) { box(c, mid - 18, 2.5, 36, 12.5, 1, INK.amber); write(c, d.lost.vertical, mid, 9, 13, INK.black, 'center') }
    else if (held) write(c, d.vertical, mid, 9, 13, INK.white, 'center')
    else lit(d.vertical, mid, d.changed.vertical)
    if (d.profile) write(c, 'V', left + 104, 9, 13, d.vertical === 'PATH' || d.vertical === 'ALTV' || f.descent ? INK.green : INK.white, 'center')
    const right = left + w - 4
    if (d.vertical === 'ALT' || d.vertical === 'ALTS' || d.vertical === 'ALTV') figure(c, String(Math.round(d.altitude / FOOT)), 'FT', right, 9, 13, held ? INK.white : INK.green, 'right')
    if (d.vertical === 'VS') figure(c, `${d.climb < 0 ? '↓' : '↑'}${Math.abs(Math.round(d.climb / MINUTE))}`, 'FPM', right, 9, 13, held ? INK.white : INK.green, 'right')
    if (d.vertical === 'FLC') figure(c, String(Math.round(d.airspeed / KNOT)), 'KT', right, 9, 13, held ? INK.white : INK.green, 'right')
    f.armed.slice(0, 2).forEach((mode, i) => write(c, mode, i ? left + 178 : mid, 22, 11, INK.white, 'center'))
  }
  const n = d.notice
  const badge = (words: string, x: number, on: boolean, gone: boolean, automatic: boolean) => {
    if (on) return write(c, words, x, 9, 13, INK.green, 'center')
    if (!gone || !flash(d.time)) return
    box(c, x - 10, 2.5, 20, 12.5, 1, automatic ? INK.red : INK.amber)
    write(c, words, x, 9, 13, automatic ? INK.white : INK.black, 'center')
  }
  badge('AP', left + 58, d.autopilot, !!n && n.what !== 'damper', !!n?.automatic)
  badge('YD', left + 84, d.damper, !!n && n.what !== 'autopilot', false)
}
function corner(c: Context, f: Face): void {
  box(c, -4, -4, 73, 38, [0, 0, 4, 0], fall(c, 0, 34, '#3a4550', '#20272c'), '#6b7276', 0.6)
  figure(c, String(Math.round(f.flight.engine.power * 100)), '%', 33, 10, 14, INK.white, 'right')
  write(c, 'Power', 17, 24, 10, INK.white, 'center')
  const calling = f.alerts.find((a) => a.fresh && a.level !== 'advisory')
  if (calling) { // a warning or a caution not yet acknowledged stands before the messages
    const red = calling.level === 'warning'
    if (flash(f.time)) {
      box(c, 40, 2, 26, 31, 1, red ? INK.red : INK.amber, INK.white, 0.6)
      write(c, red ? 'W' : 'C', 53, 13, 17, red ? INK.white : INK.black, 'center', 600)
      write(c, red ? 'WARN' : 'CAUT', 53, 27, 8, red ? INK.white : INK.black, 'center')
    }
  } else if (f.messages && (f.messages === 'some' || flash(f.time))) {
    box(c, 42, 3, 20, 19, 2, INK.blue, INK.white, 0.6)
    write(c, 'M', 52, 12.5, 15, INK.white, 'center')
    write(c, 'MSG', 52, 28, 8, INK.white, 'center')
  }
  c.save()
  if (f.narrow) c.translate(NARROW - WIDE, 0)
  shape(c, [[662, -2], [766, -2], [766, 27], [724, 27], [720, 41], [663, 41]], fall(c, 0, 42, '#3a4550', '#20272c'), '#6b7276', 0.6)
  write(c, f.radio.name, 674, 9, 9, INK.white)
  write(c, f.radio.frequency, 706, 9, 11.5, INK.bright)
  if (f.radio.receiving) write(c, 'RX', 752, 9, 8, INK.white, 'center')
  write(c, f.radio.mode, 691, 34, 9, INK.white, 'center')
  write(c, f.radio.code, 674, 21, 9.5, f.radio.mode === 'STBY' ? INK.white : INK.bright)
  c.restore()
}
function beside(c: Context, f: Face): void {
  if (f.to) { // the fix being flown to
    shape(c, [[455, 285], [629, 285], [632, 288], [632, 310], [629, 313], [466, 313]], 'rgba(32,40,46,0.8)', 'rgba(255,255,255,0.25)', 0.5)
    const words = `${f.to.direct ? 'D→' : ''}${f.to.name}`
    write(c, words, 553, 294, 12, INK.magenta, 'center')
    write(c, 'DIS', 497, 307, 8.5, INK.white)
    figure(c, far(f.to.distance), 'NM', 515, 307, 10, INK.magenta)
    write(c, 'ETE', 564, 307, 8.5, INK.white)
    write(c, f.to.time === null ? '--:--' : clock(f.to.time, false), 583, 307, 10, INK.magenta)
  }
  f.notes.forEach((note, i) => {
    const w = width(c, note, 9, 600) + 8
    box(c, 553 - w / 2, 316 + i * 13, w, 12, 1, INK.white)
    write(c, note, 553, 322 + i * 13, 9, INK.black, 'center', 600)
  })
  const { wind } = f.settings
  if (wind) {
    const x = 246, y = 281, speed = f.flight.wind.speed / KNOT, heading = f.flight.heading
    box(c, x, y, 46, 30, 3, INK.shade, 'rgba(255,255,255,0.28)', 0.6)
    const from = signed(f.flight.wind.from - heading)
    if (speed < 1) { write(c, 'NO WIND', x + 23, y + 11, 8, INK.white, 'center'); write(c, 'DATA', x + 23, y + 20, 8, INK.white, 'center') }
    else if (wind === 1) { // as the parts of it ahead and across
      const ahead = speed * Math.cos(from), across = speed * Math.sin(from)
      arrow(c, x + 10, y + 9, ahead > 0 ? Math.PI : 0, 10)
      write(c, String(Math.abs(Math.round(ahead))), x + 19, y + 9, 10, INK.white)
      arrow(c, x + 10, y + 22, across > 0 ? -Math.PI / 2 : Math.PI / 2, 10)
      write(c, String(Math.abs(Math.round(across))), x + 19, y + 22, 10, INK.white)
    } else {
      arrow(c, x + 11, y + 15, from + Math.PI, 18)
      if (wind === 3) write(c, `${bearing(turned(f.flight.wind.from - f.variation))}°`, x + 23, y + 9, 9, INK.white)
      figure(c, String(Math.round(speed)), 'KT', x + 23, y + (wind === 3 ? 21 : 15), 10, INK.white)
    }
  }
  const a = clamp(f.attack, 0, 1.05)
  if (f.settings.attack === 'on' || (f.settings.attack === 'automatic' && (f.attack > 0.35 || f.flight.flap > 0.9))) {
    const x = 188, y = 284, mx = x + 33, my = y + 23, r = 17
    box(c, x, y, 53, 46, 3, INK.shade, 'rgba(255,255,255,0.28)', 0.6)
    write(c, 'AOA', x + 11, y + 18, 8.5, INK.white, 'center')
    write(c, decimals(clamp(f.attack, 0, 1.05), 2).replace(/^0/, ''), x + 11, y + 28, 9.5, INK.white, 'center')
    const turn = (share: number) => Math.PI / 2 - clamp((share - 0.05) / 0.95, 0, 1) * Math.PI
    const arc = (from: number, to: number, ink: string) => { c.strokeStyle = ink; c.lineWidth = 2.6; c.beginPath(); c.arc(mx, my, r, turn(from), turn(to), true); c.stroke() }
    arc(0.05, 0.7, INK.white); arc(0.7, 0.9, INK.yellow); arc(0.9, 1, INK.red)
    const t = turn(a)
    line(c, [[mx, my], [mx + (r - 2) * Math.cos(t), my + (r - 2) * Math.sin(t)]], INK.white, 1.6)
    for (const [k, words] of [[0.2, '.2'], [0.6, '.6'], [1, '1.0']] as const) write(c, words, mx + 8 * Math.cos(turn(k)), my + 11 * Math.sin(turn(k)), 5.5, INK.white, 'center')
  }
}
function arrow(c: Context, x: number, y: number, angle: number, long: number): void {
  c.save()
  c.translate(x, y)
  c.rotate(angle)
  line(c, [[0, long / 2], [0, -long / 2]], INK.white, 1.4)
  line(c, [[-3, -long / 2 + 4], [0, -long / 2], [3, -long / 2 + 4]], INK.white, 1.4)
  c.restore()
}
function foot(c: Context, f: Face): void {
  c.fillStyle = INK.bar
  c.fillRect(0, 413.5, WIDE, 32.5)
  line(c, [[0, 413.5], [WIDE, 413.5]], '#54636b', 0.7)
  // beside a pane its figures stand closer
  const [oat, air, ground, clocks] = f.narrow ? [[5.5, 58], [71, 122], [299.5, 372.5], [386, 456]] : [[10, 62], [77, 137], [568, 642], [687, 757]]
  if (!f.narrow) for (const at of [70, 149, 671]) line(c, [[at, 416], [at, 443]], '#54636b', 0.6)
  const outside = f.flight.outside, isa = outside - (15 - 0.0065 * f.flight.pressure)
  const pair = (words: string, number: string, unit: string, left: number, right: number, row: number, ink: string = INK.white) => {
    write(c, words, left, row, 9, INK.white)
    figure(c, number, unit, right, row, 10.5, ink, 'right')
  }
  if (f.settings.celsius) {
    pair('OAT', String(Math.round(outside)), '°C', oat[0], oat[1], 423)
    pair('ISA', `${isa > 0 ? '+' : ''}${Math.round(isa)}`, '°C', oat[0], oat[1], 437.5)
  } else {
    pair('OAT', String(Math.round(outside)), '°C', oat[0], oat[1], 423)
    pair('OAT', String(Math.round(fahrenheit(outside))), '°F', oat[0], oat[1], 437.5)
  }
  pair('TAS', String(Math.round(f.flight.true / KNOT)), 'KT', air[0], air[1], 423)
  pair('GS', String(Math.round(f.flight.speed / KNOT)), 'KT', air[0], air[1], 437.5)
  const high = f.flight.height === null ? null : f.flight.height / FOOT
  if (high !== null && high > 600) pair('GAGL', String(Math.round(high / 10) * 10), 'FT', ground[0], ground[1], 423, INK.magenta)
  else if (high !== null) {
    // low down it stands out in black on white, in twenties of feet (page 117)
    write(c, 'GAGL', ground[0], 423, 9, INK.white)
    const said = String(Math.max(0, Math.round(high / 20) * 20))
    const w = width(c, said, 10.5) + width(c, 'FT', 7.5) + 6
    box(c, ground[1] + 3 - w, 416.5, w, 13, 1, INK.white)
    figure(c, said, 'FT', ground[1], 423, 10.5, INK.black, 'right')
  }
  write(c, 'FLT', clocks[0], 423, 9, INK.white)
  write(c, clock(f.timer), clocks[1], 423, 10.5, INK.white, 'right')
  write(c, 'UTC', clocks[0], 437.5, 9, INK.white)
  const second = ((f.flight.time % 86400) + 86400) % 86400
  write(c, clock(Math.floor(second)).padStart(8, '0'), clocks[1], 437.5, 10.5, INK.white, 'right')
}
// crew is the alerts' window, at the right under the vertical speed, worst first; beside a pane it stands right of the rose. // guessed
function crew(c: Context, f: Face): void {
  if (!f.alerts.length) return
  const shown = f.alerts.slice(0, f.narrow ? 6 : 7), x = f.narrow ? 337 : 634, w = 126, y = f.narrow ? 317 + f.notes.length * 13 : 85
  box(c, x, y, w, 12 + shown.length * 13, 3, 'rgba(12,16,18,0.85)', '#6b7276', 0.6)
  const ink = { warning: INK.red, caution: INK.amber, advisory: INK.white }
  shown.forEach((a, i) => {
    const row = y + 12 + i * 13
    if (a.fresh && a.level !== 'advisory' && flash(f.time)) {
      box(c, x + 3, row - 6, w - 6, 12.5, 1, ink[a.level])
      write(c, a.words, x + 6, row, 10, a.level === 'warning' ? INK.white : INK.black)
    } else write(c, a.words, x + 6, row, 10, ink[a.level])
    if (a.fresh && shown[i + 1] && !shown[i + 1].fresh) line(c, [[x + 3, row + 6.6], [x + w - 3, row + 6.6]], INK.white, 0.8) // those not acknowledged stand above it
  })
}
