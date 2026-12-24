// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-35's standby display (claude/plans/air-f35.md), on the pedestal under the
// large one: attitude between a speed and a height tape, Mach and the pressure set
// above, heading below. DVIDS 5529853 shows its upper half sharply (the scales, the
// roll marks, the ladder, 20 knots and 200 feet a number); 5529869 and Lockheed's
// simulator the two boxes on each tape and the light sky over tan ground. What the
// lower box of each pair says is guessed: load at the left, climb at the right.
//
// Pure, as panorama.ts is, whose lettering it shares.

import { box, lines, text, type Context, type State as Whole } from './panorama'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444
export const SIZE = { width: 486, height: 500 } // 200 dots to the inch
const TOP = 42, FOOT = 460, LEFT = 80, RIGHT = 390 // the attitude's window
const X = (LEFT + RIGHT) / 2, Y = (TOP + FOOT) / 2
const PITCH = 16 / D // dots to a radian
const C = { sky: '#6cc3df', ground: '#94683f', white: '#f4f6ee', dark: '#14150f', shade: 'rgba(28,26,18,0.62)', nose: '#ffd83c' }

export type State = Pick<Whole, 'mach' | 'airspeed' | 'altitude' | 'climb' | 'pitch' | 'roll' | 'heading' | 'load'> & { pressure: number } // hPa set

const nearest = (v: number, step: number) => Math.round(v / step) * step

// tape is one side's scale: a number every `step`, a tick between, moving past the middle.
function tape(c: Context, x: number, w: number, value: number, step: number, dots: number, right: boolean): void {
  c.save()
  c.beginPath()
  c.rect(x, TOP, w, FOOT - TOP)
  c.clip()
  c.fillStyle = C.shade
  c.fillRect(x, TOP, w, FOOT - TOP)
  const reach = (FOOT - TOP) / 2 / dots + step
  for (let v = nearest(value - reach, step); v <= value + reach; v += step / 2) {
    if (v < 0) continue
    const y = Y - (v - value) * dots
    if (v % step === 0) text(c, String(v), right ? x + 6 : x + w - 8, y, 28, C.white, right ? 'left' : 'right')
    else lines(c, right ? [[x, y], [x + 14, y]] : [[x + w - 14, y], [x + w, y]], C.white)
  }
  c.restore()
}
function boxes(c: Context, x: number, w: number, words: [string, string]): void {
  words.forEach((word, i) => {
    const y = Y - 25 + i * 50
    c.fillStyle = C.dark
    c.fillRect(x, y, w, 50)
    box(c, x, y, w, 50, C.white, 3)
    text(c, word, x + w / 2, y + 26, i ? 26 : 30, C.white, 'center')
  })
}

export function draw(c: Context, s: State): void {
  c.setLineDash([])
  c.fillStyle = C.dark
  c.fillRect(0, 0, SIZE.width, SIZE.height)

  // the sky and the ground run behind the tapes
  c.save()
  c.beginPath()
  c.rect(0, TOP, SIZE.width, FOOT - TOP)
  c.clip()
  c.save()
  c.translate(X, Y)
  c.rotate(-s.roll)
  const level = s.pitch * PITCH // straight up or down, the horizon is off the glass
  c.fillStyle = C.sky
  c.fillRect(-900, -3000, 1800, 6000)
  c.fillStyle = C.ground
  c.fillRect(-900, level, 1800, 3000)
  lines(c, [[-900, level], [900, level]], C.white, 3)
  c.restore()
  c.beginPath()
  c.rect(LEFT, TOP, RIGHT - LEFT, FOOT - TOP)
  c.clip()
  c.save()
  c.translate(X, Y)
  c.rotate(-s.roll)
  for (let half = Math.ceil((s.pitch / D - 11) / 2.5); half <= (s.pitch / D + 9) / 2.5; half++) {
    const angle = half * 2.5
    if (!half || Math.abs(angle) > 90) continue
    const y = (s.pitch - angle * D) * PITCH, reach = half % 4 === 0 ? 72 : half % 2 === 0 ? 36 : 18
    lines(c, [[-reach, y], [reach, y]], C.white)
    if (half % 4 === 0) for (const side of [-1, 1]) text(c, String(Math.abs(angle)), side * (reach + 22), y, 28, C.white, 'center')
  }
  // the roll scale turns with the horizon under a mark that stays
  const radius = 188
  for (const angle of [-60, -45, -30, -20, -10, 10, 20, 30, 45, 60]) {
    const a = angle * D, long = angle % 30 ? 12 : 22
    lines(c, [[Math.sin(a) * radius, -Math.cos(a) * radius], [Math.sin(a) * (radius - long), -Math.cos(a) * (radius - long)]], C.white)
  }
  arrow(c, [[0, -radius + 4], [-10, -radius - 12], [10, -radius - 12]])
  c.restore()
  arrow(c, [[X, Y - radius + 8], [X - 13, Y - radius + 30], [X + 13, Y - radius + 30]])
  for (const [colour, width] of [[C.dark, 9], [C.nose, 5]] as const) {
    lines(c, [[X - 92, Y], [X - 36, Y], [X - 36, Y + 12]], colour, width)
    lines(c, [[X + 92, Y], [X + 36, Y], [X + 36, Y + 12]], colour, width)
    lines(c, [[X - 4, Y], [X + 4, Y]], colour, width)
  }
  c.restore()

  const speed = Math.max(0, s.airspeed * KNOTS), height = s.altitude * FEET
  tape(c, 0, LEFT, speed, 20, 6, false)
  tape(c, RIGHT, SIZE.width - RIGHT, height, 200, 0.72, true)
  lines(c, [[LEFT, TOP], [LEFT, FOOT]], C.white, 3)
  lines(c, [[RIGHT, TOP], [RIGHT, FOOT]], C.white, 3)
  boxes(c, 1, LEFT - 2, [String(Math.round(speed)), `${s.load.toFixed(1)}G`]) // i18n-format-ok: the jet's own display
  boxes(c, RIGHT + 1, SIZE.width - RIGHT - 3, [String(nearest(height, 10) + 0), String(nearest(s.climb * FEET * 60, 50) + 0)])

  lines(c, [[0, TOP], [SIZE.width, TOP]], C.white)
  text(c, `${s.mach.toFixed(2)}M`, 8, TOP / 2, 28, C.white) // i18n-format-ok: the jet's own display
  text(c, `${Math.round(s.pressure)}MB`, 300, TOP / 2, 28, C.white, 'center')
  text(c, `${(s.pressure * 0.02953).toFixed(2)}IN`, SIZE.width - 8, TOP / 2, 28, C.white, 'right') // i18n-format-ok: the jet's own display

  c.save()
  c.beginPath()
  c.rect(0, FOOT, SIZE.width, SIZE.height - FOOT)
  c.clip()
  lines(c, [[0, FOOT], [SIZE.width, FOOT]], C.white)
  const heading = (((s.heading / D) % 360) + 360) % 360
  for (let v = nearest(heading - 40, 10); v <= heading + 40; v += 5) {
    const x = X + (v - heading) * 7
    if (v % 10) lines(c, [[x, FOOT], [x, FOOT + 8]], C.white)
    else text(c, String((((v / 10) % 36) + 36) % 36 || 36).padStart(2, '0'), x, FOOT + 24, 24, C.white, 'center')
  }
  c.fillStyle = C.dark
  c.fillRect(X - 34, FOOT + 3, 68, 36)
  box(c, X - 34, FOOT + 3, 68, 35, C.white, 3)
  text(c, String(Math.round(heading) % 360).padStart(3, '0'), X, FOOT + 22, 28, C.white, 'center')
  c.restore()
}
function arrow(c: Context, points: number[][]): void {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  c.closePath()
  c.fillStyle = C.white
  c.fill()
}
