// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The H125's warning panel and its rotor speed gauge (claude/plans/air-h125.md, The
// displays at work), both read off Airbus's photo of a 2025 aircraft. The panel's dark
// windows take the captions EASA's evaluation report of 2012 (page 20) prints for the
// same four rows, but for its P2 OVHT, which that report gives to another helicopter;
// the lit ones in the photo stand where that has them.
import { FONT } from './garmin/draw'

type Context = CanvasRenderingContext2D
const D = Math.PI / 180

// ---- the warning panel ----

export type Window =
  | 'fuel' | 'generator' | 'pitot' | 'gearbox_heat' | 'engine_chip' | 'servo' | 'engine_pressure' | 'engine_fire'
  | 'fuel_pressure' | 'battery' | 'horn' | 'gearbox_chip' | 'hydraulics_1' | 'gearbox_pressure' | 'battery_heat'
  | 'fuel_filter' | 'door' | 'governor' | 'tail_chip' | 'hydraulics_2' | 'governor_failed' | 'light' | 'twist'

// PANEL is its windows, a row at a time from the top.
export const PANEL: readonly (readonly (readonly [Window, string] | null)[])[] = [
  [['fuel', 'FUEL'], ['generator', 'GENE'], ['pitot', 'PITOT'], ['gearbox_heat', 'MGB TEMP'], ['engine_chip', 'ENG CHIP'], ['servo', 'SERVO'], ['engine_pressure', 'ENG P'], ['engine_fire', 'ENG FIRE']],
  [['fuel_pressure', 'FUEL P'], ['battery', 'BATT'], ['horn', 'HORN'], null, ['gearbox_chip', 'MGB CHIP'], ['hydraulics_1', 'HYD1'], ['gearbox_pressure', 'MGB P'], ['battery_heat', 'BATT TEMP']],
  [['fuel_filter', 'FUEL FILT'], null, ['door', 'DOOR'], ['governor', 'GOV'], ['tail_chip', 'TGB CHIP'], ['hydraulics_2', 'HYD2'], null, ['governor_failed', 'GOV']],
  [null, null, ['light', 'INST LIGHT'], null, null, null, null, ['twist', 'TWT GRIP']],
]
export const WINDOWS = PANEL.flat().flatMap((w) => (w ? [w[0]] : []))
// RED are the ones that ask for the pilot at once, and strike the gong as they light.
export const RED: ReadonlySet<Window> = new Set(['engine_pressure', 'engine_fire', 'gearbox_pressure', 'battery_heat', 'governor_failed', 'twist'])

// The glass runs from the first window's outer edge to the last's, 121 mm by 53.6, and
// the block's bars hide it between them; the windows' middles are tools/h125
// fittings.json's, in mm across and up the panel.
const EACH = 12 // dots a mm
export const GLASS = { width: 1452, height: 643 }
const COLUMNS = [233, 248.5, 264, 279.5, 295, 310.2, 325.7, 341.2], ROWS = [62.5, 47.5, 33, 18.5]
const across = (i: number) => (COLUMNS[i] - COLUMNS[0] + 6.4) * EACH
const down = (j: number) => (ROWS[0] - ROWS[j] + 4.8) * EACH

export function warnings(c: Context, lit: ReadonlySet<Window>, night: boolean): void {
  c.fillStyle = '#05070a'
  c.fillRect(0, 0, GLASS.width, GLASS.height)
  c.textAlign = 'center'
  c.textBaseline = 'middle'
  PANEL.forEach((row, j) => row.forEach((w, i) => {
    if (!w || !lit.has(w[0])) return
    const red = RED.has(w[0]), lines = w[1].split(' ')
    c.save()
    c.translate(across(i), down(j))
    c.globalAlpha = night ? 0.45 : 1
    c.font = `600 53px ${FONT}`
    // the letters glow through the glass round them
    for (const [wide, tint] of [[14, red ? 'rgba(210, 10, 40, 0.28)' : 'rgba(230, 130, 0, 0.2)'], [0, red ? '#ffc9cf' : '#ffe06a']] as const) {
      lines.forEach((word, k) => {
        c.save()
        c.translate(0, (k - (lines.length - 1) / 2) * 50 - (lines.length === 1 ? 12 : 0))
        c.scale(0.86, 1)
        c.lineJoin = 'round'
        if (wide) {
          c.strokeStyle = tint
          c.lineWidth = wide
          c.strokeText(word, 0, 0)
        } else {
          c.strokeStyle = red ? '#ff2f4a' : '#ffb51e'
          c.lineWidth = 5
          c.strokeText(word, 0, 0)
          c.fillStyle = tint
          c.fillText(word, 0, 0)
        }
        c.restore()
      })
    }
    c.restore()
  }))
}

// ---- the rotor's and the free turbine's speeds ----

export const GAUGE = 700 // dots across a face 50 mm wide
const MIDDLE = GAUGE / 2
// SCALE is where each speed stands, rpm and degrees clockwise from straight up: slow
// ones close together, and 1.67 degrees to each rpm from 350.
const SCALE = [[170, -71], [300, -25], [320, -8.5], [350, 16], [400, 99.5], [460, 199.5]]
export function stands(rpm: number): number {
  const v = Math.min(460, Math.max(170, rpm))
  const i = Math.max(1, SCALE.findIndex(([at]) => v <= at))
  const [a, b] = [SCALE[i - 1], SCALE[i]]
  return a[1] + ((b[1] - a[1]) * (v - a[0])) / (b[0] - a[0])
}
// LIMITS are the certificate's (EASA.R.008): with power 375 to 405 rpm, without it 320
// to 430. The turbine's are read off the card.
export const LIMITS = { power: [375, 405], glide: [320, 430], turbine: [367, 412], most: 440 }
export const RATED = 386 // rpm of the rotor at the free turbine's 100%

const INNER = 208, OUTER = 305
const spot = (degrees: number, radius: number): [number, number] => [MIDDLE + radius * Math.sin(degrees * D), MIDDLE - radius * Math.cos(degrees * D)]
function band(c: Context, from: number, to: number, radius: number, colour: string, width = 18): void {
  c.strokeStyle = colour
  c.lineWidth = width
  c.lineCap = 'butt'
  c.beginPath()
  c.arc(MIDDLE, MIDDLE, radius, (stands(from) - 90) * D, (stands(to) - 90) * D)
  c.stroke()
}
function stripe(c: Context, degrees: number, from: number, to: number, colour: string, width: number): void {
  c.strokeStyle = colour
  c.lineWidth = width
  c.lineCap = 'butt'
  c.beginPath()
  c.moveTo(...spot(degrees, from))
  c.lineTo(...spot(degrees, to))
  c.stroke()
}
function pointer(c: Context, degrees: number, tip: number, foot: number, half: number, colour: string): void {
  c.fillStyle = colour
  c.beginPath()
  c.moveTo(...spot(degrees, tip))
  c.lineTo(...spot(degrees - half, foot))
  c.lineTo(...spot(degrees + half, foot))
  c.closePath()
  c.fill()
}

// SEGMENTS are a figure's seven, by the letters every maker gives them.
const SEGMENTS = ['abcdef', 'bc', 'abged', 'abgcd', 'fgbc', 'afgcd', 'afgedc', 'abc', 'abcdefg', 'abcdfg']
const BARS: Record<string, [number, number, number, number]> = { a: [0, 0, 1, 0], b: [1, 0, 1, 1], c: [1, 1, 1, 2], d: [0, 2, 1, 2], e: [0, 1, 0, 2], f: [0, 0, 0, 1], g: [0, 1, 1, 1] }
function digits(c: Context, words: string, right: number, foot: number, colour: string): void {
  const wide = 34, high = 37
  c.strokeStyle = colour
  c.lineWidth = 11
  c.lineCap = 'round'
  c.beginPath()
  ;[...words].reverse().forEach((figure, k) => {
    const x = right - wide - k * (wide + 24), y = foot - high * 2
    for (const s of SEGMENTS[Number(figure)] ?? '') {
      const [x0, y0, x1, y1] = BARS[s], dx = Math.sign(x1 - x0) * 5, dy = Math.sign(y1 - y0) * 5
      c.moveTo(x + x0 * wide + dx, y + y0 * high + dy)
      c.lineTo(x + x1 * wide - dx, y + y1 * high - dy)
    }
  })
  c.stroke()
}

// gauge is the instrument: the rotor's speed on the inner scale and in figures, the free
// turbine's on the outer. test, its knob turned, lights every figure.
export function gauge(c: Context, rotor: number, turbine: number, lit: boolean, test: boolean): void {
  c.fillStyle = '#030406'
  c.fillRect(0, 0, GAUGE, GAUGE)
  if (!lit) return
  band(c, LIMITS.glide[0], LIMITS.power[0], INNER, '#d8d322')
  band(c, LIMITS.power[0], LIMITS.power[1], INNER, '#25c638')
  band(c, LIMITS.power[1], LIMITS.glide[1], INNER, '#d8d322')
  band(c, LIMITS.turbine[0], LIMITS.turbine[1], OUTER, '#25c638', 20)
  for (const v of LIMITS.glide) stripe(c, stands(v), INNER - 22, INNER + 12, '#e0261c', 9)
  for (const v of LIMITS.turbine) stripe(c, stands(v), OUTER - 14, OUTER + 14, '#e0261c', 9)
  pointer(c, stands(LIMITS.most), OUTER - 14, OUTER + 14, 2.4, '#e0261c')
  const white = '#eef0ea'
  for (const v of [170, 213, 257, 300]) stripe(c, stands(v), INNER + 4, INNER + 18, white, 6)
  for (let v = 330; v <= 460; v += 10) if (v !== LIMITS.glide[1]) stripe(c, stands(v), INNER - (v % 50 ? 24 : 48), INNER - 10, white, v % 50 ? 5 : 7)
  c.fillStyle = white
  c.textAlign = 'center'
  c.textBaseline = 'middle'
  const word = (text: string, x: number, y: number, size: number, narrow = 0.86, align: 'center' | 'left' = 'center') => {
    c.save()
    c.translate(x, y)
    c.scale(narrow, 1)
    c.textAlign = align
    c.font = `500 ${size}px ${FONT}`
    c.fillText(text, 0, 0)
    c.restore()
  }
  word('170', 196, 277, 36)
  word('300', 268, 190, 36)
  word('350', 393, 238, 54)
  word('400', 446, 374, 54)
  word('450', 349, 478, 54)
  word('NR', 94, 344, 56, 0.86, 'left')
  word('(RPM)', 174, 348, 38, 0.9, 'left')
  word('NR', 170, 552, 54, 0.86, 'left')
  word('N2', 170, 612, 54, 0.86, 'left')
  digits(c, test ? '888' : String(Math.min(999, Math.max(0, Math.round(rotor)))), 290, 462, '#a58bff')
  if (rotor < 170 && !test) pointer(c, stands(170), INNER, INNER - 17, 2.6, white) // parked
  else pointer(c, stands(test ? 460 : rotor), INNER - 14, INNER - 62, 5, white)
  const free = (turbine * RATED) / 100
  if (free >= 170 || test) pointer(c, stands(test ? 460 : free), OUTER - 14, OUTER - 62, 3.4, white)
}
