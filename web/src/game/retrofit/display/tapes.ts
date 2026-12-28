// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The scales beside the attitude: airspeed with its bands, trend and reference speeds,
// the altitude with its bug, minimums and the ground, the climb round its arc or up its
// straight scale, and the path down between them.
// (190-01717-10 Rev U, 3-24 to 3-52, 3-67 to 3-69, 3-88 to 3-94.)

import { slope as path } from '../suite'
import { vertical } from '../../garmin/guidance'
import { bearing, box, clamp, type Context, counter, D, decimals, fall, FOOT, INK, KNOT, line, MINUTE, put, shape, width, within, write } from '../paint'
import { here, type Suite, type World } from '../suite'
import { density } from './controls'
import type { Box, Frame } from './attitude'
import { blinks, type Unit } from './state'
import { temperature } from '../units'
import { extreme } from './attitude'

const BAND = { green: '#1f9b1f', yellow: '#ffe600', red: '#e01010', white: '#ffffff' }
const LOST = '___'
export const cross = (c: Context, b: Box, ink: string): void => { box(c, b.x, b.y, b.w, b.h, 0, 'rgba(0,0,0,0.75)'); line(c, [[b.x, b.y], [b.x + b.w, b.y + b.h]], ink, 4); line(c, [[b.x + b.w, b.y], [b.x, b.y + b.h]], ink, 4) }
// readout is the black window over a tape that a value rolls in, its taller end where the last figures are.
function readout(c: Context, x: number, y: number, w: number, drum: number, point: 'left' | 'right', fill: string): void {
  const h = 19, t = 31, a = point === 'right' ? x + w - drum : x + w - drum, tip = point === 'right' ? [[x + w, y - 8], [x + w + 8, y], [x + w, y + 8]] : []
  const back = point === 'left' ? [[x, y + 8], [x - 8, y], [x, y - 8]] : []
  shape(c, [...back, [x, y - h], [a, y - h], [a, y - t], [x + w, y - t], ...tip, [x + w, y + t], [a, y + t], [a, y + h], [x, y + h]] as [number, number][], fill, INK.white, 1.6)
}

// ---- airspeed ----

export function airspeed(c: Context, u: Unit, s: Suite, a: Frame): void {
  const f = s.flight, b = a.speed, now = f.airspeed / KNOT, least = s.profile.tape.least, slow = now < least, value = slow ? 0 : now, per = 3.05 // dots a knot
  const y = (v: number) => a.level + (value - v) * per, right = b.x + b.w, never = s.profile.tape.never(f.pressure, f.outside), trend = slow ? 0 : (f.quickening * 6) / KNOT
  box(c, b.x, b.y, b.w, b.h, 0, INK.glass)
  within(c, b.x, b.y, b.w + 1, b.h, () => {
    for (const m of s.profile.tape.marks(f.pressure, f.outside)) {
      const top = Math.min(m.to, never), foot = Math.max(m.from, 0)
      if (top > foot) box(c, right - 7, y(top), 7, y(foot) - y(top), 0, BAND[m.colour])
    }
    within(c, right - 7, b.y, 8, Math.max(0, y(never) - b.y), () => { // over the limit, striped
      box(c, right - 7, b.y, 7, b.h, 0, INK.white)
      for (let k = -40; k < b.h; k += 14) shape(c, [[right - 7, b.y + k + 7], [right, b.y + k], [right, b.y + k + 7], [right - 7, b.y + k + 14]], BAND.red)
    })
    for (let n = Math.floor((value - 50) / 5) * 5; n < value + 50; n += 5) {
      if (n < 0) continue
      const big = n % 20 === 0
      line(c, [[right - (n % 10 === 0 ? 18 : 13), y(n)], [right, y(n)]], INK.white, 2)
      if (big && n > 0) write(c, String(n), right - 22, y(n), 21, INK.white, 'right')
    }
  })
  if (Math.abs(trend) > 1) { const to = clamp(y(value + trend), b.y, b.y + b.h); line(c, [[right + 3, a.level], [right + 3, to]], INK.magenta, 4) } // where six seconds more would take it
  // reference speeds: beside the tape, or under it with their values while out of its reach
  let parked = 0
  const spare: [string, number][] = []
  for (const v of s.profile.speeds) {
    const own = u.setup.speeds[v.label] ?? { on: false, speed: v.speed }
    if (!own.on) continue
    const at = y(own.speed)
    if (at > b.y + 6 && at < b.y + b.h - 6) flag(c, right, at, v.label)
    else if (at <= b.y || slow) spare.push([v.label, own.speed])
  }
  for (const [label, speed] of spare.slice(0, 3)) { const at = b.y + b.h - 11 - parked++ * 22; box(c, b.x + 4, at - 11, b.w - 4, 22, 0, 'rgba(0,0,0,0.55)'); write(c, String(Math.round(speed)), right - 12, at, 20, INK.cyan, 'right'); flag(c, right, at, label) }
  const over = now > never, ahead = !over && now + trend > never
  readout(c, b.x + 26, a.level, b.w - 33, 26, 'right', over ? '#d00000' : INK.black)
  if (slow) write(c, '---', right - 12, a.level, 24, INK.white, 'right')
  else counter(c, value, right - 11, a.level, 26, 1, ahead ? INK.yellow : INK.white, 56)
  const bug = s.bugs.airspeed
  if (u.fitted.airspeed && !extreme(u, s)) {
    const on = u.control.which === 'airspeed'
    box(c, b.x, b.y - 30, b.w, 30, [4, 4, 0, 0], on ? fall(c, b.y - 30, 30, '#0d8791', '#06444c') : fall(c, b.y - 30, 30, '#1c2a5e', '#05070f'), on ? INK.cyan : INK.edge, 1.4)
    write(c, bug === null ? LOST : String(Math.round(bug / KNOT)), right - 26, b.y - 14, 21, INK.cyan, 'right')
    pip(c, right - 14, b.y - 15, 'left')
    if (bug !== null) within(c, b.x, b.y, b.w + 8, b.h, () => pip(c, right - 1, clamp(y(bug / KNOT), b.y, b.y + b.h), 'left'))
  }
  if (!extreme(u, s)) {
    box(c, b.x, b.y + b.h, b.w, 44, 0, 'rgba(0,0,0,0.72)')
    ;[['TAS', slow ? 0 : f.true], ['GS', f.speed]].forEach(([name, v], i) => { write(c, name as string, b.x + 6, b.y + b.h + 12 + i * 21, 15, INK.white); write(c, String(Math.round((v as number) / KNOT)), right - 6, b.y + b.h + 12 + i * 21, 19, INK.white, 'right') })
  }
}
const flag = (c: Context, x: number, y: number, label: string): void => { const w = 12 + label.length * 9; shape(c, [[x + 1, y], [x + 9, y - 9], [x + 9 + w, y - 9], [x + 9 + w, y + 9], [x + 9, y + 9]], INK.black, '#3a4048', 1); shape(c, [[x + 2, y], [x + 9, y - 7], [x + 9, y + 7]], INK.cyan); write(c, label, x + 10 + w / 2, y, 14, INK.cyan, 'center', 600) }
// pip is a bug: a block with a notch that fits the readout's point.
export function pip(c: Context, x: number, y: number, open: 'left' | 'right'): void {
  const w = open === 'right' ? 1 : -1
  shape(c, [[x, y - 11], [x + 8 * w, y - 11], [x + 8 * w, y - 5], [x + 3 * w, y], [x + 8 * w, y + 5], [x + 8 * w, y + 11], [x, y + 11]], INK.cyan, '#003f44', 0.8)
}
// loads is the G-meter: a tape of its own left of the airspeed where there is room, else a figure (3-93).
export function loads(c: Context, u: Unit, s: Suite, a: Frame): number { // answers the room a figure took under the tape
  const g = s.flight.load, b = a.speed, ink = g > 3 || g < -0.5 ? INK.red : g > 2 || g < 0 ? INK.yellow : INK.green
  if (!u.setup.load.on) return 0
  if (u.setup.load.style === 'digital' || a.narrow) {
    box(c, a.air.x, a.air.y, a.air.w, 25, 5, 'rgba(0,0,0,0.6)')
    write(c, `${decimals(g, 1)}G`, a.air.x + a.air.w / 2, a.air.y + 13, 18, ink, 'center')
    return 27
  }
  const x = b.x - 22, top = b.y + 6, high = 228, y = (v: number) => top + ((4 - clamp(v, -1, 4)) / 5) * high
  box(c, x - 22, top - 8, 34, high + 16, 4, INK.glass)
  for (const [from, to, colour] of [[-1, -0.5, BAND.red], [-0.5, 0, BAND.yellow], [0, 2, BAND.green], [2, 3, BAND.yellow], [3, 4, BAND.red]] as const) box(c, x + 5, y(to), 5, y(from) - y(to), 0, colour)
  for (let v = -1; v <= 4; v++) { line(c, [[x - 2, y(v)], [x + 10, y(v)]], INK.white, 1.6); write(c, String(v), x - 7, y(v), 16, INK.white, 'right') }
  for (const v of [u.extreme.least, u.extreme.most]) shape(c, [[x + 12, y(v)], [x + 18, y(v) - 5], [x + 18, y(v) + 5]], INK.white)
  shape(c, [[x - 62, y(g) - 12], [x - 8, y(g) - 12], [x + 4, y(g)], [x - 8, y(g) + 12], [x - 62, y(g) + 12]], INK.black, INK.white, 1.2)
  write(c, `${decimals(g, 1)}G`, x - 12, y(g), 17, ink, 'right')
  return 0
}

// ---- altitude ----

export function altitudes(c: Context, u: Unit, s: Suite, a: Frame): void {
  const f = s.flight, b = a.altitude, now = s.altitude / FOOT, per = 0.39, left = b.x, bare = extreme(u, s) // dots a foot
  const y = (v: number) => a.level + (now - v) * per
  box(c, b.x, b.y, b.w, b.h, 0, INK.glass)
  within(c, b.x, b.y, b.w, b.h, () => {
    const under = height(u, s)
    if (under !== null && y(now - under / FOOT) < b.y + b.h) hatch(c, b, Math.max(b.y, y(now - under / FOOT)))
    for (let n = Math.floor((now - 330) / 20) * 20; n < now + 330; n += 20) {
      if (n % 100 !== 0) { if (n % 20 === 0) line(c, [[left, y(n)], [left + 9, y(n)]], INK.white, 1.6); continue }
      line(c, [[left, y(n)], [left + 17, y(n)]], INK.white, 2.2)
      const far = Math.abs(y(n) - a.level)
      if (far > 18) thousands(c, n, b.x + b.w - 5, y(n), 21, INK.white)
    }
    const trend = (f.climb * 6) / FOOT
    if (Math.abs(trend) > 10) line(c, [[left + 2, a.level], [left + 2, y(now + trend)]], INK.magenta, 4)
  })
  const bug = s.bugs.altitude, t = u.altitude, fresh = u.clock - t.since < 5
  if (bug !== null && !bare) within(c, b.x - 2, b.y, b.w, b.h, () => pip(c, left, clamp(y(bug / FOOT), b.y, b.y + b.h), 'right'))
  minimums(c, u, s, a, y)
  readout(c, left + 9, a.level, b.w - 11, 30, 'left', INK.black)
  counter(c, Math.max(-1000, now), b.x + b.w - 5, a.level, 25, 20, INK.white, 58)
  if (bare) return
  // the altitude chosen, over the tape: it turns black on cyan within 1,000 ft, and flashes within 200 and past them (3-41)
  const chosen = u.control.which === 'altitude', x = b.x, top = b.y - 30, lit = fresh && t.near !== 'far' && (t.near === 'near' && !t.strayed ? true : blinks(u.clock)), ground = lit ? (t.strayed ? INK.yellow : INK.cyan) : null
  box(c, x, top, b.w, 30, [4, 4, 0, 0], ground ?? (chosen ? fall(c, top, 30, '#0d8791', '#06444c') : fall(c, top, 30, '#1c2a5e', '#05070f')), chosen ? INK.cyan : INK.edge, 1.4)
  pip(c, x + 6, top + 15, 'right')
  const ink = ground ? INK.black : t.strayed && fresh ? INK.yellow : INK.cyan
  if (bug === null) write(c, '– – –', x + b.w - 14, top + 16, 21, ink, 'right'); else thousands(c, Math.round(bug / FOOT), x + b.w - 7, top + 16, 21, ink)
  // the target of the path down, beside it (3-24)
  const v = s.source === 'gps' ? vertical(s.navigator, here(s)) : null
  if (v) { const word = String(Math.round(v.target.altitude / FOOT)), wide = width(c, word, 18) + 14, at = a.narrow ? x + b.w - wide : x + b.w + 2, high = a.narrow ? top - 27 : top; box(c, at, high, wide, 26, 4, 'rgba(0,0,0,0.7)'); write(c, word, at + wide / 2, high + 12, 18, INK.magenta, 'center'); const rule = v.target.leg.chosen?.rule; if (rule !== 'below') line(c, [[at + 6, high + 23], [at + wide - 6, high + 23]], INK.magenta, 1.6); if (rule !== 'above') line(c, [[at + 6, high + 2], [at + wide - 6, high + 2]], INK.magenta, 1.6) }
}
// thousands writes an altitude with its last three figures smaller.
export function thousands(c: Context, feet: number, right: number, y: number, size: number, ink: string): void {
  const text = String(Math.abs(feet)), last = text.length > 3 ? text.slice(-3) : text, first = text.length > 3 ? text.slice(0, -3) : '', wide = width(c, last, size * 0.84)
  write(c, last, right, y, size * 0.84, ink, 'right')
  if (first || feet < 0) write(c, `${feet < 0 ? '-' : ''}${first}`, right - wide - 0.5, y, first ? size : size * 0.84, ink, 'right')
}
function hatch(c: Context, b: Box, top: number): void { // the ground by the radar altimeter
  within(c, b.x, top, b.w, b.y + b.h - top, () => {
    box(c, b.x, top, b.w, b.y + b.h - top, 0, 'rgba(58, 34, 0, 0.75)')
    for (let k = -b.w; k < b.h + b.w; k += 15) line(c, [[b.x, top + k], [b.x + b.w, top + k + b.w]], INK.white, 2)
  })
  line(c, [[b.x, top], [b.x + b.w, top]], INK.white, 2)
}
export const TESTED = 15 // s the radar altimeter's test runs (3-90)
export const testing = (u: Unit): boolean => u.radar !== null && u.clock - u.radar < TESTED
// height is the radar altimeter's, as far as it is shown: to 2,500 ft, and 50 ft while it is tested.
export const height = (u: Unit, s: Suite): number | null => (testing(u) ? 50 * FOOT : s.flight.height !== null && s.flight.height <= 2500 * FOOT ? Math.max(0, s.flight.height) : null)
function minimums(c: Context, u: Unit, s: Suite, a: Frame, y: (v: number) => number): void { // a bracket: cyan, white within 100 ft, yellow at them (3-45)
  const m = s.minimum, b = a.altitude, f = s.flight
  if (m.kind === 'off') return
  const radar = m.kind === 'height', over = radar ? (f.height === null ? Infinity : f.height - m.altitude) : s.altitude - m.altitude, value = m.altitude / FOOT
  const calm = u.compensation?.temperature != null ? INK.magenta : INK.cyan, ink = f.grounded ? calm : m.stage === 'called' && over <= 50 * FOOT ? INK.yellow : over <= 100 * FOOT ? INK.white : calm
  const at = y(radar ? s.altitude / FOOT - over / FOOT : value), seen = at > b.y && at < b.y + b.h, bracket = (x: number, v: number) => line(c, [[x + 14, v - 13], [x + 9, v - 4], [x + 2, v], [x + 9, v + 4], [x + 14, v + 13]], ink, 3)
  if (seen) { within(c, b.x, b.y, b.w, b.h, () => bracket(b.x, at)); return }
  const foot = b.y + b.h - 24
  box(c, b.x, foot, b.w, 24, 0, INK.black, INK.edge, 1)
  bracket(b.x + 2, foot + 12)
  if (radar) write(c, 'RA', b.x + 21, foot + 12, 13, ink)
  write(c, String(Math.round(value)), b.x + b.w - 6, foot + 12, 19, ink, 'right')
}

// ---- climb ----

const MARKS = [500, 1000, 2000, 3000]
// share is how far up its scale a climb stands: opened out about nought.
const share = (feet: number): number => { const v = Math.min(Math.abs(feet), 3400), p = v < 500 ? (v / 500) * 0.3 : v < 1000 ? 0.3 + ((v - 500) / 500) * 0.22 : 0.52 + ((v - 1000) / 2000) * 0.42; return Math.sign(feet) * p }
export function climbing(c: Context, u: Unit, s: Suite, a: Frame): void {
  const g = a.climb, now = s.flight.climb / MINUTE, bug = u.fitted.climb && !extreme(u, s) && s.bugs.climb !== null ? s.bugs.climb / MINUTE : null, v = s.source === 'gps' ? vertical(s.navigator, here(s)) : null, need = v && !extreme(u, s) ? (v.descent > 0 ? null : v.path / MINUTE) : null
  if (!g.arc) { // straight, by the altitude tape
    const y = (n: number) => g.y - clamp(share(n) / 0.94, -1, 1) * (g.h - 12)
    box(c, g.x + 1, g.y - g.h, g.w - 1, 2 * g.h, [0, 6, 6, 0], INK.glass)
    for (const n of MARKS) for (const way of [-1, 1]) { line(c, [[g.x + 1, y(n * way)], [g.x + 9, y(n * way)]], INK.white, 2); if (n >= 1000) write(c, String(n / 1000), g.x + 13, y(n * way), 16, INK.white) }
    if (bug !== null) pip(c, g.x + 1, y(bug), 'right')
    if (need !== null) chevron(c, g.x + 1, y(need), 1)
    const at = y(now), text = Math.abs(now) > 100 ? String(Math.round(now / 50) * 50) : ''
    shape(c, [[g.x + 2, at], [g.x + 10, at - 9], [g.x + g.w + 26, at - 9], [g.x + g.w + 26, at + 9], [g.x + 10, at + 9]], INK.black, '#7d858d', 1)
    write(c, text, g.x + g.w - 2, at, text.length > 4 ? 10 : 12, INK.white, 'right')
    return
  }
  // an arc about a middle at its right, marked in hundreds of feet a minute
  const r = 150, x = g.x + r, at = (n: number, away: number): [number, number] => { const angle = share(n) * 46 * D; return [x - away * Math.cos(angle), g.y - away * Math.sin(angle)] }
  c.beginPath()
  c.arc(x, g.y, r, Math.PI - 45.5 * D, Math.PI + 45.5 * D)
  c.lineTo(g.x + g.w, g.y - g.h)
  c.lineTo(g.x + g.w, g.y + g.h)
  c.closePath()
  c.save()
  c.clip()
  box(c, g.x, g.y - g.h - 2, g.w, 2 * g.h + 4, 0, INK.glass)
  c.restore()
  for (let n = 100; n <= 3000; n += n < 1000 ? 100 : 500) for (const way of [-1, 1]) { const big = MARKS.includes(n); line(c, [at(n * way, r), at(n * way, r - (big ? 17 : 10))], INK.white, big ? 2.4 : 1.6) }
  for (const [n, word] of [[500, '5'], [1000, '10'], [3000, '30']] as const) for (const way of [-1, 1]) { const [u_, v_] = at(n * way, r - 30); write(c, word, u_, v_, 18, INK.white, 'center') }
  if (bug !== null) { const [bx, by] = at(bug, r); c.save(); c.translate(bx, by); c.rotate(share(bug) * 46 * D); pip(c, 0, 0, 'right'); c.restore() }
  if (need !== null) { const [bx, by] = at(need, r - 4); chevron(c, bx, by, 1) }
  const [tip, level] = at(now, r - 2), back = at(now, r - 66)
  if (Math.abs(now) <= 300) line(c, [back, [tip, level]], INK.white, 5) // its figures only beyond 300 ft/min
  else {
    line(c, [back, [tip, level]], INK.white, 4)
    const word = String(Math.round(now / 50) * 50), wide = width(c, word, 17) + 9 // a helicopter's stays where it is (3-48)
    box(c, g.x + 46 - wide / 2, g.y - 11, wide, 22, 3, INK.black, INK.white, 1.4)
    write(c, word, g.x + 46, g.y + 1, 17, INK.white, 'center')
  }
}
const chevron = (c: Context, x: number, y: number, way: number): void => line(c, [[x + 12 * way, y - 9], [x, y], [x + 12 * way, y + 9]], INK.magenta, 4)

// ---- the path down ----

function rail(c: Context, a: Frame, letter: string, ink: string): Box {
  const b = { x: a.altitude.x - 27, y: a.altitude.y + 10, w: 25, h: 220 }
  box(c, b.x, b.y, b.w, b.h, 0, INK.glass)
  write(c, letter, b.x + b.w / 2, b.y + 11, 19, ink, 'center', 600)
  line(c, [[b.x, b.y + 22], [b.x + b.w, b.y + 22]], '#9aa3ac', 1)
  for (const n of [-2, -1, 1, 2]) { c.beginPath(); c.arc(b.x + b.w / 2, a.level + n * 42, 4, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 1.6; c.stroke() }
  line(c, [[b.x, a.level], [b.x + b.w, a.level]], INK.white, 2.4)
  return b
}
const diamond = (c: Context, x: number, y: number, r: number, fill: string | null, edge: string): void => shape(c, [[x, y - r], [x + r, y], [x, y + r], [x - r, y]], fill, edge, 2)
const plate = (c: Context, a: Frame, last: string): void => { const x = a.altitude.x - 26; box(c, x, a.level - 52, 22, 104, 2, INK.glass); 'NO'.split('').forEach((l, i) => write(c, l, x + 11, a.level - 38 + i * 24, 20, INK.white, 'center')); `G${last}`.split('').forEach((l, i) => write(c, l, x + 11, a.level + 16 + i * 24, 20, INK.white, 'center')) }
// slopes is the scale of the glideslope, the glidepath or the path to an altitude, left of the altitude tape.
export function slopes(c: Context, u: Unit, s: Suite, a: Frame): boolean {
  const p = path(s), plan = s.navigator.plan, off = s.source === 'gps' ? null : s.heard[s.source], x = a.altitude.x - 14.5, y = (share_: number) => a.level + clamp(share_, -1, 1) * 84
  const turned = (way: number) => Math.abs(Math.atan2(Math.sin(way), Math.cos(way)))
  if (off?.kind === 'LOC') {
    const course = off.course ?? s.course[s.source as 'nav1' | 'nav2'] + s.variation
    if (turned(s.flight.heading - course) > 107 * D) return false // on the back course it means nothing
    if (!p) { plate(c, a, 'S'); return true }
    rail(c, a, 'G', INK.green)
    diamond(c, x, y(p.deviation), 8, INK.green, '#004d00')
    return true
  }
  const v = s.source === 'gps' ? vertical(s.navigator, here(s)) : null
  if (p) { rail(c, a, 'G', INK.magenta); diamond(c, x, y(p.deviation), 8, INK.magenta, '#4d004d'); return true }
  if (s.source === 'gps' && s.navigator.phase === 'approach' && plan.approach?.vertical) { plate(c, a, 'P'); return true }
  const h = u.setup.preview ? (['nav1', 'nav2'] as const).map((n) => s.heard[n]).find((n) => n?.kind === 'LOC' && n.slope) : null
  if (v && Math.abs(v.descent) < 1 * 1852 * 5) {
    rail(c, a, 'V', INK.magenta)
    const at = y(v.deviation / (500 * FOOT))
    line(c, [[x + 9, at - 9], [x - 8, at], [x + 9, at + 9]], INK.magenta, 4)
    if (h) diamond(c, x, y(h.slope!.deviation), 7, null, '#b9c0c8')
    return true
  }
  if (h && plan.approach) { rail(c, a, 'G', '#b9c0c8'); diamond(c, x, y(h.slope!.deviation), 8, null, '#b9c0c8'); return true } // the glideslope to come, in grey (3-69)
  return false
}

// ---- fields under and beside the tapes ----

export function radar(c: Context, u: Unit, s: Suite, w: World, a: Frame, shift: boolean): void { // the height left of the altitude tape
  const h = height(u, s), x = a.altitude.x - 8 - (shift ? 26 : 0), y = a.narrow ? a.level + 98 : a.level + 100, wide = 92
  const show = (name: string, words: string, ink: string) => { box(c, x - wide, y - 13, wide, 26, 5, 'rgba(0,0,0,0.72)'); write(c, name, x - wide + 6, y, 15, INK.white); write(c, words, x - 6, y, 20, ink, 'right') }
  if (h !== null) {
    const m = s.minimum, low = m.kind === 'height' && m.stage === 'called' && !s.flight.grounded && h <= m.altitude + 50 * FOOT, feet = h / FOOT, round = feet < 200 ? 5 : feet < 1500 ? 10 : 50
    show('RA', String(Math.round(feet / round) * round), low ? INK.yellow : INK.white)
    return
  }
  if (!u.setup.height) return
  const ground = w.relief?.at(s.flight.place) ?? null
  if (!ground) { box(c, x - wide, y - 13, wide, 26, 5, 'rgba(0,0,0,0.72)'); write(c, 'AGL FAIL', x - wide / 2, y, 16, INK.yellow, 'center'); return }
  const above = s.flight.place.altitude - Math.max(0, ground.height)
  if (above <= 2500 * FOOT) show('AGL', String(Math.round(Math.max(0, above) / FOOT / 10) * 10), INK.magenta)
}
// weather is the air's temperature or density altitude, then the wind (3-78 to 3-80).
export function air(c: Context, u: Unit, s: Suite, a: Frame): void {
  const f = s.flight, g = a.air, t = u.setup.temperature, room = u.setup.units
  let y = g.y + loads(c, u, s, a)
  const field = (h: number) => box(c, g.x, y, g.w, h, 5, 'rgba(0,0,0,0.6)')
  if (t.show !== 'none') {
    field(26)
    const mach = f.true / Math.sqrt(1.4 * 287.05 * (f.outside + 273.15)), standard_ = 15 - 0.0019812 * (f.pressure / FOOT)
    if (t.show === 'density') { write(c, 'DALT', g.x + 6, y + 13, 14, INK.white); write(c, String(Math.round((room.altitude === 'feet' ? density(s) / FOOT : density(s)) / 10) * 10), g.x + g.w - 6, y + 13, 18, INK.white, 'right') } else {
      const celsius = t.reference === 'static' ? f.outside : t.reference === 'total' ? (f.outside + 273.15) * (1 + 0.2 * mach * mach) - 273.15 : f.outside - standard_
      const value = t.reference === 'standard' ? { text: `${celsius >= 0 ? '+' : ''}${Math.round(room.temperature === 'celsius' ? celsius : celsius * 1.8)}`, unit: room.temperature === 'celsius' ? '°C' : '°F' } : temperature(celsius, room)
      write(c, { static: 'SAT', total: 'TAT', standard: 'ISA' }[t.reference], g.x + 6, y + 13, 15, INK.white)
      put(c, value, g.x + g.w - 5, y + 13, 19, INK.white, 'right')
    }
    y += 29
  }
  if (u.setup.wind) {
    field(62)
    const size = { nautical: KNOT, statute: 0.44704, metric: 1 / 3.6, metres: 1 }[room.wind], speed = f.wind.speed / size
    if (f.speed < 30 * KNOT) { write(c, 'No Wind', g.x + g.w / 2, y + 20, 18, INK.white, 'center'); write(c, 'Data', g.x + g.w / 2, y + 42, 18, INK.white, 'center') } else if (f.wind.speed <= 2.5 * KNOT) { write(c, 'Wind', g.x + g.w / 2, y + 20, 18, INK.white, 'center'); write(c, 'Calm', g.x + g.w / 2, y + 42, 18, INK.white, 'center') } else {
      const from = f.wind.from - f.heading, head = Math.cos(from) * speed, side = Math.abs(Math.sin(from) * speed)
      c.save()
      c.translate(g.x + 22, y + 21)
      c.rotate(from + Math.PI)
      line(c, [[0, 14], [0, -4]], INK.white, 3)
      shape(c, [[0, -15], [6, -3], [-6, -3]], INK.white)
      c.restore()
      ;[[head >= 0 ? 'H' : 'T', Math.abs(head)], ['X', side]].forEach(([name, v], i) => { write(c, name as string, g.x + 48, y + 12 + i * 17, 15, INK.white); write(c, String(Math.round(v as number)), g.x + g.w - 6, y + 12 + i * 17, 17, INK.white, 'right') })
      write(c, `${bearing(f.wind.from - (room.angle === 'true' ? 0 : room.angle === 'user' ? room.offset : s.variation))}°`, g.x + 5, y + 50, 16, INK.white)
      write(c, '@', g.x + 53, y + 50, 14, INK.label, 'center')
      write(c, String(Math.round(speed)), g.x + g.w - 6, y + 50, 17, INK.white, 'right')
    }
    y += 65
  }
  if (room.angle === 'user') { field(24); write(c, 'VAR', g.x + 6, y + 12, 14, INK.white); write(c, `${Math.abs(Math.round(room.offset / D))}°${room.offset < 0 ? 'W' : 'E'}`, g.x + g.w - 6, y + 12, 17, INK.white, 'right') }
}
export function beacon(c: Context, s: Suite, a: Frame): void { // the marker passed (3-88)
  const m = s.heard.marker
  if (!m) return
  const x = a.altitude.x - 15, y = a.altitude.y - 14
  box(c, x - 11, y - 13, 22, 26, 3, { O: '#40c4d8', M: '#ff8a1f', I: '#ffffff' }[m], INK.black, 1)
  write(c, m, x, y, 20, INK.black, 'center', 700)
}
export { pip as mark }
