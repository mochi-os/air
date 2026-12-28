// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The H125's vehicle and engine display (claude/plans/air-h125.md, The displays at
// work): two screens in one unit, worked by ten keys. The upper shows the engine, the
// lower the rest of the helicopter or one of the pages the pilot calls up.
//
// The dials stand where Airbus's photo of a 2025 aircraft has them, in tenths of a
// millimetre of glass, and the first limitation page as EASA's evaluation report of
// 2012 prints it (page 21). Both limits and what each page holds are that report's and
// the type certificate's. Guessed, since neither shows them: how the power check,
// performance, flight report, maintenance and configuration pages are laid out, the
// order SCROLL runs in, how the last two are entered, and the oil's limits, read off
// the marks on the photo's dials.

export const WIDE = 1106, TALL = 835 // a screen's dots

const INK = { white: '#eef1e6', needle: '#c3d2bd', unit: '#5fe0d6', yellow: '#ece21c', red: '#ff4326', green: '#2fd04a', pale: '#c9f0c4', fuel: '#cf86dc', dark: '#000' }

// ---- what it measures ----

export type Parameter = 'gas' | 'heat' | 'torque'
export interface Reading {
  time: number // s
  date: number // s since 1970, UTC
  grounded: boolean
  gas: number // the gas generator's speed, % of 52,110 rpm
  margin: number // how far that stands from the most it may be in this air, %, + past it
  heat: number // C, at the free turbine's inlet
  torque: number // % of 535 kW at 386 rpm
  turbine: number // the free turbine's speed, %
  rotor: number // rpm
  starting: boolean // the starter turns it
  bleed: boolean // cabin heat or demisting draws on the compressor
  valve: boolean // the compressor's bleed valve stands open
  oil: { heat: number; pressure: number } // C, bar
  bus: number // V
  current: number // A, + from the generator
  fuel: { share: number; mass: number; flow: number } // of the tank; kg; kg/h
  outside: number // C
  height: number // m, by 1013.25 hPa
  weight: number // kg
  spare: { heat: number; torque: number } // in hand of an engine that only just meets its guarantee: C cooler, % more
  failed: readonly Parameter[] // those that give no reading
}

// LIMITS are the certificate's (EASA.R.008 issue 19, page 35) and, for the start, the
// engine's (EASA.E.001, page 13); gas is off the most it may be.
export const LIMITS = {
  torque: { steady: 92.7, most: 100, moment: 104 },
  heat: { steady: 905, most: 949, start: 760, burst: 840 },
  gas: { steady: -4, most: 0, moment: 1 },
  oil: { heat: { least: 0, most: 115 }, pressure: { least: 0.7, low: 1.7, high: 5.8, most: 9.8 } },
  bus: { least: 26, most: 29 },
  fuel: 0.13,
  turn: 60, // the gas generator's speed at which the first limitation page takes over, %
}

// first is where the one dial's needle stands: 10 is the most allowed of whichever
// parameter is nearest to it.
const scaled = (x: number, steady: number, most: number, moment: number, zero: number) => {
  const knee = LIMITS.torque.steady / 10, end = LIMITS.torque.moment / 10
  if (x <= steady) return Math.max(0, (knee * (x - zero)) / (steady - zero))
  if (x <= most) return knee + ((10 - knee) * (x - steady)) / (most - steady)
  return 10 + ((end - 10) * (x - most)) / (moment - most)
}
export const first = (r: Reading): number =>
  Math.max(
    scaled(r.torque, LIMITS.torque.steady, LIMITS.torque.most, LIMITS.torque.moment, 0),
    scaled(r.heat, LIMITS.heat.steady, LIMITS.heat.most, LIMITS.heat.most + 24, 200),
    scaled(r.margin, LIMITS.gas.steady, LIMITS.gas.most, LIMITS.gas.moment, -45)
  )

// hover is the most the helicopter can hold up in still air, kg: Airbus prints 2,370 kg
// at 12,700 ft out of the ground's effect and 14,500 ft in it, and between them a
// turbine's power falls with the air's pressure and faster with its warmth. TOP is what
// the aircraft may weigh, whatever the engine could lift.
export const TOP = { inside: 2370, slung: 2800 }
const air = (height: number, outside: number) => ({ pressure: Math.pow(1 - 2.25577e-5 * height, 5.25588), warmth: (outside + 273.15) / 288.15 })
const reach = (height: number, outside: number) => {
  const a = air(height, outside)
  return a.pressure * Math.pow(a.warmth, -1.53)
}
const HELD = { out: 12700 * 0.3048, in: 14500 * 0.3048 }
export const hover = (height: number, outside: number, effect: 'in' | 'out'): number =>
  Math.min(TOP.slung, (TOP.inside * reach(height, outside)) / reach(HELD[effect], 15 - 0.0065 * HELD[effect]))

// ---- what the unit keeps ----

export type Page = 'vehicle' | 'check' | 'performance' | 'report'
export type Key = 'off_1' | 'off_2' | 'scroll' | 'reset' | 'select' | 'plus' | 'minus' | 'enter' | 'brighter' | 'dimmer'
export const KEYS: readonly Key[] = ['off_1', 'off_2', 'scroll', 'reset', 'select', 'plus', 'minus', 'enter', 'brighter', 'dimmer']

export type Excess = 'torque' | 'heat' | 'gas' | 'start' | 'rotor'
export interface Report {
  number: number
  began: number // s since 1970
  lasted: number // s
  cycles: { gas: number; turbine: number }
  excesses: Partial<Record<Excess, { most: number; lasted: number }>>
}
export interface Check { began: number; gas: number; turbine: number; heat: number; torque: number; height: number; outside: number; spare: { heat: number; torque: number }; good: boolean }
export const MENU = ['FLIGHT REPORT', 'FAILURE', 'OVER LIMIT', 'ENGINE POWER CHECK', 'FUNCTIONAL TESTS', 'DATABASE'] as const
type Item = (typeof MENU)[number]

export interface Kept {
  lit: { upper: boolean; lower: boolean }
  light: number // 0 to 1
  page: Page
  mode: 'flight' | 'maintenance' | 'configuration'
  asked: { mode: 'maintenance' | 'configuration'; until: number } | null // a key held while both screens were off
  line: number // the menu's or a list's
  item: Item | null
  field: 'none' | 'weight' | 'height' | 'outside' // the one + and - change
  entered: { weight: number | null; height: number | null; outside: number | null }
  measuring: { since: number; sums: Omit<Check, 'began' | 'good' | 'spare'> & { spare: { heat: number; torque: number } }; count: number } | null
  checks: Check[] // the last eight, newest first
  flight: { low: number; turn: number; rising: boolean; report: Report } | null // the speed the generator last turned back at, or has reached since
  reports: Report[] // the last 31, newest first
  number: number
  over: Partial<Record<Excess, number>> // since when each stands past its limit
  reported: boolean // the last flight's report has shown itself
}
export const fresh = (): Kept => ({
  lit: { upper: true, lower: true }, light: 1, page: 'vehicle', mode: 'flight', asked: null, line: 0, item: null, field: 'none', entered: { weight: null, height: null, outside: null },
  measuring: null, checks: [], flight: null, reports: [], number: 0, over: {}, reported: true,
})

const CHECKING = 10 // s the power check measures for
const stopped = (r: Reading) => r.grounded && r.gas < 10
const clamp = (x: number, least: number, most: number) => Math.min(most, Math.max(least, x))

// ALLOWED is how long each may stand past its limit before it is written down, s.
const ALLOWED: Record<Excess, number> = { torque: 5, heat: 0, gas: 5, start: 10, rotor: 0 }
const past = (r: Reading): [Excess, number, boolean][] => [
  ['torque', r.torque, r.torque > LIMITS.torque.most],
  ['heat', r.heat, r.gas >= LIMITS.turn && r.heat > LIMITS.heat.most],
  ['gas', r.margin, r.gas >= LIMITS.turn && r.margin > LIMITS.gas.most],
  ['start', r.heat, r.gas < LIMITS.turn && r.heat > LIMITS.heat.start],
  ['rotor', r.rotor, r.rotor > 430],
]
// at once past these, whatever the time
const never = (what: Excess, value: number) => (what === 'torque' && value > LIMITS.torque.moment) || (what === 'start' && value > LIMITS.heat.burst) || (what === 'gas' && value > LIMITS.gas.moment)

// step is a frame gone by with the unit powered.
export function step(k: Kept, r: Reading, seconds: number): void {
  if (k.asked && r.time > k.asked.until) k.asked = null
  if (k.mode !== 'flight' && !stopped(r)) Object.assign(k, { mode: 'flight', item: null, line: 0, page: 'vehicle' })

  // a flight runs from the engine's lighting to the rotor's stop
  if (!k.flight && r.gas > 50) {
    k.number++
    k.flight = { low: 0, turn: 0, rising: true, report: { number: k.number, began: r.date, lasted: 0, cycles: { gas: 0, turbine: 0 }, excesses: {} } }
    k.reported = false
  }
  const f = k.flight
  if (f) {
    f.report.lasted += seconds
    // a run from rest to full speed is one cycle, a swing in flight the part of one that
    // the discs' load, which goes with the speed's square, swings by
    const swing = (low: number, high: number) => Math.pow(clamp((high * high - low * low) / 1e4, 0, 1.1), 2)
    if (f.rising ? r.gas > f.turn : r.gas < f.turn) {
      if (f.rising) f.report.cycles.gas += swing(f.low, r.gas) - swing(f.low, f.turn)
      f.turn = r.gas
    } else if (Math.abs(r.gas - f.turn) > 3) {
      if (!f.rising) f.low = f.turn
      f.rising = !f.rising
      if (f.rising) f.report.cycles.gas += swing(f.low, r.gas)
      f.turn = r.gas
    }
    if (f.report.cycles.turbine === 0 && r.turbine > 85) f.report.cycles.turbine = 1
    for (const [what, value, over] of past(r)) {
      if (!over) {
        delete k.over[what]
        continue
      }
      k.over[what] ??= r.time
      const lasted = r.time - k.over[what]!
      if (lasted >= ALLOWED[what] || never(what, value)) {
        const was = f.report.excesses[what]
        f.report.excesses[what] = { most: Math.max(value, was?.most ?? value), lasted: (was?.lasted ?? 0) + seconds }
      }
    }
    if (r.gas < 10 && r.rotor < 70) {
      k.reports = [f.report, ...k.reports].slice(0, 31)
      k.flight = null
      k.over = {}
    }
  }
  if (!k.flight && !k.reported) Object.assign(k, { reported: true, page: 'report', line: 0 }) // it shows itself

  const m = k.measuring
  if (m) {
    const s = m.sums, n = ++m.count
    for (const what of ['gas', 'turbine', 'heat', 'torque', 'height', 'outside'] as const) s[what] += (r[what] - s[what]) / n
    s.spare = { heat: s.spare.heat + (r.spare.heat - s.spare.heat) / n, torque: s.spare.torque + (r.spare.torque - s.spare.torque) / n }
    if (Math.abs(r.torque - s.torque) > 4 || Math.abs(r.gas - s.gas) > 1.5) k.measuring = { since: r.time, sums: blank(), count: 0 } // it starts again until the engine is steady
    else if (r.time - m.since >= CHECKING) {
      k.checks = [{ ...s, began: r.date, good: s.spare.heat >= 0 && s.spare.torque >= 0 }, ...k.checks].slice(0, 8)
      k.measuring = null
    }
  }
}
const blank = () => ({ gas: 0, turbine: 0, heat: 0, torque: 0, height: 0, outside: 0, spare: { heat: 0, torque: 0 } })

// ---- its keys ----

const PAGES: readonly Page[] = ['vehicle', 'check', 'performance', 'report']
const FIELDS = ['weight', 'height', 'outside'] as const

export function press(k: Kept, r: Reading, key: Key): void {
  const way = key === 'plus' ? 1 : -1
  switch (key) {
    case 'off_1': case 'off_2': {
      const which = key === 'off_1' ? 'upper' : 'lower'
      k.lit[which] = !k.lit[which]
      if (k.lit[which] && k.asked && stopped(r)) Object.assign(k, { mode: k.asked.mode, asked: null, line: 0, item: null, lit: { upper: true, lower: true } })
      else if (!k.lit.upper && !k.lit.lower) Object.assign(k, { mode: 'flight', item: null, line: 0 })
      return
    }
    case 'brighter': case 'dimmer':
      k.light = clamp(k.light + (key === 'brighter' ? 0.1 : -0.1), 0.05, 1)
      return
  }
  if (!k.lit.upper && !k.lit.lower) {
    if (key === 'select') k.asked = { mode: 'maintenance', until: r.time + 5 }
    if (key === 'enter') k.asked = { mode: 'configuration', until: r.time + 5 }
    return
  }
  if (k.mode !== 'flight') {
    const length = k.item ? rows(k, r).length : MENU.length
    if (key === 'plus' || key === 'minus') k.line = clamp(k.line - way, 0, Math.max(0, length - 1))
    else if (key === 'scroll') k.line = (k.line + 1) % Math.max(1, length)
    else if (key === 'enter' && k.mode === 'maintenance' && !k.item) Object.assign(k, { item: MENU[k.line], line: 0 })
    else if (key === 'reset') Object.assign(k, k.item ? { item: null, line: MENU.indexOf(k.item) } : { mode: 'flight', line: 0 })
    return
  }
  if (key === 'scroll') {
    const open = PAGES.filter((p) => p !== 'report' || (stopped(r) && k.reports.length))
    Object.assign(k, { page: open[(open.indexOf(k.page) + 1) % open.length], field: 'none', line: 0, measuring: null })
  } else if (key === 'reset') Object.assign(k, { page: 'vehicle', field: 'none', line: 0, measuring: null, entered: { weight: null, height: null, outside: null } })
  else if (key === 'select') {
    // on the vehicle page only the weight is the pilot's, set in the engine page's box
    if (k.page === 'performance') k.field = FIELDS[(FIELDS.indexOf(k.field as 'weight') + 1) % FIELDS.length]
    else if (k.page === 'vehicle') k.field = k.field === 'none' ? 'weight' : 'none'
  } else if (key === 'enter') {
    if (k.page === 'check') k.measuring = r.gas >= LIMITS.turn && !r.failed.length ? { since: r.time, sums: blank(), count: 0 } : null
    else k.field = 'none'
  } else if (k.page === 'report') k.line = clamp(k.line - way, 0, Math.max(0, k.reports.length - 1))
  else if (k.field === 'weight') k.entered.weight = clamp((k.entered.weight ?? Math.round(r.weight / 10) * 10) + way * 10, 1200, TOP.slung)
  else if (k.field === 'height') k.entered.height = clamp((k.entered.height ?? Math.round(r.height / 30.48) * 30.48) + way * 30.48, -600, 7010)
  else if (k.field === 'outside') k.entered.outside = clamp((k.entered.outside ?? Math.round(r.outside)) + way, -40, 50)
}

// ---- its lettering ----

// STROKES are its square letters, on a grid four wide and six down: x and y in turn,
// a letter's lines apart.
const STROKES: Record<string, number[][]> = {
  0: [[0, 0, 4, 0, 4, 6, 0, 6, 0, 0]], 1: [[1, 0, 2, 0, 2, 6]], 2: [[0, 0, 4, 0, 4, 3, 0, 3, 0, 6, 4, 6]], 3: [[0, 0, 4, 0, 4, 6, 0, 6], [1, 3, 4, 3]], 4: [[0, 0, 0, 3, 4, 3], [4, 0, 4, 6]],
  5: [[4, 0, 0, 0, 0, 3, 4, 3, 4, 6, 0, 6]], 6: [[4, 0, 0, 0, 0, 6, 4, 6, 4, 3, 0, 3]], 7: [[0, 0, 4, 0, 4, 1.5, 2, 4, 2, 6]], 8: [[0, 0, 4, 0, 4, 6, 0, 6, 0, 0], [0, 3, 4, 3]], 9: [[4, 3, 0, 3, 0, 0, 4, 0, 4, 6, 0, 6]],
  A: [[0, 6, 0, 0, 4, 0, 4, 6], [0, 3.4, 4, 3.4]], B: [[0, 0, 3.4, 0, 3.4, 3, 0, 3], [3.4, 3, 4, 3, 4, 6, 0, 6, 0, 0]], C: [[4, 0, 0, 0, 0, 6, 4, 6]], D: [[0, 0, 3, 0, 4, 1, 4, 5, 3, 6, 0, 6, 0, 0]], E: [[4, 0, 0, 0, 0, 6, 4, 6], [0, 3, 3, 3]],
  F: [[4, 0, 0, 0, 0, 6], [0, 3, 3, 3]], G: [[4, 0, 0, 0, 0, 6, 4, 6, 4, 3, 2, 3]], H: [[0, 0, 0, 6], [4, 0, 4, 6], [0, 3, 4, 3]], I: [[1, 0, 3, 0], [2, 0, 2, 6], [1, 6, 3, 6]], J: [[4, 0, 4, 6, 0, 6, 0, 4]],
  K: [[0, 0, 0, 6], [4, 0, 0, 3, 4, 6]], L: [[0, 0, 0, 6, 4, 6]], M: [[0, 6, 0, 0, 2, 2, 4, 0, 4, 6]], N: [[0, 6, 0, 0, 4, 6, 4, 0]], O: [[0, 0, 4, 0, 4, 6, 0, 6, 0, 0]], P: [[0, 6, 0, 0, 4, 0, 4, 3, 0, 3]],
  Q: [[0, 0, 4, 0, 4, 6, 0, 6, 0, 0], [2.4, 4.2, 4, 6]], R: [[0, 6, 0, 0, 4, 0, 4, 3, 0, 3], [2, 3, 4, 6]], S: [[4, 0, 0, 0, 0, 3, 4, 3, 4, 6, 0, 6]], T: [[0, 0, 4, 0], [2, 0, 2, 6]], U: [[0, 0, 0, 6, 4, 6, 4, 0]],
  V: [[0, 0, 2, 6, 4, 0]], W: [[0, 0, 0, 6, 2, 4, 4, 6, 4, 0]], X: [[0, 0, 4, 6], [4, 0, 0, 6]], Y: [[0, 0, 2, 3, 4, 0], [2, 3, 2, 6]], Z: [[0, 0, 4, 0, 0, 6, 4, 6]],
  '+': [[0.6, 3, 3.4, 3], [2, 1.4, 2, 4.6]], '-': [[0.6, 3, 3.4, 3]], '.': [[0, 5.7, 0, 6]], ':': [[1, 1.8, 1, 2.2], [1, 4.4, 1, 4.8]], '/': [[0, 6, 4, 0]], '°': [[0.6, 0, 2.6, 0, 2.6, 2, 0.6, 2, 0.6, 0]],
  '%': [[0, 6, 4, 0], [0, 0, 1.2, 0, 1.2, 1.4, 0, 1.4, 0, 0], [2.8, 4.6, 4, 4.6, 4, 6, 2.8, 6, 2.8, 4.6]], '×': [[0.4, 1.4, 3.6, 4.6], [3.6, 1.4, 0.4, 4.6]], '>': [[0.6, 1, 3.4, 3, 0.6, 5]],
}
const NARROW: Record<string, number> = { '.': 0, 1: 2, ':': 1, I: 3, '°': 2.6 }
const GAP = 1.8

type Context = CanvasRenderingContext2D
export const known = (words: string) => [...words].every((c) => c === ' ' || c in STROKES)
export const long = (words: string, size: number) => ([...words].reduce((sum, c) => sum + (NARROW[c] ?? 4) + GAP, -GAP) * size) / 6

// write puts a line of words down, y its letters' foot.
export function write(c: Context, words: string, x: number, y: number, size: number, colour: string, align: 'left' | 'middle' | 'right' = 'left'): void {
  const u = size / 6
  let at = x - (align === 'left' ? 0 : long(words, size) * (align === 'middle' ? 0.5 : 1))
  c.strokeStyle = colour
  c.lineWidth = Math.max(4, size * 0.17)
  c.lineJoin = 'miter'
  c.lineCap = 'square'
  c.beginPath()
  for (const letter of words) {
    for (const line of STROKES[letter] ?? []) for (let i = 0; i < line.length; i += 2) c[i ? 'lineTo' : 'moveTo'](at + line[i] * u, y - size + line[i + 1] * u)
    at += ((NARROW[letter] ?? 4) + GAP) * u
  }
  c.stroke()
}
// value is a figure and its unit after it, the unit smaller and its foot on the same line.
function value(c: Context, figure: string, unit: string, x: number, y: number, size: number, colour = INK.white, bar: string | null = null): void {
  write(c, figure, x, y, size, colour, 'right')
  if (unit) write(c, unit, x + size * 0.44, y, size * 0.72, INK.unit)
  if (bar) line(c, x - long(figure, size) - 3, y + 17, x + 6, y + 17, bar, 13)
}

// ---- its drawing ----

function line(c: Context, x0: number, y0: number, x1: number, y1: number, colour: string, width = 5): void {
  c.strokeStyle = colour
  c.lineWidth = width
  c.lineCap = 'butt'
  c.beginPath()
  c.moveTo(x0, y0)
  c.lineTo(x1, y1)
  c.stroke()
}
function box(c: Context, x: number, y: number, w: number, h: number, colour: string, width = 5): void {
  c.strokeStyle = colour
  c.lineWidth = width
  c.lineJoin = 'miter'
  c.strokeRect(x, y, w, h)
}

const D = Math.PI / 180
// Dial is one scale: its middle and radius, and where each value stands, degrees
// clockwise from straight up.
interface Dial { x: number; y: number; radius: number; at: [number, number][] }
export function angle(d: Pick<Dial, 'at'>, v: number): number {
  const p = d.at
  if (v <= p[0][0]) return p[0][1]
  for (let i = 1; i < p.length; i++) if (v <= p[i][0]) return p[i - 1][1] + ((p[i][1] - p[i - 1][1]) * (v - p[i - 1][0])) / (p[i][0] - p[i - 1][0])
  return p[p.length - 1][1]
}
const spot = (d: Dial, degrees: number, radius: number): [number, number] => [d.x + radius * Math.sin(degrees * D), d.y - radius * Math.cos(degrees * D)]
function arc(c: Context, d: Dial, from: number, to: number, colour: string, width = 6, out = 0): void {
  c.strokeStyle = colour
  c.lineWidth = width
  c.lineCap = 'butt'
  c.beginPath()
  c.arc(d.x, d.y, d.radius + out, (angle(d, from) - 90) * D, (angle(d, to) - 90) * D)
  c.stroke()
}
function tick(c: Context, d: Dial, v: number, inside: number, outside = 0, colour = INK.white, width = 7): void {
  const a = angle(d, v)
  line(c, ...spot(d, a, d.radius - inside), ...spot(d, a, d.radius + outside), colour, width)
}
// mark is a limit held a moment: a triangle outside the scale, its point to it.
function mark(c: Context, d: Dial, v: number): void {
  const a = angle(d, v), wide = 1150 / d.radius
  c.fillStyle = INK.red
  c.beginPath()
  c.moveTo(...spot(d, a, d.radius + 8))
  c.lineTo(...spot(d, a - wide, d.radius + 36))
  c.lineTo(...spot(d, a + wide, d.radius + 36))
  c.closePath()
  c.fill()
}
// needle is pointed at the scale and blunt toward the middle; one from the middle, the
// first limitation's, is a plain bar.
function needle(c: Context, d: Dial, v: number, from: number, colour = INK.needle): void {
  const a = angle(d, v), s = Math.sin(a * D), k = Math.cos(a * D), half = 14
  const at = (r: number, side: number): [number, number] => [d.x + r * s + side * k, d.y - r * k + side * s]
  c.fillStyle = colour
  c.beginPath()
  c.moveTo(...at(d.radius - 2, 0))
  c.lineTo(...at(d.radius - 48, half))
  c.lineTo(...at(from, half))
  c.lineTo(...at(from, -half))
  c.lineTo(...at(d.radius - 48, -half))
  c.closePath()
  c.fill()
}

const HEAT: Dial = { x: 611, y: 440, radius: 372, at: [[0, -61.2], [300, -46.1], [1000, 61]] }
const TORQUE: Dial = { x: 422, y: 553, radius: 195, at: [[0, -109.4], [110, 82]] }
const GAS: Dial = { x: 855, y: 557, radius: 200, at: [[-10.35, -79.2], [6.65, 101]] }
const FIRST: Dial = { x: 532, y: 425, radius: 300, at: [[0, -120], [12, 120]] }
const WARM: Dial = { x: 281, y: 258, radius: 191, at: [[-8, -77], [22, -42], [130, 81.5]] }
const PRESS: Dial = { x: 835, y: 270, radius: 200, at: [[-0.3, -80], [0, -75], [10, 81.5]] }

const signed = (x: number, digits = 0) => (x < 0 ? '-' : '+') + Math.abs(x).toFixed(digits) // i18n-format-ok: the unit writes its own figures
const figure = (x: number, digits = 0) => (Math.abs(x) < 0.5 / 10 ** digits ? 0 : x).toFixed(digits) // i18n-format-ok: the unit writes its own figures

// fuel, the message box and the outside air frame every engine page.
function frame(c: Context, k: Kept, r: Reading, message: string): void {
  // the bar, a tenth of the tank a mark
  const top = 137, foot = 660, part = (foot - top) / 10, full = clamp(r.fuel.share, 0, 1) * 10
  c.fillStyle = INK.fuel
  c.fillRect(62, foot - part * full, 34, part * full)
  box(c, 60, top, 37, foot - top, INK.white)
  for (let i = 0; i <= 10; i++) line(c, 97, foot - part * i, i % 5 ? 110 : 118, foot - part * i, INK.white, i % 5 ? 4 : 6)
  line(c, 95, foot, 95, foot - part * LIMITS.fuel * 10, INK.yellow, 18)
  write(c, '10', 136, 168, 32, INK.white)
  write(c, '5', 126, 416, 32, INK.white)
  write(c, '0', 121, 664, 32, INK.white)
  line(c, 214, 52, 214, 660, INK.white, 7)
  line(c, 208, 660, 1076, 660, INK.white, 7)
  line(c, 284, 660, 284, 802, INK.white, 7)
  line(c, 803, 660, 803, 802, INK.white, 7)
  const low = r.fuel.share < LIMITS.fuel
  write(c, 'FUELQTY', 38, 724, 36, low ? INK.yellow : INK.white)
  value(c, figure(r.fuel.mass), 'KG', 164, 790, 44, INK.white, low ? INK.yellow : null)
  write(c, 'OAT', 948, 716, 36, INK.white, 'middle')
  value(c, signed(r.outside, 1), '°C', 1002, 784, 44)

  if (k.field === 'weight') {
    box(c, 302, 676, 484, 118, INK.unit, 7)
    write(c, 'AUW', 318, 728, 36, INK.white)
    value(c, figure(k.entered.weight ?? r.weight), 'KG', 656, 728, 36)
  } else if (message) write(c, message, 543, 746, 36, INK.yellow, 'middle')
  if (r.bleed) {
    box(c, 240, 62, 82, 50, INK.white, 5)
    write(c, 'P2', 281, 104, 34, INK.white, 'middle')
  }
  if (r.valve) {
    // the compressor's bleed valve open: a green flag with pale stripes
    c.fillStyle = INK.green
    c.fillRect(344, 62, 78, 48)
    for (const x of [348, 374, 400]) {
      c.fillStyle = INK.pale
      c.beginPath()
      c.moveTo(x, 110); c.lineTo(x + 9, 110); c.lineTo(x + 24, 62); c.lineTo(x + 15, 62)
      c.closePath()
      c.fill()
    }
  }
}

const colour = (over: number, steady: number, most: number) => (over > most ? INK.red : over > steady ? INK.yellow : null)

// three is the page of the three parameters, each on its own scale.
function three(c: Context, k: Kept, r: Reading, message: string): void {
  frame(c, k, r, message)
  const lost = (what: Parameter) => r.failed.includes(what), start = r.gas < LIMITS.turn
  arc(c, HEAT, 300, 1000, INK.white)
  c.setLineDash([26, 14])
  arc(c, HEAT, 0, 300, INK.white)
  c.setLineDash([])
  for (const v of [300, 400, 500, 600, 700, 800, 900]) tick(c, HEAT, v, 36, 0, INK.white, v === 600 ? 18 : 9)
  tick(c, HEAT, 1000, 38)
  const hot = start ? LIMITS.heat.start : LIMITS.heat.most
  if (!start) arc(c, HEAT, LIMITS.heat.steady, LIMITS.heat.most, INK.yellow, 15, 9)
  tick(c, HEAT, hot, 38, 14, INK.red, 13)
  mark(c, HEAT, start ? LIMITS.heat.burst : LIMITS.heat.most + 24)
  for (const [v, x, y] of [[0, 305, 324], [3, 386, 234], [5, 523, 162], [7, 698, 160], [9, 825, 226]]) write(c, String(v), x, y, 32, INK.white, 'middle')
  write(c, '×100', 834, 318, 32, INK.unit)
  write(c, 'TOT', 618, 291, 36, lost('heat') ? INK.yellow : INK.white, 'middle')
  if (!lost('heat')) {
    needle(c, HEAT, r.heat, 214)
    value(c, figure(r.heat), '°C', 686, 348, 44, INK.white, colour(r.heat, start ? hot : LIMITS.heat.steady, hot))
  }

  arc(c, TORQUE, 0, 110, INK.white)
  for (let v = 0; v <= 110; v += 10) tick(c, TORQUE, v, 26)
  arc(c, TORQUE, LIMITS.torque.steady, LIMITS.torque.most, INK.yellow, 17, 7)
  tick(c, TORQUE, LIMITS.torque.most, 24, 16, INK.red, 13)
  mark(c, TORQUE, LIMITS.torque.moment)
  if (!lost('torque')) needle(c, TORQUE, r.torque, 22)
  write(c, 'TRQ', 442, 583, 36, lost('torque') ? INK.yellow : INK.white, 'middle')
  if (!lost('torque')) value(c, figure(r.torque, 1), '%', 526, 636, 44, INK.white, colour(r.torque, LIMITS.torque.steady, LIMITS.torque.most))

  arc(c, GAS, -10.35, 6.65, INK.white)
  for (let v = -10; v <= 6; v++) tick(c, GAS, v, v % 5 ? 20 : 34)
  arc(c, GAS, LIMITS.gas.steady, LIMITS.gas.most, INK.yellow, 17, 9)
  tick(c, GAS, LIMITS.gas.most, 24, 16, INK.red, 13)
  mark(c, GAS, LIMITS.gas.moment)
  if (!lost('gas')) needle(c, GAS, r.margin, 26)
  write(c, 'N1', 856, 580, 36, lost('gas') ? INK.yellow : INK.white, 'middle')
  if (!lost('gas')) value(c, figure(r.gas, 1), '%', 934, 634, 44, INK.white, start ? null : colour(r.margin, LIMITS.gas.steady, LIMITS.gas.most))
}

// one is the first limitation page: the parameter nearest its limit moves the needle,
// and all three stand beside it in figures.
function one(c: Context, k: Kept, r: Reading, message: string): void {
  frame(c, k, r, message)
  arc(c, FIRST, 0, 12, INK.white)
  for (let v = 0; v <= 12; v++) {
    tick(c, FIRST, v, 34)
    if (v < 12) write(c, String(v), ...(([x, y]) => [x, y + 16] as const)(spot(FIRST, angle(FIRST, v), FIRST.radius - 66)), 34, INK.white, 'middle')
  }
  arc(c, FIRST, LIMITS.torque.steady / 10, 10, INK.yellow, 17, 7)
  tick(c, FIRST, 10, 26, 16, INK.red, 13)
  mark(c, FIRST, LIMITS.torque.moment / 10)
  const a = angle(FIRST, clamp(first(r), 0, 12))
  line(c, ...spot(FIRST, a, 0), ...spot(FIRST, a, FIRST.radius - 40), INK.needle, 24)
  write(c, 'FLI', 532, 580, 40, INK.white, 'middle')
  const all: [string, string, string, number, string | null][] = [
    ['N1', figure(r.gas, 1), '%', 130, colour(r.margin, LIMITS.gas.steady, LIMITS.gas.most)],
    ['TOT', figure(r.heat), '°C', 325, colour(r.heat, LIMITS.heat.steady, LIMITS.heat.most)],
    ['TRQ', figure(r.torque, 1), '%', 520, colour(r.torque, LIMITS.torque.steady, LIMITS.torque.most)],
  ]
  for (const [name, words, unit, y, bar] of all) {
    write(c, name, 990, y, 36, INK.white, 'middle')
    value(c, words, unit, 1018, y + 58, 44, INK.white, bar)
  }
}

// vehicle is the rest of the helicopter.
function vehicle(c: Context, r: Reading): void {
  const o = LIMITS.oil
  write(c, 'ENG OIL', 558, 94, 36, INK.white, 'middle')
  arc(c, WARM, -8, 130, INK.white)
  arc(c, WARM, -8, o.heat.least, INK.yellow, 20)
  tick(c, WARM, o.heat.most, 30, 30, INK.red, 11)
  needle(c, WARM, clamp(r.oil.heat, -8, 130), 12)
  write(c, 'TEMP', 272, 313, 36, INK.white, 'middle')
  value(c, figure(r.oil.heat), '°C', 314, 370, 44, INK.white, r.oil.heat > o.heat.most ? INK.red : r.oil.heat < o.heat.least ? INK.yellow : null)
  arc(c, PRESS, -0.3, 10, INK.white)
  arc(c, PRESS, o.pressure.least, o.pressure.low, INK.yellow, 20)
  arc(c, PRESS, o.pressure.high, o.pressure.most, INK.yellow, 17)
  tick(c, PRESS, o.pressure.least, 22, 22, INK.red, 12)
  tick(c, PRESS, o.pressure.most, 32, 32, INK.red, 12)
  needle(c, PRESS, clamp(r.oil.pressure, 0, 10), 24)
  write(c, 'PRESS', 831, 320, 36, INK.white, 'middle')
  const p = r.oil.pressure, danger = p < o.pressure.least || p > o.pressure.most, care = p < o.pressure.low || p > o.pressure.high
  value(c, figure(p, 1), 'BAR', 868, 376, 44, INK.white, danger ? INK.red : care ? INK.yellow : null)
  line(c, 50, 400, 1076, 400, INK.white, 7)

  write(c, 'U/BUS', 352, 476, 36, INK.white, 'middle')
  value(c, figure(r.bus, 1), 'V', 414, 570, 44, INK.white, r.bus < LIMITS.bus.least || r.bus > LIMITS.bus.most ? INK.yellow : null)
  write(c, 'I/GEN', 757, 480, 36, INK.white, 'middle')
  value(c, signed(r.current), 'A', 820, 578, 44)
  line(c, 50, 649, 1076, 649, INK.white, 7)
  line(c, 289, 649, 289, 790, INK.white, 7)
  line(c, 806, 649, 806, 790, INK.white, 7)
  write(c, 'FF', 44, 706, 34, INK.white)
  write(c, 'KG/H', 126, 706, 30, INK.unit)
  value(c, figure(r.fuel.flow), '', 206, 774, 44)
  write(c, 'END', 936, 718, 36, INK.white, 'middle')
  if (r.fuel.flow > 5) {
    const minutes = Math.min(599, Math.floor((r.fuel.mass / r.fuel.flow) * 60))
    write(c, String(Math.floor(minutes / 60)), 868, 780, 40, INK.white, 'right')
    write(c, 'H', 880, 780, 28, INK.unit)
    write(c, String(minutes % 60).padStart(2, '0'), 978, 780, 40, INK.white, 'right')
    write(c, 'MN', 992, 780, 28, INK.unit)
  }
}

// list is a page of lines: a name at the left, a figure and its unit at the right.
type Row = [string, string, string?, string?] // the last its colour
function list(c: Context, title: string, all: readonly Row[], foot: string, chosen = -1, ink = INK.yellow): void {
  write(c, title, WIDE / 2, 82, 38, INK.white, 'middle')
  line(c, 40, 108, 1066, 108, INK.white, 6)
  const page = 8, from = Math.max(0, Math.min(chosen - page + 1, all.length - page))
  all.slice(from, from + page).forEach(([name, words, unit, tint], i) => {
    const y = 180 + i * 66
    if (from + i === chosen) write(c, '>', 40, y, 34, INK.unit)
    write(c, name, 84, y, 34, INK.white)
    if (words) write(c, words, 900, y, 34, tint ?? INK.white, 'right')
    if (unit) write(c, unit, 916, y, 26, INK.unit)
  })
  line(c, 40, 718, 1066, 718, INK.white, 6)
  if (foot) write(c, foot, WIDE / 2, 776, 32, ink, 'middle')
}
const two = (x: number) => String(Math.floor(x)).padStart(2, '0')
const time = (s: number) => `${Math.floor(s / 3600)}:${two((s / 60) % 60)}`
const day = (s: number) => new Date(s * 1000).toISOString().slice(2, 10).split('-').reverse().join('/')
const OVER: Record<Excess, [string, string, number]> = { torque: ['TRQ', '%', 1], heat: ['TOT', '°C', 0], gas: ['DELTA N1', '%', 1], start: ['TOT START', '°C', 0], rotor: ['NR', 'RPM', 0] }

function told(r: Report | undefined): Row[] {
  if (!r) return [['NO FLIGHT', '']]
  const over = Object.entries(r.excesses) as [Excess, { most: number; lasted: number }][]
  return [
    ['FLIGHT', String(r.number)], ['DATE', day(r.began)], ['DURATION', time(r.lasted), 'H:MN'], ['N1 CYCLES', figure(r.cycles.gas, 2)], ['N2 CYCLES', figure(r.cycles.turbine, 2)],
    ['FAILURE', 'NONE'], ['OVER LIMIT', over.length ? over.map(([what]) => OVER[what][0]).join(' ') : 'NONE', '', over.length ? INK.red : INK.white],
  ]
}
const checked = (x: Check): Row[] => [
  ['N1', figure(x.gas, 1), '%'], ['N2', figure(x.turbine, 1), '%'], ['TOT', figure(x.heat), '°C'], ['TRQ', figure(x.torque, 1), '%'], ['ZP', figure(x.height / 0.3048), 'FT'], ['OAT', signed(x.outside, 1), '°C'],
  ['TOT MARGIN', signed(-x.spare.heat), '°C', x.spare.heat < 0 ? INK.yellow : INK.white], ['TRQ MARGIN', signed(x.spare.torque, 1), '%', x.spare.torque < 0 ? INK.yellow : INK.white],
]

// rows are what a page of the maintenance menu lists.
function rows(k: Kept, r: Reading): Row[] {
  switch (k.item) {
    case 'FLIGHT REPORT': return k.reports.length ? k.reports.map((x) => [`${x.number} ${day(x.began)}`, time(x.lasted), 'H:MN']) : [['NO FLIGHT', '']]
    case 'FAILURE': return r.failed.length ? r.failed.map((what) => [{ gas: 'N1', heat: 'TOT', torque: 'TRQ' }[what], 'FAILED', '', INK.yellow]) : [['NO FAILURE', '']]
    case 'OVER LIMIT': {
      const all = k.reports.flatMap((x) => (Object.entries(x.excesses) as [Excess, { most: number; lasted: number }][]).map(([what, e]): Row => [`${x.number} ${OVER[what][0]} ${figure(e.lasted)} S`, figure(e.most, OVER[what][2]), OVER[what][1]]))
      return all.length ? all : [['NO OVER LIMIT', '']]
    }
    case 'ENGINE POWER CHECK': return k.checks.length ? k.checks.map((x) => [`${day(x.began)} ${signed(-x.spare.heat)}°C ${signed(x.spare.torque, 1)}%`, x.good ? 'GOOD' : 'BAD', '', x.good ? INK.white : INK.yellow]) : [['NO CHECK', '']]
    case 'FUNCTIONAL TESTS': return [['LANE 1', 'GOOD'], ['LANE 2', 'GOOD'], ['SCREENS', 'GOOD'], ['KEYS', 'GOOD'], ['CLOCK', new Date(r.date * 1000).toISOString().slice(11, 16), 'UTC']]
    default: return [['FLIGHTS', String(k.reports.length), '/31'], ['POWER CHECKS', String(k.checks.length), '/8']]
  }
}
const SETTINGS: Row[] = [['AIRCRAFT', 'AS350 B3'], ['ENGINE', 'ARRIEL 2D'], ['HYDRAULICS', 'DUAL'], ['FUEL', 'KG'], ['FUEL FLOW', 'KG/H'], ['OIL PRESSURE', 'BAR'], ['TEMPERATURE', '°C'], ['FUEL FLOW METER', 'YES']]

// message is the caution the unit gives of itself, for the engine page's box.
export function message(k: Kept, r: Reading): string {
  if (r.failed.length && r.gas >= LIMITS.turn) return 'FLI FAILED'
  if (Object.keys(k.over).length && r.gas >= LIMITS.turn) return 'LIMIT'
  return ''
}
export const showing = (r: Reading): 'three' | 'one' => (r.gas >= LIMITS.turn && !r.failed.length ? 'one' : 'three')

function clear(c: Context): void {
  c.fillStyle = INK.dark
  c.fillRect(0, 0, WIDE, TALL)
  c.setLineDash([])
}

// upper and lower draw the two screens. With one switched off the engine keeps a screen:
// its three scales move to the lower, since the first limitation page is the upper's own.
// menu is what stands on the upper screen on the ground's two modes, or on the lower where the upper is off.
function menu(c: Context, k: Kept): void {
  if (k.mode === 'maintenance') list(c, 'MAINTENANCE', MENU.map((name): Row => [name, '']), '', k.item ? MENU.indexOf(k.item) : k.line)
  else list(c, 'CONFIGURATION', SETTINGS, '')
}
export function upper(c: Context, k: Kept, r: Reading): void {
  clear(c)
  if (!k.lit.upper) return
  if (k.mode !== 'flight') menu(c, k)
  else if (showing(r) === 'one') one(c, k, r, message(k, r))
  else three(c, k, r, message(k, r))
}
export function lower(c: Context, k: Kept, r: Reading): void {
  clear(c)
  if (!k.lit.lower) return
  if (k.mode !== 'flight') {
    if (k.mode === 'maintenance' && k.item) list(c, k.item, rows(k, r), '', k.line)
    else if (!k.lit.upper) menu(c, k)
    return
  }
  if (!k.lit.upper) return three(c, k, r, 'FLI FAILED')
  const weight = k.entered.weight ?? r.weight, height = k.entered.height ?? r.height, outside = k.entered.outside ?? r.outside
  switch (k.page) {
    case 'vehicle': return vehicle(c, r)
    case 'check': {
      const last = k.checks[0], m = k.measuring
      if (m) return list(c, 'ENGINE POWER CHECK', checked({ ...m.sums, began: 0, good: true }).slice(0, 6), `WAIT ${Math.max(0, Math.ceil(CHECKING - (r.time - m.since)))} S`)
      if (last) return list(c, 'ENGINE POWER CHECK', checked(last), last.good ? 'GOOD' : 'BAD', -1, last.good ? INK.white : INK.yellow)
      return list(c, 'ENGINE POWER CHECK', checked({ ...r, began: 0, good: true }).slice(0, 6), 'ENTER TO START')
    }
    case 'performance': {
      const inside = hover(height, outside, 'in'), out = hover(height, outside, 'out')
      const each: Row[] = [
        ['AUW', figure(weight), 'KG', k.field === 'weight' ? INK.unit : undefined], ['ZP', figure(height / 0.3048), 'FT', k.field === 'height' ? INK.unit : undefined], ['OAT', signed(outside), '°C', k.field === 'outside' ? INK.unit : undefined],
        ['MAX TOW IGE', figure(inside), 'KG', weight > inside ? INK.red : undefined], ['MAX TOW OGE', figure(out), 'KG', weight > out ? INK.red : undefined],
        ['MARGIN IGE', signed(inside - weight), 'KG'], ['MARGIN OGE', signed(out - weight), 'KG'],
      ]
      return list(c, 'PERFORMANCE', each, '', k.field === 'none' ? -1 : FIELDS.indexOf(k.field))
    }
    case 'report': return list(c, 'FLIGHT REPORT', told(k.reports[k.line]), '')
  }
}
