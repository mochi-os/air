// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The engine strip down the left of the Perspective Touch+'s map display, and
// the four pictures of the aircraft's systems its panes show. Places are the
// dots of the pilot's guide's own captures (190-02955-03 Rev A, pages 142 and
// 151 to 155), each drawn to the size asked for. Pure.

import { type Context } from '../garmin/map'
import { type Flight, type Gauge, type Name, type Profile } from './flight'
import { box, clamp, clock, decimals, fahrenheit, figure, FOOT, GALLON, INCH, INK, line, MILE, POUND, PSI, shape, width, within, write } from './paint'

// reading is every gauge's figures, in the units they are lettered in.
export function reading(f: Flight, p: Profile): Record<Name, number[]> {
  const gallons = (kg: number) => kg / p.density / GALLON
  const heads = f.engine.heads.map(fahrenheit), exhaust = f.engine.exhaust.map(fahrenheit)
  return {
    power: [f.engine.power * 100],
    flow: [gallons(f.engine.flow) * 3600],
    manifold: [f.engine.manifold / INCH],
    speed: [(f.engine.speed * 30) / Math.PI],
    heads: [Math.max(...heads), Math.min(...heads)],
    exhaust: p.turbocharged ? [exhaust[0], exhaust[1] ?? exhaust[0]] : [Math.max(...exhaust), Math.min(...exhaust)],
    pressure: [f.engine.oil.pressure / PSI],
    temperature: [fahrenheit(f.engine.oil.temperature)],
    battery: [f.power.batteries[0]],
    alternator: [f.power.alternators[0], f.power.alternators[1]],
    fuel: f.supplies.fuel.map(gallons),
    oxygen: [f.supplies.oxygen / PSI],
    ice: [f.supplies.ice / GALLON],
  }
}
// judge is how a figure stands: in its own range, or past it.
export function judge(g: Gauge, value: number): 'caution' | 'warning' | null {
  return g.judge.find((j) => value > j.from && value <= j.to)?.level ?? null
}
const TONE = { caution: INK.yellow, warning: INK.red }
const BAND = { green: '#57b047', yellow: INK.yellow, red: INK.red, white: INK.white }
// said is a figure as the gauges show it, on amber or red when it is past its range.
function said(c: Context, words: string, x: number, y: number, size: number, level: 'caution' | 'warning' | null, align: 'left' | 'center' | 'right' = 'center'): void {
  if (level) {
    const w = width(c, words, size) + 4
    box(c, align === 'center' ? x - w / 2 : align === 'right' ? x - w + 2 : x - 2, y - size * 0.55, w, size * 1.1, 1, TONE[level])
  }
  write(c, words, x, y, size, level === 'caution' ? INK.black : INK.white, align)
}

// ---- the strip ----

export const STRIP = { width: 273, height: 776 }
interface Scale { x: number; top: number; foot: number; gauge: Gauge; side?: 'left' | 'right'; lines?: boolean }
function scale(c: Context, s: Scale, values: readonly { value: number; side: 'left' | 'right' }[], marks?: readonly { from: number; to: number; colour: keyof typeof BAND }[]): void {
  const { gauge: g, x, top, foot } = s
  const at = (v: number) => foot - ((clamp(v, g.least, g.most) - g.least) / (g.most - g.least)) * (foot - top)
  for (const m of marks ?? g.marks) { c.fillStyle = BAND[m.colour]; c.fillRect(x, at(m.to), 8, Math.max(0, at(m.from) - at(m.to))) }
  line(c, [[x + 14, top], [x - 1, top], [x - 1, foot], [x + 14, foot]], '#c9cccd', 1.1)
  for (const l of g.limits) line(c, [[x - 1, at(l)], [x + 15, at(l)]], INK.red, 2)
  for (const { value, side } of values) {
    if (!Number.isFinite(value)) continue
    const y = at(value), level = judge(g, value), k = side === 'right' ? 1 : -1, from = side === 'right' ? x + 5 : x + 3
    shape(c, [[from, y], [from + k * 15, y - 6.5], [from + k * 15, y + 6.5]], level ? TONE[level] : INK.white, INK.black, 0.7)
  }
}
export interface Strip { flight: Flight; profile: Profile; elevation: number | null } // the destination's, m
type Values = ReturnType<typeof reading>
type Alarm = 'caution' | 'warning' | null
const title = (c: Context, words: string, x: number, y: number, level: Alarm = null): void => {
  if (!level) return write(c, words, x, y, 15, INK.grey, 'center')
  const w = width(c, words, 15) + 4
  box(c, x - w / 2, y - 8, w, 16, 1, TONE[level])
  write(c, words, x, y, 15, level === 'caution' ? INK.black : INK.white, 'center')
}
const moved = (c: Context, x: number, y: number, f: () => void): void => { c.save(); c.translate(x, y); f(); c.restore() }

// strip is the engine's own column at the map display's left.
export function strip(c: Context, s: Strip): void {
  const { flight: f, profile: p } = s, v = reading(f, p), g = p.gauges
  c.fillStyle = INK.panel
  c.fillRect(0, 0, STRIP.width, STRIP.height)
  for (const y of [106, 280, 413, 579, 749]) line(c, [[4, y], [268, y]], '#3f474b', 1)
  line(c, [[136, 418], [136, 575]], '#3f474b', 1)

  // percent power
  const turn = (share: number) => Math.PI * (1 + clamp(share, 0, 1))
  c.strokeStyle = BAND.green
  c.lineWidth = 7
  c.beginPath(); c.arc(136, 72, 57, Math.PI, 2 * Math.PI); c.stroke()
  c.strokeStyle = '#c9cccd'
  c.lineWidth = 1.1
  c.beginPath(); c.arc(136, 72, 62, Math.PI, 2 * Math.PI); c.stroke()
  for (const s of [-1, 1]) line(c, [[136 + s * 50, 72], [136 + s * 62, 72]], '#c9cccd', 1.1)
  c.save()
  c.translate(136, 72)
  c.rotate(turn(v.power[0] / 100))
  shape(c, [[53, 0], [34, -7], [34, 7]], INK.white)
  c.restore()
  write(c, String(Math.round(v.power[0])), 136, 60, 26, INK.white, 'center')
  title(c, g.power.name, 136, 89)

  controls(c, s, v, [45, 140, 235], 116, 231)
  health(c, p, v)
  flaps(c, f, p)
  buses(c, s, v, 161, 229, 445, 507, 1)
  write(c, 'ESS Bus V', 149, 429, 15, INK.grey)
  essential(c, f, 256, 429)
  selected(c, f)
  tanks(c, s, v, 30, 62, 611, 676)
  bottles(c, s, v, 130, 207, 612, 690)
  protection(c, f, 258, 596)
  write(c, 'Dest Elev', 134, 762, 15, INK.grey, 'right')
  write(c, s.elevation === null ? '----' : String(Math.round(s.elevation / FOOT)), 200, 762, 15.5, INK.white, 'right')
  write(c, 'FT', 208, 762, 15, INK.grey)
}
// compact is the same instruments in two rows, over the pane, while one display does the work of both (figure 1-20).
export const COMPACT = { width: 499, height: 283 }
export function compact(c: Context, s: Strip): void {
  const { flight: f, profile: p } = s, v = reading(f, p)
  c.fillStyle = INK.panel
  c.fillRect(0, 0, COMPACT.width, COMPACT.height)
  line(c, [[4, 140], [495, 140]], '#3f474b', 1)
  for (const [x, top, foot] of [[214, 6, 134], [249, 146, 278], [370, 146, 278]]) line(c, [[x, top], [x, foot]], '#3f474b', 1)
  controls(c, s, v, [40, 116, 181], 10, 87)
  moved(c, 223, -279, () => health(c, p, v))
  moved(c, 361, -273, () => flaps(c, f, p))
  buses(c, s, v, 272, 337, 171, 218, 0.86)
  write(c, 'ESS Bus V', 254, 156, 15, INK.grey)
  essential(c, f, 368, 156)
  moved(c, 0, -440, () => selected(c, f))
  tanks(c, s, v, 29, 69, 168, 217)
  bottles(c, s, v, 119, 188, 177, 235)
  protection(c, f, 243, 156)
}
// controls are what the pilot sets, each over the middle of its name.
function controls(c: Context, s: Strip, v: Values, at: [number, number, number], top: number, foot: number): void {
  const { flight: f, profile: p } = s, g = p.gauges, [flowing, pressing, turning] = at
  const green = p.green(f.pressure, f.engine.power)
  const flow = [{ from: g.flow.least, to: green, colour: 'green' as const }, { from: green, to: g.flow.most, colour: 'yellow' as const }]
  const over = v.flow[0] > green * 1.02 ? 'caution' : null
  scale(c, { x: flowing - 9, top, foot, gauge: { ...g.flow, judge: over ? [{ from: -Infinity, to: Infinity, level: 'caution' }] : [] } }, [{ value: v.flow[0], side: 'right' }], flow)
  said(c, decimals(v.flow[0], 1), flowing, foot + 16, 17, over)
  title(c, g.flow.name, flowing, foot + 37, over)
  scale(c, { x: pressing - 10, top, foot, gauge: g.manifold }, [{ value: v.manifold[0], side: 'right' }])
  said(c, decimals(v.manifold[0], 1), pressing, foot + 16, 17, judge(g.manifold, v.manifold[0]))
  title(c, g.manifold.name, pressing, foot + 37, judge(g.manifold, v.manifold[0]))
  const revolutions = Math.round(v.speed[0] / 10) * 10
  scale(c, { x: turning - 10, top, foot, gauge: g.speed }, [{ value: v.speed[0], side: 'right' }])
  said(c, String(revolutions), turning, foot + 16, 17, judge(g.speed, revolutions))
  title(c, g.speed.name, turning, foot + 37, judge(g.speed, revolutions))
}
// health is how the engine bears it: its cylinders, exhaust and oil.
function health(c: Context, p: Profile, v: Values): void {
  const g = p.gauges, pair = (values: number[], step: number) => values.map((n) => Math.round(n / step) * step)
  const heads = pair(v.heads, 1)
  scale(c, { x: 31, top: 289, foot: 351, gauge: g.heads }, v.heads.map((value) => ({ value, side: 'right' as const })))
  heads.forEach((n, i) => said(c, String(n), 35, 368 + i * 17, 16, judge(g.heads, n)))
  title(c, g.heads.name, 35, 401, judge(g.heads, heads[0]))
  const exhaust = pair(v.exhaust, p.turbocharged ? 10 : 5)
  if (p.turbocharged) {
    scale(c, { x: 98, top: 289, foot: 366, gauge: g.exhaust }, [{ value: v.exhaust[0], side: 'left' }, { value: v.exhaust[1], side: 'right' }])
    said(c, String(exhaust[0]), 101, 381, 15, judge(g.exhaust, exhaust[0]), 'right')
    said(c, String(exhaust[1]), 105, 381, 15, judge(g.exhaust, exhaust[1]), 'left')
  } else {
    scale(c, { x: 96, top: 289, foot: 351, gauge: g.exhaust }, v.exhaust.map((value) => ({ value, side: 'right' as const })))
    exhaust.forEach((n, i) => said(c, String(n), 102, 368 + i * 17, 16, judge(g.exhaust, n)))
  }
  title(c, g.exhaust.name, 102, 401, judge(g.exhaust, Math.max(...exhaust)))
  const oil = Math.round(v.pressure[0]), hot = Math.round(v.temperature[0])
  scale(c, { x: 161, top: 289, foot: 366, gauge: g.pressure }, [{ value: oil, side: 'right' }])
  said(c, String(oil), 171, 381, 16, judge(g.pressure, oil))
  title(c, g.pressure.name, 171, 401, judge(g.pressure, oil))
  scale(c, { x: 222, top: 289, foot: 366, gauge: g.temperature }, [{ value: hot, side: 'right' }])
  said(c, String(hot), 232, 381, 16, judge(g.temperature, hot))
  title(c, g.temperature.name, 232, 401, judge(g.temperature, hot))
}
function essential(c: Context, f: Flight, right: number, y: number): void {
  const volts = f.power.essential
  said(c, decimals(volts, 1), right, y, 15.5, volts <= 24.4 || volts > 32 ? 'warning' : null, 'right')
}
function buses(c: Context, s: Strip, v: Values, battery: number, alternator: number, top: number, foot: number, close: number): void {
  const g = s.profile.gauges, amps = Math.round(v.battery[0]), loads = v.alternator.map(Math.round)
  scale(c, { x: battery, top, foot, gauge: g.battery }, [{ value: v.battery[0], side: 'right' }])
  said(c, String(amps), battery + 6, foot + 16, 16, judge(g.battery, amps))
  title(c, 'Bat 1', battery + 8, foot + 16 + 20 * close, judge(g.battery, amps))
  title(c, 'Amp', battery + 10, foot + 16 + 42 * close)
  scale(c, { x: alternator, top, foot, gauge: g.alternator }, [{ value: v.alternator[0], side: 'left' }, { value: v.alternator[1], side: 'right' }])
  said(c, String(loads[0]), alternator - 16, foot + 16, 16, judge(g.alternator, loads[0]))
  said(c, String(loads[1]), alternator + 23, foot + 16, 16, judge(g.alternator, loads[1]))
  title(c, '1 Alt 2', alternator + 4, foot + 16 + 20 * close)
  title(c, 'Amp', alternator + 4, foot + 16 + 42 * close)
}
// selected is which tank feeds the engine, and whether by the pilot's hand.
function selected(c: Context, f: Flight): void {
  const { selector, automatic } = f.supplies
  for (const [side, x] of [['left', 17], ['right', 68]] as const) {
    const on = selector === side, letter = side === 'left' ? 'L' : 'R'
    const words = on && !automatic ? (side === 'left' ? 'L MAN' : 'MAN R') : letter
    const w = width(c, words, 15) + 6, at = side === 'left' ? x : 85 - w + (on ? 4 : 0)
    if (on) box(c, at, 584, w, 17, 1, null, automatic ? INK.white : INK.cyan, 1.2)
    write(c, words, at + 3, 593, 15, on && !automatic ? INK.cyan : INK.white)
  }
}
function tanks(c: Context, s: Strip, v: Values, left: number, right: number, top: number, foot: number): void {
  const g = s.profile.gauges, middle = (left + right) / 2 + 4
  scale(c, { x: left, top, foot, gauge: g.fuel }, [{ value: v.fuel[0], side: 'left' }])
  scale(c, { x: right, top, foot, gauge: g.fuel }, [{ value: v.fuel[1], side: 'right' }])
  v.fuel.forEach((n, i) => said(c, String(Math.round(n)), i ? right + 7 : left + 1, foot + 14, 16, judge(g.fuel, n)))
  line(c, [[middle - 22, foot + 29], [middle - 22, foot + 37], [middle - 17, foot + 37]], INK.grey, 1.2)
  line(c, [[middle + 23, foot + 29], [middle + 23, foot + 37], [middle + 18, foot + 37]], INK.grey, 1.2)
  const total = v.fuel[0] + v.fuel[1], low = total <= 9 ? 'warning' : total <= 14 ? 'caution' : null
  said(c, String(Math.round(total)), middle, foot + 38, 16, low)
  title(c, g.fuel.name, middle, foot + 56, low)
}
function bottles(c: Context, s: Strip, v: Values, breath: number, fluid: number, top: number, foot: number): void {
  const g = s.profile.gauges, oxygen = Math.round(v.oxygen[0])
  scale(c, { x: breath, top, foot, gauge: g.oxygen }, [{ value: oxygen, side: 'right' }])
  said(c, String(oxygen), breath + 10, foot + 12, 16, judge(g.oxygen, oxygen))
  title(c, g.oxygen.name, breath + 10, foot + 32, judge(g.oxygen, oxygen))
  scale(c, { x: fluid, top: top + 1, foot: foot + 1, gauge: g.ice }, [{ value: v.ice[0], side: 'right' }])
  said(c, decimals(v.ice[0], 1), fluid + 10, foot + 13, 16, judge(g.ice, v.ice[0]))
  write(c, g.ice.name, fluid + 10, foot + 33, 15, INK.grey, 'center')
}
function protection(c: Context, f: Flight, right: number, y: number): void {
  const how = f.supplies.protection
  if (how === 'off') return
  const left = f.supplies.endurance[how]
  write(c, `${{ normal: 'Norm', high: 'High', maximum: 'Max' }[how]} ${Math.floor(left / 3600)}+${String(Math.floor(left / 60) % 60).padStart(2, '0')}`, right, y, 15, INK.grey, 'right')
}
function flaps(c: Context, f: Flight, p: Profile): void {
  write(c, 'Flaps', 67, 429, 15, INK.grey, 'center')
  const moving = f.flap !== 0 && f.flap !== 0.5 && f.flap !== 1
  // a small tail end of a wing, its flap pointing at where it stands
  line(c, [[15, 442], [30, 445], [26, 450], [30, 455], [15, 458]], INK.grey, 1.2)
  c.save()
  c.translate(34, 450)
  c.rotate(f.flap * 0.62)
  c.beginPath()
  c.moveTo(43, 0)
  c.quadraticCurveTo(8, -5.5, 0, -5)
  c.quadraticCurveTo(-6, 0, 0, 5)
  c.quadraticCurveTo(8, 5.5, 43, 0)
  c.fillStyle = INK.cyan
  c.fill()
  c.restore()
  const wanted = f.lever
  ;[[0, 'Up', 112, 452], [0.5, '50%', 115, 472], [1, '100%', 110, 493]].forEach(([at, words, x, y]) => {
    const a = (at as number) * 0.62
    line(c, [[34 + 51 * Math.cos(a), 450 + 51 * Math.sin(a)], [34 + 61 * Math.cos(a), 450 + 61 * Math.sin(a)]], INK.white, 1.6)
    const on = wanted === at, w = width(c, words as string, 15) + 6
    if (on) box(c, (x as number) - w / 2, (y as number) - 9, w, 18, 1, moving ? null : '#57b047', moving ? INK.cyan : null, 1.4)
    write(c, words as string, x as number, y as number, 15, on && !moving ? INK.black : INK.grey, 'center')
  })
  const next = wanted === 0 ? 0 : wanted === 0.5 ? 0 : 1
  write(c, `Vfe ${wanted === 1 ? '100%' : '50%'}: ${p.flaps[next]}`, 67, 524, 15, INK.grey, 'center')
}

// ---- the systems' panes ----

export const SHEET = { width: 750, height: 1128 }
export type System = 'status' | 'engine' | 'electrical' | 'ice'
export const TITLES: Record<System, string> = { status: 'Status & Info', engine: 'Engine & Fuel', electrical: 'Electrical Power', ice: 'Ice Protection' }
// Flown is this flight's fuel so far.
export interface Flown { used: number; burn: number; speed: number } // kg burnt this flight; kg/s; m/s over the ground
export function system(c: Context, which: System, f: Flight, p: Profile, flown: Flown, name = ''): void {
  c.save()
  c.fillStyle = INK.panel
  c.fillRect(0, 0, SHEET.width, SHEET.height)
  ;({ status, engine: fuel, electrical, ice })[which](c, f, p, flown, name)
  c.restore()
}
const GREEN = '#76c04e', PLATE = '#464b4c'
const plate = (c: Context, x: number, y: number, w: number, h: number) => box(c, x, y, w, h, 2, PLATE)
// row is a grey name, a white figure ending at a place, and its grey unit.
function row(c: Context, words: string, value: string, unit: string, name: number, at: number, y: number, level: 'caution' | 'warning' | null = null, size = 25): void {
  write(c, words, name, y, size, INK.grey, 'right')
  said(c, value, at, y, size, level, 'right')
  write(c, unit, at + 6, y, size, INK.grey)
}
function outline(c: Context, p: Profile, x: number, y: number, size: number): void {
  c.beginPath()
  const all = [...p.outline.map(([a, b]) => [a, b] as const), ...p.outline.map(([a, b]) => [a, -b] as const).reverse()]
  all.forEach(([a, b], i) => (i ? c.lineTo(x + b * size, y + a * size) : c.moveTo(x + b * size, y + a * size)))
  c.closePath()
  c.fillStyle = '#404648'
  c.fill()
  c.strokeStyle = '#a4a8a9'
  c.lineWidth = 1.6
  c.stroke()
  // the propeller and the cabin's glass
  const nose = p.outline[0][0]
  line(c, [[x - 0.99 * size, y + (nose - 0.02) * size], [x + 0.99 * size, y + (nose - 0.02) * size]], '#a4a8a9', 2)
  shape(c, [[x - 0.16 * size, y + nose * size], [x, y + (nose - 0.3) * size], [x + 0.16 * size, y + nose * size]], '#404648', '#a4a8a9', 1.5)
  const glass = (front: number, back: number, a: number, b: number) => {
    c.beginPath()
    c.moveTo(x - a * size, y + (front + 0.2) * size)
    c.quadraticCurveTo(x, y + (front - 0.22) * size, x + a * size, y + (front + 0.2) * size)
    c.lineTo(x + b * size, y + back * size)
    c.quadraticCurveTo(x, y + (back - 0.16) * size, x - b * size, y + back * size)
    c.closePath()
    c.stroke()
  }
  c.lineWidth = 1.3
  glass(-0.92, -0.4, 0.5, 0.42)
  glass(1.2, 1.45, 0.3, 0.2)
}
const lead = (c: Context, points: [number, number][]) => { c.setLineDash([7, 5]); line(c, points, '#9a9e9f', 1.6); c.setLineDash([]); const [x, y] = points[points.length - 1]; c.beginPath(); c.arc(x, y, 5, 0, 7); c.fillStyle = INK.white; c.fill() }

function status(c: Context, f: Flight, p: Profile, _: Flown, name: string): void {
  const isa = f.outside - (15 - 0.0065 * f.pressure)
  const thin = f.pressure / FOOT + 118.8 * isa
  plate(c, 24, 14, 343, 84)
  row(c, 'TAT:', String(Math.round(f.outside + (f.true / 44.7) ** 2 * 0.9995)), '°C', 105, 150, 42)
  row(c, 'ISA:', `${isa > 0 ? '+' : ''}${Math.round(isa)}`, '°C', 249, 312, 42)
  row(c, 'Density ALT:', String(Math.round(thin / 10) * 10), 'FT', 206, 312, 73)
  plate(c, 385, 14, 345, 84)
  write(c, 'Flight ID:', 416, 42, 25, INK.grey)
  write(c, name, 545, 42, 25, INK.white)
  row(c, 'Aircraft Weight:', String(Math.round(f.weight / POUND / 10) * 10), 'LB', 606, 675, 73)
  plate(c, 24, 132, 706, 190)
  const d = p.distances(f.weight, f.setting * (1 - f.pressure / 44330.8) ** 5.2559, f.outside)
  const feet = (m: number) => String(Math.round(m / FOOT))
  if (f.grounded) {
    row(c, 'T/O Distance Ground:', feet(d.roll), 'FT', 428, 560, 158)
    row(c, "T/O Distance 50' Obst.:", feet(d.obstacle), 'FT', 428, 560, 195)
    row(c, 'Vy Climb Gradient:', String(Math.round(d.gradient)), 'FT/NM', 428, 560, 232)
  } else {
    row(c, 'Landing Distance Ground:', feet(d.landing.roll), 'FT', 428, 560, 158)
    row(c, "Landing Distance 50' Obst.:", feet(d.landing.obstacle), 'FT', 428, 560, 195)
  }
  write(c, 'Approximate values. Refer to Approved Flight Manual.', 382, 268, 23, INK.white, 'center')
  write(c, f.grounded ? '(for flaps set to T/O position)' : '(for flaps set to landing position)', 382, 299, 23, INK.white, 'center')
  plate(c, 28, 370, 250, 114)
  write(c, 'Aircraft Hours', 153, 397, 25, INK.grey, 'center')
  write(c, 'Total:', 60, 428, 25, INK.grey)
  write(c, decimals(f.hours, 1), 249, 428, 25, INK.white, 'right')
  write(c, 'Flight:', 60, 459, 25, INK.grey)
  write(c, decimals(f.flown / 3600, 1), 249, 459, 25, INK.white, 'right')
  outline(c, p, 380, 740, 58)
  const oil = fahrenheit(f.engine.oil.temperature), cold = oil < 100
  plate(c, 533, 477, 197, 124)
  write(c, 'Oil', 632, 503, 25, INK.grey, 'center')
  row(c, 'Temp:', String(Math.round(oil)), '°F', 625, 683, 537, cold || oil > 240 ? (cold ? 'caution' : 'warning') : null)
  if (oil < 20) said(c, 'PREHEAT RQD', 632, 571, 24, 'caution')
  lead(c, [[533, 540], [458, 540], [458, 582], [372, 640]])
  plate(c, 28, 540, 220, 96)
  write(c, 'Parking Brake', 138, 565, 25, INK.grey, 'center')
  said(c, f.brake ? 'SET' : 'OFF', 138, 605, 25, f.brake ? 'caution' : null)
  lead(c, [[248, 588], [300, 588], [300, 700], [368, 700]])
  plate(c, 30, 777, 178, 124)
  write(c, 'Baggage', 119, 806, 25, INK.grey, 'center')
  write(c, 'Door', 119, 835, 25, INK.grey, 'center')
  said(c, f.doors.baggage ? 'OPEN' : 'CLOSED', 119, 870, 25, f.doors.baggage ? 'caution' : null)
  lead(c, [[208, 840], [276, 840], [276, 806], [351, 806]])
  plate(c, 550, 800, 162, 96)
  write(c, 'Cabin Doors', 631, 826, 25, INK.grey, 'center')
  said(c, f.doors.cabin ? 'OPEN' : 'CLOSED', 631, 864, 25, f.doors.cabin ? 'warning' : null)
  lead(c, [[550, 846], [470, 846], [470, 740], [398, 740]])
}

function columns(c: Context, title: string, values: readonly number[], x: number, wide: number, least: number, most: number, step: number, marks: readonly [number, number, string][], figures: number): void {
  const top = 97, foot = 330, at = (v: number) => foot - ((clamp(v, least, most) - least) / (most - least)) * (foot - top)
  write(c, title, x - 45, 39, 25, INK.grey)
  line(c, [[x + 14, top], [x, top], [x, foot], [x + 14, foot]], '#c9cccd', 1.6)
  for (let v = least; v <= most; v += step) {
    line(c, [[x, at(v)], [x + 14, at(v)]], '#c9cccd', 1.6)
    write(c, String(v), x - 9, at(v), 19, INK.white, 'right')
  }
  for (let v = least + step / 2; v < most; v += step) line(c, [[x, at(v)], [x + 8, at(v)]], '#c9cccd', 1.6)
  for (const [a, b, ink] of marks) { c.fillStyle = ink; c.fillRect(x + 1, at(b), 12, at(a) - at(b)) }
  values.forEach((v, i) => {
    const mid = x + 47 + (i * wide) / values.length
    c.setLineDash([4, 4])
    line(c, [[mid, i % 2 ? 80 : 116 - 16], [mid, at(v)]], INK.white, 1.4)
    c.setLineDash([])
    c.fillStyle = GREEN
    c.fillRect(mid - 10, at(v), 21, foot - at(v))
    write(c, String(Math.round(v / figures) * figures), mid, i % 2 ? 39 : 74, 23, INK.white, 'center')
    write(c, String(i + 1), mid, foot + 14, 17, INK.white, 'center')
  })
}
function fuel(c: Context, f: Flight, p: Profile, flown: Flown): void {
  const v = reading(f, p)
  within(c, 0, 0, SHEET.width, SHEET.height, () => outline(c, p, 375, 735, 128))
  columns(c, 'CHT °F', f.engine.heads.map(fahrenheit), 72, 248, 100, 500, 100, [[420, 460, INK.yellow], [460, 500, INK.red]], 1)
  const top = p.gauges.exhaust.most
  columns(c, 'EGT °F', f.engine.exhaust.slice(0, 6).map(fahrenheit), 440, 248, 1000, top, 200, [], 5)
  plate(c, 22, 366, 228, 134)
  write(c, 'Induction', 136, 383, 25, INK.grey, 'center')
  row(c, 'MAP:', decimals(v.manifold[0], 1), 'inHg', 94, 154, 417, judge(p.gauges.manifold, v.manifold[0]))
  row(c, 'MAT:', String(Math.round(fahrenheit(f.engine.induction))), '°F', 94, 154, 449)
  row(c, 'Alt Air:', f.engine.alternate ? 'OPEN' : 'CLOSED', '', 116, 222, 480, f.engine.alternate ? 'caution' : null)
  plate(c, 22, 520, 228, 114)
  write(c, 'Fuel Pump', 136, 549, 25, INK.grey, 'center')
  write(c, { off: 'OFF', boost: 'BOOST', prime: 'PRIME' }[f.engine.pump], 136, 592, 25, INK.white, 'center')
  plate(c, 502, 434, 228, 170)
  write(c, 'Fuel Flow', 616, 460, 25, INK.grey, 'center')
  row(c, '', decimals(v.flow[0], 1), 'GPH', 0, 640, 496)
  row(c, 'Max:', decimals(p.green(f.pressure, f.engine.power), 1), 'GPH', 606, 666, 540)
  row(c, 'Target:', '---', 'GPH', 606, 666, 575)

  const { selector, automatic } = f.supplies, running = f.engine.flow > 0
  const live = automatic ? GREEN : INK.cyan
  const path = (on: boolean) => (on && running ? live : INK.white)
  for (const [i, side, x] of [[0, 'left', 82], [1, 'right', 490]] as const) {
    const on = selector === side, share = clamp(f.supplies.fuel[i] / p.tanks, 0, 1), level = judge(p.gauges.fuel, v.fuel[i])
    line(c, side === 'left' ? [[246, 729], [346, 729]] : [[490, 729], [390, 729]], path(on), 4)
    box(c, x, 663, 164, 118, 14, '#1b1f20')
    c.save()
    c.beginPath(); c.rect(x + 8, 671 + 102 * (1 - share), 148, 102 * share); c.clip()
    box(c, x + 8, 671, 148, 102, 9, level ? TONE[level] : GREEN)
    c.restore()
    box(c, x, 663, 164, 118, 14, null, level ? TONE[level] : on ? live : INK.white, 5)
    plate(c, side === 'left' ? 76 : 480, 899, 190, 106)
    const mid = side === 'left' ? 171 : 575
    c.setLineDash([3, 4]); line(c, [[mid, 781], [mid, 899]], '#9a9e9f', 1.6); c.setLineDash([])
    said(c, `${Math.round(v.fuel[i])}`, mid - 8, 934, 25, level, 'right')
    write(c, 'Gal', mid + 2, 934, 25, INK.grey)
    write(c, `( ${Math.round(f.supplies.fuel[i] / POUND)} LB )`, mid, 968, 23, INK.grey, 'center')
  }
  const on = selector !== 'off'
  line(c, [[368, 706], [368, 620]], path(on), 4)
  line(c, [[368, 582], [368, 530]], path(on), 4)
  const ring = (y: number, r: number, ink: string) => { c.beginPath(); c.arc(368, y, r, 0, 7); c.fillStyle = INK.panel; c.fill(); c.strokeStyle = ink; c.lineWidth = 4; c.stroke() }
  ring(729, 22, path(on))
  ring(601, 20, f.engine.pump === 'off' ? INK.white : INK.cyan)
  for (const s of [-1, 1]) { c.beginPath(); c.arc(368 + s * 7.5, 601, 6, 0, 7); c.lineWidth = 3; c.stroke() }
  c.beginPath(); c.arc(368, 528, 11, 0, 7); c.fillStyle = path(on); c.fill()
  c.setLineDash([3, 4]); line(c, [[250, 601], [346, 601]], '#9a9e9f', 1.6); line(c, [[380, 528], [502, 528]], '#9a9e9f', 1.6); c.setLineDash([])
  plate(c, 276, 814, 190, 82)
  write(c, 'Fuel Valve', 371, 835, 25, INK.grey, 'center')
  write(c, on ? `${automatic ? 'AUTO' : 'MAN'} ${selector === 'left' ? 'LEFT' : 'RIGHT'}` : 'OFF', 371, 872, 25, on ? live : INK.white, 'center')
  plate(c, 276, 922, 190, 106)
  const all = f.supplies.fuel[0] + f.supplies.fuel[1]
  write(c, 'Total QTY', 371, 944, 25, INK.grey, 'center')
  write(c, `${Math.round(v.fuel[0] + v.fuel[1])}`, 363, 976, 25, INK.white, 'right')
  write(c, 'Gal', 373, 976, 25, INK.grey)
  write(c, `( ${Math.round(all / POUND)} LB )`, 371, 1009, 23, INK.grey, 'center')
  plate(c, 72, 1058, 594, 70)
  const gallons = (kg: number) => String(Math.round(kg / p.density / GALLON))
  const burn = flown.burn, time = burn > 1e-5 ? all / burn : null
  const sum = (words: string, kg: number, y: number) => {
    row(c, words, gallons(kg), 'Gal', 148, 192, y)
    write(c, `( ${Math.round(kg / POUND)} LB )`, 256, y, 23, INK.grey)
  }
  sum('USED:', flown.used, 1077)
  sum('REM:', all, 1109)
  row(c, 'ECON:', burn > 1e-5 ? decimals(flown.speed / MILE / (burn / p.density / GALLON), 1) : '---', 'NMPG', 506, 566, 1077)
  row(c, time === null ? '--+--' : `${Math.floor(time / 3600)}+${String(Math.floor(time / 60) % 60).padStart(2, '0')}`, '', 'H+MM', 452, 454, 1109)
  row(c, '', time === null ? '---' : String(Math.round((time * flown.speed) / MILE)), 'NM', 0, 610, 1109)
}

function electrical(c: Context, f: Flight): void {
  const e = f.power, low = (v: number) => (v <= 24.4 ? 'caution' : v > 32 ? 'warning' : null)
  const live = (on: boolean) => (on ? GREEN : INK.white)
  const one = Math.abs(e.alternators[0]) >= 2, two = Math.abs(e.alternators[1]) >= 2
  const round = (x: number, name: string, amps: number, on: boolean) => {
    const level = judge({ judge: [{ from: -Infinity, to: 2, level: 'caution' }] } as unknown as Gauge, Math.round(amps))
    c.beginPath(); c.arc(x, 143, 79, 0, 7); c.strokeStyle = level ? TONE[level] : live(on); c.lineWidth = 4; c.stroke()
    write(c, name, x, 124, 25, INK.grey, 'center')
    said(c, `${Math.round(amps)} A`, x, 163, 25, level)
    line(c, [[x, 222], [x, 262]], live(on), 4)
    c.beginPath(); c.arc(x, 283, 19, 0, 7); c.stroke()
    line(c, [[x, 262], [x, 346]], live(on), 4)
  }
  round(337, 'ALT 1', e.alternators[0], one)
  round(597, 'ALT 2', e.alternators[1], two)
  const cell = (x: number, y: number, name: string, words: string, level: 'caution' | null) => {
    line(c, [[x, y], [x + 25, y], [x + 25, y + 16], [x + 87, y + 16], [x + 87, y], [x + 112, y], [x + 112, y + 112], [x, y + 112], [x, y]], level ? TONE[level] : GREEN, 4)
    write(c, name, x + 56, y + 44, 25, INK.grey, 'center')
    if (words) said(c, words, x + 56, y + 75, 25, level)
  }
  cell(45, 131, 'BAT 1', `${Math.round(e.batteries[0])} A`, e.batteries[0] < -4 ? 'caution' : null)
  const bus = (x: number, y: number, name: string, volts: number) => {
    const level = low(volts)
    box(c, x, y, 160, 102, 14, null, level ? TONE[level] : GREEN, 5)
    write(c, name, x + 80, y + 34, 25, INK.grey, 'center')
    said(c, `${decimals(volts, 1)} V`, x + 80, y + 66, 25, level)
  }
  const first = live(e.main[0] > 1), second = live(e.main[1] > 1)
  const valve = (x: number, y: number, down: boolean, ink: string) => {
    c.save(); c.translate(x, y); if (down) c.rotate(Math.PI / 2)
    shape(c, [[-13, -13], [11, 0], [-13, 13]], INK.panel, ink, 3.5)
    line(c, [[13, -14], [13, 14]], ink, 3.5)
    c.restore()
  }
  line(c, [[101, 243], [101, 649], [380, 649]], live(e.batteries[0] !== 0 || one), 4)
  c.beginPath(); c.arc(101, 305, 19, 0, 7); c.fillStyle = INK.panel; c.fill(); c.strokeStyle = first; c.lineWidth = 4; c.stroke()
  line(c, [[101, 286], [101, 324]], first, 4)
  line(c, [[101, 396], [257, 396]], first, 4)
  line(c, [[417, 396], [517, 396]], first, 4); valve(467, 396, false, first)
  line(c, [[407, 448], [407, 600]], first, 4); valve(407, 522, true, first)
  line(c, [[527, 448], [527, 600]], second, 4); valve(527, 522, true, second)
  valve(257, 649, false, live(e.main[0] > 1))
  bus(257, 346, 'Main Bus 1', e.main[0])
  bus(517, 346, 'Main Bus 2', e.main[1])
  bus(388, 599, 'Ess Bus', e.essential)
  line(c, [[468, 701], [468, 905]], live(e.essential > 1), 4)
  c.beginPath(); c.arc(468, 807, 19, 0, 7); c.stroke()
  c.save()
  c.translate(388, 896)
  line(c, [[0, 0], [30, 0], [30, 18], [130, 18], [130, 0], [160, 0], [160, 112], [0, 112], [0, 0]], GREEN, 4)
  write(c, 'BAT 2', 80, 42, 25, INK.grey, 'center')
  c.restore()
}

function ice(c: Context, f: Flight, p: Profile): void {
  const s = f.supplies, on = s.protection !== 'off', live = on ? GREEN : INK.white, total = s.ice / GALLON
  plate(c, 20, 46, 128, 36)
  row(c, 'OAT:', String(Math.round(fahrenheit(f.outside))), '°F', 78, 112, 64, null, 20)
  outline(c, p, 375, 290, 62)
  const heat = (x: number, name: string) => {
    plate(c, x, 108, 130, 58)
    write(c, name, x + 65, 126, 20, INK.grey, 'center')
    write(c, f.heat ? 'ON' : 'OFF', x + 65, 150, 20, f.heat ? INK.cyan : INK.white, 'center')
  }
  heat(20, 'Pitot Heat'); heat(600, 'AOA Heat')
  c.setLineDash([3, 4]); line(c, [[85, 166], [85, 262]], '#9a9e9f', 1.6); line(c, [[665, 166], [665, 262]], '#9a9e9f', 1.6); c.setLineDash([])
  // the leading edges it wets
  const edge = (a: [number, number][]) => { line(c, a.map(([x, y]) => [375 + x * 62, 290 + y * 62] as const), live, 3.5); line(c, a.map(([x, y]) => [375 - x * 62, 290 + y * 62] as const), live, 3.5) }
  edge([[0.8, -0.35], [3.07, -0.28], [5.5, -0.2]]); edge([[0.16, 3.7], [1.85, 3.9]])
  line(c, [[375, 290 - 2.3 * 62], [375, 290 + 4 * 62]], live, 2.5)
  for (const x of [252, 430]) {
    line(c, x < 375 ? [[320, 292], [358, 292]] : [[430, 292], [392, 292]], live, 3)
    box(c, x, 270, 70, 46, 9, '#1b1f20')
    const share = clamp(total / 8, 0, 1)
    c.save(); c.beginPath(); c.rect(x + 5, 275 + 36 * (1 - share), 60, 36 * share); c.clip()
    box(c, x + 5, 275, 60, 36, 5, judge(p.gauges.ice, total) ? TONE[judge(p.gauges.ice, total)!] : GREEN); c.restore()
    box(c, x, 270, 70, 46, 9, null, live, 3.5)
  }
  c.beginPath(); c.arc(375, 292, 16, 0, 7); c.fillStyle = INK.panel; c.fill(); c.strokeStyle = live; c.lineWidth = 3.5; c.stroke()
  plate(c, 308, 350, 134, 58)
  write(c, 'IPS Valve', 375, 368, 20, INK.grey, 'center')
  write(c, on ? 'ON' : 'OFF', 375, 392, 20, on ? INK.cyan : INK.white, 'center')
  const small = (x: number, y: number, w: number, h: number, n: number, title: string | null) => {
    plate(c, x, y, w, h)
    if (title) write(c, title, x + w / 2, y + 18, 20, INK.grey, 'center')
    said(c, decimals(n, 1), x + w / 2 - 4, y + h - 18, 20, judge(p.gauges.ice, total), 'right')
    write(c, 'Gal', x + w / 2 + 6, y + h - 18, 20, INK.grey)
  }
  small(112, 590, 118, 42, total / 2, null); small(520, 590, 118, 42, total / 2, null); small(316, 580, 118, 60, total, 'Total Qty')
  c.setLineDash([3, 4]); line(c, [[287, 316], [287, 470], [171, 470], [171, 590]], '#9a9e9f', 1.6); line(c, [[465, 316], [465, 470], [579, 470], [579, 590]], '#9a9e9f', 1.6); c.setLineDash([])
  plate(c, 112, 672, 526, 132)
  write(c, 'Time Rem (H+MM)', 226, 700, 20, INK.grey, 'center')
  ;(['maximum', 'high', 'normal'] as const).forEach((k, i) => {
    write(c, { maximum: 'Max', high: 'High', normal: 'Norm' }[k], 168, 726 + i * 25, 20, INK.grey)
    write(c, clock(s.endurance[k]).replace(/:(\d\d):\d\d$/, '+$1'), 226, 726 + i * 25, 20, s.protection === k ? INK.cyan : INK.white)
  })
  write(c, 'Range', 480, 722, 20, INK.grey, 'center')
  figure(c, String(Math.round((s.endurance[on ? (s.protection as 'normal') : 'normal'] * f.speed) / MILE)), ' NM', 480, 750, 20, INK.white, 'center')
}
