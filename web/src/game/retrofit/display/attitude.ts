// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The attitude: sky and ground, or synthetic vision in their place, the pitch ladder, the
// roll scale with its slip bar, the aircraft's symbol and the flight path marker.
// Where the parts of the flight display stand is Frame, by how wide its side is.
// (190-01717-10 Rev U, 3-16 to 3-22, 3-92, 4-15, 4-16.)

import type { Kit } from '../chart'
import { steer } from '../../garmin/guidance'
import { signed } from '../../garmin/path'
import { box, clamp, type Context, D, fall, INK, KNOT, line, shape, within, write } from '../paint'
import { here, type Suite, type World } from '../suite'
import type { Unit } from './state'
import { able, marker, scene } from './vision'

interface Box { x: number; y: number; w: number; h: number }
// Frame is where each part stands, in dots from the corner of the flight display's side.
export interface Frame {
  wide: number
  narrow: boolean
  middle: number // the aircraft symbol
  level: number
  speed: Box // the airspeed tape
  altitude: Box
  climb: { x: number; w: number; y: number; h: number; arc: boolean }
  bar: Box // the lateral deviation's
  heading: Box
  bug: Box
  course: Box
  rate: Box
  air: { x: number; w: number; y: number } // temperature, then wind
  rose: { x: number; y: number; r: number; ring: number } // ring: the map's, larger
  clock: Box
  menu: Box
  full: Box
  needles: { left: Box; key: Box; right: Box }
  status: Box
  plate: { x: number; y: number }
  ranging: Box
  bar_: Box // the locater
}
export function frame(u: Unit): Frame {
  const narrow = u.split === 'wide', o = u.split === 'full' ? 268 : 0
  const at = (x: number, y: number, w: number, h: number): Box => ({ x: x + o, y, w, h })
  if (narrow) return {
    wide: 512, narrow, middle: 246, level: 206, speed: at(0, 86, 104, 240), altitude: at(388, 86, 96, 240), climb: { x: 484, w: 28, y: 206, h: 120, arc: false }, bar: at(108, 350, 274, 26), bug: at(108, 390, 74, 42), heading: at(204, 380, 84, 42),
    course: at(310, 390, 74, 42), rate: at(424, 390, 84, 42), air: { x: 0, w: 104, y: 372 }, rose: { x: 246, y: 556, r: 128, ring: 164 }, clock: at(0, 634, 104, 45), menu: at(0, 688, 74, 76), full: at(438, 662, 74, 76),
    needles: { left: at(110, 688, 92, 24), key: at(206, 685, 80, 27), right: at(290, 688, 92, 24) }, status: at(78, 714, 358, 27), plate: { x: 460, y: 520 }, ranging: at(424, 440, 84, 62), bar_: at(204, 742, 308, 24),
  }
  return {
    wide: u.split === 'full' ? 1280 : 768, narrow, middle: 372 + o, level: 206, speed: at(79, 86, 97, 240), altitude: at(571, 86, 98, 240), climb: { x: 674 + o, w: 70, y: 206, h: 107, arc: true }, bar: at(232, 334, 283, 26), bug: at(190, 370, 76, 42), heading: at(331, 364, 84, 42),
    course: at(478, 370, 76, 42), rate: at(603, 370, 84, 42), air: { x: 79 + o, w: 97, y: 378 }, rose: { x: 372 + o, y: 546, r: 134, ring: 176 }, clock: at(79, 606, 100, 45), menu: at(79, 662, 74, 76), full: at(612, 662, 74, 76),
    needles: { left: at(222, 688, 92, 24), key: at(329, 686, 88, 28), right: at(424, 688, 92, 24) }, status: at(156, 716, 302, 48), plate: { x: 690 + o, y: 530 }, ranging: at(603, 424, 84, 62), bar_: at(460, 742, 308, 24),
  }
}

const SCALE = { plain: 7.8 / D, vision: 15.6 / D } // dots a radian: the ladder opens out with synthetic vision (4-15)
export const seeing = (u: Unit, s: Suite, w: World): boolean => u.setup.vision.on && able(s, w)
export const scaled = (vision: boolean): number => (vision ? SCALE.vision : SCALE.plain)
// extreme is an attitude to recover from, when all but what that takes is cleared away (3-21).
export const extreme = (u: Unit, s: Suite): boolean => u.setup.declutter && (s.flight.pitch < -20 * D || s.flight.pitch > 30 * D || Math.abs(s.flight.roll) > 65 * D)

export function attitude(c: Context, u: Unit, s: Suite, w: World, k: Kit, a: Frame): void {
  const f = s.flight, vision = seeing(u, s, w), scale = scaled(vision), away = f.pitch * scale
  within(c, 0, 0, a.wide, 768, () => {
    if (vision) scene(c, k, s, w, a.middle, a.level, scale, { headings: u.setup.vision.headings, signs: u.setup.vision.signs, wide: a.wide, high: 768 })
    else plain(c, f.roll, away, a)
    c.save()
    c.translate(a.middle, a.level)
    c.rotate(-f.roll)
    if (vision) {
      line(c, [[-1500, away], [1500, away]], 'rgba(255,255,255,0.85)', 1.4)
      if (u.setup.vision.headings) for (let n = 0; n < 12; n++) {
        const off = signed(n * 30 * D - (f.heading - s.variation))
        if (Math.abs(off) > 40 * D) continue
        const x = Math.tan(off) * scale
        line(c, [[x, away], [x, away - 7]], INK.white, 1.6)
        write(c, String(n ? n * 30 : 360).padStart(3, '0'), x, away - 17, 15, '#dfe6ee', 'center')
      }
    } else line(c, [[-1500, away], [1500, away]], INK.white, 2)
    c.restore()
    ladder(c, f, a, scale, vision)
    if (!extreme(u, s) && vision) path(c, s, a, scale)
  })
  rolls(c, u, s, a)
  symbol(c, a, u.attitude * scale, u.attitude !== 0, s.profile.rotor ? 'rotor' : u.setup.symbol)
}
// plain is blue over brown. A strip of the one that is out of sight stays at the edge (3-18).
function plain(c: Context, roll: number, away: number, a: Frame): void {
  const at = clamp(away, -(a.level - 26), 768 - a.level - 40), far = 1600, held = at !== away
  c.save()
  c.translate(a.middle, a.level)
  c.rotate(-roll)
  const sky = c.createLinearGradient(0, at - 260, 0, at), soil = c.createLinearGradient(0, at, 0, at + 420)
  sky.addColorStop(0, INK.sky)
  sky.addColorStop(1, INK.haze)
  soil.addColorStop(0, INK.soil)
  soil.addColorStop(1, INK.earth)
  c.fillStyle = sky
  c.fillRect(-far, at - 2 * far, 2 * far, 2 * far)
  c.fillStyle = soil
  c.fillRect(-far, at, 2 * far, 2 * far)
  if (held) line(c, [[-far, at], [far, at]], INK.white, 2)
  c.restore()
}
function ladder(c: Context, f: { pitch: number; roll: number }, a: Frame, scale: number, vision: boolean): void {
  c.save()
  c.beginPath()
  c.rect(a.middle - 128, a.level - 126, 256, a.bar.y - a.level + 124)
  c.clip()
  c.translate(a.middle, a.level)
  c.rotate(-f.roll)
  const major = vision ? 5 : 10, reach = 135 / scale / D, from = f.pitch / D
  for (let n = Math.max(-90, Math.ceil((from - reach) / 2.5) * 2.5); n <= Math.min(90, from + reach); n += 2.5) {
    if (n === 0) continue
    const y = (from - n) * D * scale, big = n % major === 0, small = n % 5 !== 0
    if (small && Math.abs(n) > 20) continue
    if (!big && !small && (n < -25 || n > 45)) continue
    const half = big ? (vision ? 26 : 40) : small ? 9 : vision ? 13 : 20
    line(c, [[-half, y + 1], [half, y + 1]], 'rgba(0,0,0,0.6)', 3.2)
    line(c, [[-half, y], [half, y]], INK.white, 2)
    if (big) for (const side of [-1, 1]) {
      write(c, String(Math.abs(n)), side * (half + 14), y + 1, 17, INK.black, 'center')
      write(c, String(Math.abs(n)), side * (half + 14), y, 17, INK.white, 'center')
    }
  }
  // red arrows that point back to level flight
  for (const n of [-75, -65, -55, -45, -35, 55, 65, 75]) {
    const y = (from - n) * D * scale, up = n < 0 ? -1 : 1
    if (Math.abs(y) > 190) continue
    for (const at of [-14, 14]) shape(c, [[0, y + at + up * 16], [26, y + at - up * 10], [26, y + at - up * 26], [0, y + at], [-26, y + at - up * 26], [-26, y + at - up * 10]], INK.red, '#5a0000', 1)
  }
  c.restore()
}
// rolls is the bank scale, which leans with the horizon, over the pointer and the slip bar, which stay with the aircraft.
function rolls(c: Context, u: Unit, s: Suite, a: Frame): void {
  const f = s.flight, r = 160
  c.save()
  c.translate(a.middle, a.level)
  c.save()
  c.rotate(-f.roll)
  const on = (degrees: number, g: () => void) => { c.save(); c.rotate(degrees * D); g(); c.restore() }
  for (const n of [-60, -30, -20, -10, 10, 20, 30, 60]) on(n, () => { const long = n % 30 === 0 ? 24 : 12; line(c, [[1, -r - long], [1, -r]], 'rgba(0,0,0,0.5)', 3.4); line(c, [[0, -r - long], [0, -r]], INK.white, 2.4) })
  for (const n of [-45, 45]) on(n, () => shape(c, [[0, -r - 1], [6, -r - 12], [-6, -r - 12]], null, INK.white, 1.7))
  shape(c, [[0, -r + 1], [10, -r - 20], [-10, -r - 20]], INK.white, INK.black, 0.8)
  if (!extreme(u, s) && !f.grounded && f.true >= 60 * KNOT) { // the bank that turns three degrees a second (3-17)
    const bank = f.true >= 210 * KNOT ? 30 : Math.atan((f.true * 3 * D) / 9.80665) / D
    for (const way of [-1, 1]) on(way * bank, () => { c.beginPath(); c.arc(0, -r - 8, 3.4, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 1.6; c.stroke(); line(c, [[-11, -r - 8], [-3.4, -r - 8]], INK.white, 1.8); line(c, [[3.4, -r - 8], [11, -r - 8]], INK.white, 1.8); line(c, [[0, -r - 11], [0, -r - 16]], INK.white, 1.8) })
  }
  const wanted = u.setup.steering && s.source === 'gps' ? steered(s) : null
  if (wanted !== null && !extreme(u, s)) on(wanted / D, () => line(c, [[-14, -r + 8], [-6, -r + 8], [0, -r + 1], [6, -r + 8], [14, -r + 8]], INK.magenta, 3))
  c.restore()
  shape(c, [[0, -r + 3], [10, -r + 22], [-10, -r + 22]], INK.white, INK.black, 0.8)
  const slip = clamp(Math.atan(f.slip) / (7 * D), -1, 1) * 26
  shape(c, [[slip - 11.5, -r + 25], [slip + 11.5, -r + 25], [slip + 15, -r + 32], [slip - 15, -r + 32]], INK.white, INK.black, 0.8)
  c.restore()
}
// steered is the bank the navigator asks for to hold its path, right down positive: no more than a standard turn's.
export function steered(s: Suite): number | null {
  const f = s.flight, way = steer(s.navigator, here(s))
  if (!way || f.speed < 30 * KNOT) return null
  const turn = signed(way.course - f.track) * 0.12 + way.curve * f.speed
  return clamp(Math.atan((clamp(turn, -3 * D, 3 * D) * f.speed) / 9.80665), -25 * D, 25 * D)
}
// symbol is this aircraft from behind. A helicopter's can be moved to the horizon, and marks then keep where level is (3-20).
function symbol(c: Context, a: Frame, moved: number, marks: boolean, kind: 'rotor' | 'standard' | 'chevron'): void {
  const y = a.level - moved, ink = INK.yellow, edge = '#4b4300'
  if (marks || kind !== 'rotor') for (const side of [-1, 1]) shape(c, [[a.middle + side * 112, a.level - 4], [a.middle + side * 88, a.level - 4], [a.middle + side * 83, a.level], [a.middle + side * 88, a.level + 4], [a.middle + side * 112, a.level + 4]], ink, INK.black, 1.2)
  if (kind === 'standard') { // wings and a square between them
    for (const side of [-1, 1]) shape(c, [[a.middle + side * 24, y - 3], [a.middle + side * 72, y - 3], [a.middle + side * 72, y + 3], [a.middle + side * 30, y + 3], [a.middle + side * 30, y + 14], [a.middle + side * 24, y + 14]], ink, INK.black, 1.2)
    box(c, a.middle - 4, y - 4, 8, 8, 0, ink, INK.black, 1.2)
    return
  }
  if (kind === 'chevron') {
    for (const side of [-1, 1]) { shape(c, [[a.middle, y], [a.middle + side * 68, y + 25], [a.middle + side * 42, y + 25]], ink, INK.black, 1.2); shape(c, [[a.middle, y], [a.middle + side * 42, y + 25], [a.middle + side * 34, y + 21]], '#b9ae00', INK.black, 0.8) }
    return
  }
  const points = [[-69, 0], [-26, 0], [-16, 11], [-6, 13], [6, 13], [16, 11], [26, 0], [69, 0]].map(([x, z]) => [a.middle + x, y + z] as const)
  c.lineJoin = 'round'
  line(c, points, edge, 7)
  line(c, points, ink, 4.4)
  c.lineJoin = 'miter'
  c.beginPath()
  c.arc(a.middle, y + 2, 7, 0, 7)
  c.strokeStyle = edge
  c.lineWidth = 4.6
  c.stroke()
  c.strokeStyle = ink
  c.lineWidth = 2.4
  c.stroke()
}
function path(c: Context, s: Suite, a: Frame, scale: number): void {
  const m = marker(s)
  if (!m) return
  const f = s.flight, x = Math.tan(clamp(m.across, -1, 1)) * scale, y = -(m.up - f.pitch) * scale, cos = Math.cos(-f.roll), sin = Math.sin(-f.roll)
  const at = { x: a.middle + clamp(x * cos - y * sin, -a.middle, a.wide), y: a.level + x * sin + y * cos }
  for (const [ink, thick] of [['#063d06', 5], [INK.green, 2.6]] as const) {
    c.beginPath()
    c.arc(at.x, at.y, 8, 0, 7)
    c.strokeStyle = ink
    c.lineWidth = thick
    c.stroke()
    line(c, [[at.x - 18, at.y], [at.x - 8, at.y]], ink, thick)
    line(c, [[at.x + 8, at.y], [at.x + 18, at.y]], ink, thick)
    line(c, [[at.x, at.y - 8], [at.x, at.y - 17]], ink, thick)
  }
}
export const glass = (c: Context, b: Box, corners: number | readonly [number, number, number, number] = 0, ink: string = INK.glass): void => box(c, b.x, b.y, b.w, b.h, corners, ink)
export const shine = (c: Context, b: Box): CanvasGradient => fall(c, b.y, b.h, '#26313d', '#020304')
export type { Box }
