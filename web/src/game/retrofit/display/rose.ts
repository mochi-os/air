// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The compass: a card that turns with the heading, the course needle and its scale, the
// bearing pointers, the same course on a bar above it, or in place of all that a map
// inside the card. Below it, the leg being flown.
// (190-01717-10 Rev U, 3-51 to 3-66, 3-70 to 3-77, 3-81 to 3-86, 4-2 to 4-9.)

import { type Chart, chart, type Kit, tag } from '../chart'
import { observe, type Reading } from '../../garmin/guidance'
import { signed, turned } from '../../garmin/path'
import type { Leg } from '../../garmin/plan'
import { bearing, box, clamp, clock, type Context, craft, D, decimals, INK, KNOT, line, MILE, put, shape, sign, width, write } from '../paint'
import { type Needle, needle, reading, type Suite, type World } from '../suite'
import { distance } from '../units'
import type { Box, Frame } from './attitude'
import { station } from './controls'
import { plot } from './legs'
import { blinks, type Pointer, type Unit } from './state'

const GREY = '#b4bac1'
const CARD = ['N', '3', '6', 'E', '12', '15', 'S', '21', '24', 'W', '30', '33']
const LIMIT = 107 * D // past this the needle's sense is turned about (3-66)
// spun is the heading the card shows: the compass's, or the free gyro's.
export const spun = (u: Unit, s: Suite): number => turned(s.flight.heading - s.variation + (u.gyro ?? 0))
export const colour = (n: Needle): string => (n.source === 'gps' ? INK.magenta : INK.green)
export const label = (n: Needle): string => (n.source === 'gps' ? 'GPS1' : `${n.localiser ? 'LOC' : 'VOR'}${n.source === 'nav1' ? 1 : 2}`)
export const phase = (s: Suite, n: Needle): string => (n.source !== 'gps' ? n.name : reading(s)?.leg.path.startsWith('V') ? 'HDG LEG' : n.phase)
// preview is the localiser an approach leads to while the satellites still guide: shown in grey (3-69).
export function preview(u: Unit, s: Suite): Needle | null {
  if (!u.setup.preview || s.source !== 'gps' || !s.navigator.plan.approach) return null
  const n = (['nav1', 'nav2'] as const).map((x) => needle(s, x)).find((x) => x.localiser || (x.name && s.navigator.phase === 'approach' && x.source === 'nav1'))
  return n ?? null
}
// swing is the needle's place, turned about where the sense would be wrong.
export const swing = (n: Needle, heading: number): number | null => (n.across === null ? null : Math.abs(signed(heading - n.course)) > LIMIT ? n.across : -n.across)

// ---- the standard compass ----

function ticks(c: Context, r: number, heading: number, from = -180, to = 180): void {
  for (let n = 0; n < 72; n++) {
    const a = signed(n * 5 * D - heading)
    if (a < from * D || a > to * D) continue
    const big = n % 2 === 0, sin = Math.sin(a), cos = -Math.cos(a)
    line(c, [[(r - 1) * sin, (r - 1) * cos], [(r - (big ? 13 : 8)) * sin, (r - (big ? 13 : 8)) * cos]], INK.white, 1.8)
    if (n % 6 === 0) {
      c.save()
      c.rotate(a)
      write(c, CARD[n / 6], 0, -r + 26, n % 18 === 0 ? 19 : 17, INK.white, 'center', 600)
      c.restore()
    }
  }
}
function edge(c: Context, u: Unit, s: Suite, r: number, heading: number): void { // the marks round it: the quarters, the bug, the track and the turn
  for (let n = 45; n < 360; n += 45) line(c, [[(r + 3) * Math.sin(n * D), -(r + 3) * Math.cos(n * D)], [(r + 12) * Math.sin(n * D), -(r + 12) * Math.cos(n * D)]], INK.white, 2)
  const f = s.flight, turning = f.turn, sweep = clamp(turning * 6, -24 * D, 24 * D) // where six seconds more of this turn would bring the nose
  if (!f.grounded || Math.abs(turning) > 0.5 * D) {
    if (Math.abs(sweep) > 0.8 * D) {
      c.beginPath()
      c.arc(0, 0, r + 5, -Math.PI / 2 + Math.min(0, sweep), -Math.PI / 2 + Math.max(0, sweep))
      c.strokeStyle = INK.magenta
      c.lineWidth = 5
      c.stroke()
    }
    if (Math.abs(turning) > 4 * D) { c.save(); c.rotate(sweep); shape(c, [[0, -r - 12], [Math.sign(turning) * 11, -r - 5], [0, -r + 2]], INK.magenta); c.restore() }
    for (const n of [-18, -9, 9, 18]) line(c, [[(r + 2) * Math.sin(n * D), -(r + 2) * Math.cos(n * D)], [(r + 9) * Math.sin(n * D), -(r + 9) * Math.cos(n * D)]], INK.white, 1.8) // half and standard rate
  }
  if (f.speed > 5 * KNOT) { c.save(); c.rotate(signed(f.track - s.variation - heading)); shape(c, [[0, -r - 3], [6, -r + 7], [0, -r + 17], [-6, -r + 7]], INK.magenta, '#3a003a', 1); c.restore() }
  c.save()
  c.rotate(signed(s.bugs.heading - heading))
  if (u.clock - u.reference < 5) { c.setLineDash([9, 7]); line(c, [[0, -r + 2], [0, -14]], INK.cyan, 2); c.setLineDash([]) } // to turn on to, while it is being set (3-54)
  shape(c, [[-11, -r - 1], [-5, -r - 1], [0, -r + 6], [5, -r - 1], [11, -r - 1], [11, -r + 10], [-11, -r + 10]], INK.cyan, '#003f44', 0.8)
  c.restore()
  shape(c, [[0, -r + 4], [8, -r - 9], [-8, -r - 9]], INK.white, INK.black, 0.8)
}
// source_ is a bearing pointer's: where it points, the station's name and how far, as far as it is received.
export function pointed(s: Suite, from: Pointer): { bearing: number; name: string; distance: number | null } | null {
  if (from === 'gps') { const r = reading(s); return r?.leg.place ? { bearing: turned(r.bearing - s.variation), name: r.leg.name, distance: r.distance } : null }
  const h = s.heard[from]
  return h?.kind === 'VOR' ? { bearing: turned(h.radial + Math.PI - h.variation), name: h.identifier, distance: h.ranging ? h.distance : null } : null
}
function pointers(c: Context, u: Unit, s: Suite, r: number, inner: number, heading: number): void {
  u.setup.pointers.forEach((p, i) => {
    const at = p.on ? pointed(s, p.source) : null
    if (!at) return
    c.save()
    c.rotate(at.bearing - heading)
    const ink = INK.cyan, thin = 2.2
    if (i === 0) {
      line(c, [[0, -r + 15], [0, -inner - 2]], ink, thin)
      line(c, [[-11, -r + 32], [0, -r + 17], [11, -r + 32]], ink, thin)
      line(c, [[0, inner + 2], [0, r - 15]], ink, thin)
    } else {
      line(c, [[-4.5, -r + 25], [-4.5, -inner - 2]], ink, thin)
      line(c, [[4.5, -r + 25], [4.5, -inner - 2]], ink, thin)
      line(c, [[-13, -r + 33], [0, -r + 16], [13, -r + 33]], ink, thin)
      line(c, [[-4.5, r - 15], [-4.5, inner + 2], [4.5, inner + 2], [4.5, r - 15]], ink, thin)
    }
    c.restore()
  })
}
function course(c: Context, n: Needle, heading: number, r: number, ink: string, dashed: boolean): void { // the pointer, its bar moved to the side by the deviation, and which way the station is
  const double = n.source === 'nav2', off = n.across, full = r * 0.52
  c.save()
  c.rotate(n.course - heading)
  if (dashed) c.setLineDash([9, 7])
  const bar = (x: number, from: number, to: number) => { if (double) for (const d of [-3, 3]) line(c, [[x + d, from], [x + d, to]], ink, 1.8); else line(c, [[x, from], [x, to]], ink, dashed ? 3 : 4) }
  bar(0, -r + (double ? 28 : 34), -r * 0.44)
  bar(0, r * 0.44, r - 14)
  c.setLineDash([])
  shape(c, [[0, -r + 12], [9, -r + 28], [-9, -r + 28]], double ? null : ink, ink, double ? 2 : 1)
  if (off !== null) {
    if (dashed) c.setLineDash([9, 7])
    bar(clamp(-off, -1.15, 1.15) * full, -r * 0.4, r * 0.4) // toward the course: right of it, the bar lies left
    c.setLineDash([])
    if (!dashed && !(n.localiser)) { const way = n.from ? -1 : 1; shape(c, [[0, -r * 0.44 * way - 12 * way], [8, -r * 0.44 * way], [-8, -r * 0.44 * way]], ink) }
  }
  if (!dashed) for (const x of [-1, -0.5, 0.5, 1]) { c.beginPath(); c.arc(x * full, 0, 3.6, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 1.6; c.stroke() }
  c.restore()
}
function standard(c: Context, u: Unit, s: Suite, a: Frame): void {
  const { x, y, r } = a.rose, heading = spun(u, s), n = needle(s), ink = colour(n), inner = r * 0.62, ahead = preview(u, s)
  c.save()
  c.translate(x, y)
  c.beginPath()
  c.arc(0, 0, r, 0, 7)
  c.fillStyle = 'rgba(8, 9, 12, 0.72)'
  c.fill()
  const shown = u.setup.pointers.some((p) => p.on && pointed(s, p.source))
  c.beginPath()
  c.arc(0, 0, inner, 0, 7)
  c.fillStyle = 'rgba(0, 0, 0, 0.35)'
  c.fill()
  if (shown) { c.strokeStyle = 'rgba(230,235,240,0.55)'; c.lineWidth = 1.4; c.stroke() } // it parts the pointers from the needle (3-73)
  ticks(c, r, heading)
  pointers(c, u, s, r, inner, heading)
  // what guides, and how closely, in the middle, clear of the needle
  const word = phase(s, n)
  write(c, label(n), -46, -24, 17, ink, 'center')
  if (word) write(c, word, 46, -24, word.length > 5 ? 14 : 17, ink, 'center')
  if (ahead) { write(c, ahead.name || label(ahead), -44, 26, 16, GREY, 'center'); write(c, `${bearing(ahead.course)}°`, 44, 26, 16, GREY, 'center'); course(c, ahead, heading, r, GREY, true) }
  if (n.source !== 'gps' || n.name) course(c, n, heading, r, ink, false)
  const off = n.source === 'gps' && n.across !== null && Math.abs(n.across) >= 1 ? reading(s) : null
  if (off) { const v = distance(Math.abs(off.across), u.setup.units), t = Math.abs(off.across) < 99 * MILE && u.setup.units.distance === 'nautical' ? { ...v, text: decimals(Math.abs(off.across) / MILE, Math.abs(off.across) < 10 * MILE ? 2 : 1) } : v; box(c, -56, 32, 112, 24, 3, 'rgba(0,0,0,0.75)'); write(c, 'XTK', -50, 44, 15, ink); put(c, t, 51, 44, 17, ink, 'right') }
  craft(c, 26, s.profile.rotor, INK.white, INK.black)
  edge(c, u, s, r, heading)
  c.restore()
  // the pointers' windows either side of the foot
  u.setup.pointers.forEach((p, i) => { if (p.on) pane(c, u, s, i ? a.needles.right : a.needles.left, p.source, i === 1) })
}
function pane(c: Context, u: Unit, s: Suite, b: Box, from: Pointer, double: boolean): void {
  const at = pointed(s, from), word = { gps: 'GPS 1', nav1: 'NAV 1', nav2: 'NAV 2' }[from], tall = !!at, y = tall ? b.y - 36 : b.y, x = b.x
  box(c, x, y, b.w, tall ? b.h + 36 : b.h, 6, 'rgba(0,0,0,0.6)')
  line(c, double ? [[x + 6.5, y + 20], [x + 6.5, y + 9]] : [[x + 9, y + 20], [x + 9, y + 5]], INK.cyan, 1.8)
  if (double) line(c, [[x + 11.5, y + 20], [x + 11.5, y + 9]], INK.cyan, 1.8)
  line(c, [[x + 3, y + 11], [x + 9, y + 4], [x + 15, y + 11]], INK.cyan, 1.8)
  write(c, word, x + 22, y + 12, 16, INK.white)
  if (!at) return
  const ink = from === 'gps' ? INK.magenta : INK.green
  write(c, at.name, x + 8, y + 31, 16, ink)
  put(c, distance(at.distance, u.setup.units), x + b.w - 5, y + 49, 16, ink, 'right')
}

// ---- the map in the card ----

export const MAPPED = [1, 2.5, 5, 7.5, 10, 15, 25, 50, 100, 150, 250].map((n) => n * MILE) // the scales it goes through (4-3): a guess
export function reach(u: Unit, clicks: number): void {
  const o = u.setup.rose, at = MAPPED.findIndex((n) => n >= o.range * 0.999)
  o.range = MAPPED[clamp(at + clicks, 0, MAPPED.length - 1)]
}
function mapped(c: Context, k: Kit, u: Unit, s: Suite, w: World, a: Frame): void {
  const { x } = a.rose, r = a.rose.ring, y = a.rose.y - a.rose.r + r, o = u.setup.rose, heading = spun(u, s), n = needle(s)
  const m: Chart = {
    ...chart(o.range), up: 'heading', topography: o.topography, terrain: o.terrain, motion: 'none', vector: 0, ring: false, extended: false,
    shown: { plan: true, missed: true, vor: false, ndb: false, dme: false, fix: false, large: false, medium: false, small: false, heliport: false, runways: true, airspaces: false, airways: false, obstacles: o.obstacles && o.range <= 5 * MILE, lines: o.obstacles && o.range <= 5 * MILE, traffic: o.traffic && o.range <= 20 * MILE },
  }
  c.save()
  c.beginPath()
  c.arc(x, y, r, 0, 7)
  c.clip()
  c.fillStyle = '#000'
  c.fillRect(x - r, y - r, 2 * r, 2 * r)
  plot(c, k, s, w, m, { key: 'rose', x: x - r, y: y - r, w: 2 * r, h: 2 * r, ring: r, size: 14, units: u.setup.units, plain: true })
  c.restore()
  c.save()
  c.translate(x, y)
  c.beginPath()
  c.arc(0, 0, r - 19, 0, 7)
  c.strokeStyle = 'rgba(0,0,0,0.45)'
  c.lineWidth = 38
  c.stroke()
  ticks(c, r, heading)
  if (n.source !== 'gps' || n.name) { // the course at the rim: the needle itself is on the bar above
    c.save()
    c.rotate(n.course - heading)
    shape(c, [[0, -r + 12], [9, -r + 28], [-9, -r + 28]], n.source === 'nav2' ? null : colour(n), colour(n), 2)
    line(c, [[0, r - 28], [0, r - 13]], colour(n), 4)
    c.restore()
  }
  edge(c, u, s, r, heading)
  hidden(c, s, r, heading, n)
  c.restore()
  tag(c, o.range, x - r * 0.74, y - r * 0.74, 13, u.setup.units)
}
// hidden is a small arc above the foot, with what the fields there cover of the rim (4-3).
function hidden(c: Context, s: Suite, r: number, heading: number, n: Needle): void {
  const marks = ([[s.bugs.heading, INK.cyan], [s.flight.speed > 5 * KNOT ? s.flight.track - s.variation : null, INK.magenta], [n.source !== 'gps' || n.name ? n.course : null, colour(n)]] as const).filter(([a]) => a !== null && Math.abs(signed(a - heading)) > 140 * D)
  if (!marks.length) return
  const inner = r * 0.62
  c.beginPath()
  c.arc(0, 0, inner, Math.PI / 2 - 40 * D, Math.PI / 2 + 40 * D)
  c.strokeStyle = INK.white
  c.lineWidth = 2
  c.stroke()
  for (const [a, ink] of marks) { c.save(); c.rotate(a! - heading); if (ink === INK.magenta) shape(c, [[0, -inner - 7], [5, -inner], [0, -inner + 7], [-5, -inner]], ink); else if (ink === INK.cyan) box(c, -7, -inner - 5, 14, 9, 0, ink); else shape(c, [[0, -inner - 8], [7, -inner + 4], [-7, -inner + 4]], ink); c.restore() }
}
export function rose(c: Context, k: Kit, u: Unit, s: Suite, w: World, a: Frame, bare: boolean): void {
  if (u.setup.rose.map && !bare) mapped(c, k, u, s, w, a); else standard(c, u, s, a)
}

// ---- the bar above it ----

export function deviation(c: Context, u: Unit, s: Suite, a: Frame): void {
  const b = a.bar, n = needle(s), ink = colour(n), middle = a.middle, half = 72, heading = spun(u, s), x = (share: number) => middle + clamp(share, -1.1, 1.1) * half, y = b.y + b.h / 2, word = phase(s, n), ahead = preview(u, s)
  box(c, b.x, b.y, b.w, b.h, 4, 'rgba(6, 7, 10, 0.86)')
  for (const at of [middle - half - 13, middle + half + 13]) line(c, [[at, b.y + 2], [at, b.y + b.h - 2]], '#8b949d', 1.2)
  for (const at of [-1, -0.5, 0.5, 1]) { c.beginPath(); c.arc(x(at), y, 3.7, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 1.6; c.stroke() }
  line(c, [[middle, b.y + 1], [middle, b.y + b.h - 1]], INK.white, 2)
  const near = n.source === 'gps' ? reading(s) : null, coming = near && near.time !== null && near.time < 10 && !near.suspended
  write(c, label(n), b.x + 28, y + 1, 16, ink, 'center')
  if (coming) { if (blinks(u.clock)) write(c, 'WPT', b.x + b.w - 28, y + 1, 17, INK.white, 'center') } else write(c, word, b.x + b.w - 28, y + 1, word.length > 5 ? 12 : 16, ink, 'center')
  if (ahead) { const at = swing(ahead, heading); if (at !== null) { const p = x(at); if (Math.abs(at) > 1) line(c, [[p - 5 * Math.sign(at), y - 8], [p + 4 * Math.sign(at), y], [p - 5 * Math.sign(at), y + 8]], GREY, 2); else shape(c, [[p, y - 8], [p + 8, y], [p, y + 8], [p - 8, y]], null, GREY, 2) } }
  const at = swing(n, heading)
  if (at !== null) {
    const p = x(at), down = Math.abs(signed(heading - n.course)) > LIMIT !== n.from
    if (n.localiser) shape(c, [[p, y - 9], [p + 8, y], [p, y + 9], [p - 8, y]], ink, INK.black, 0.8)
    else shape(c, down ? [[p - 8, y - 9], [p + 8, y - 9], [p, y + 10]] : [[p - 8, y + 9], [p + 8, y + 9], [p, y - 10]], ink, INK.black, 0.8)
  }
  // the flags that stand over it
  const flag = (text: string, x_: number, ground: string, tint: string) => { const w = width(c, text, 16) + 12; shape(c, [[x_, b.y], [x_, b.y - 17], [x_ + 5, b.y - 22], [x_ + w - 5, b.y - 22], [x_ + w, b.y - 17], [x_ + w, b.y]], ground); write(c, text, x_ + w / 2, b.y - 10, 16, tint, 'center') }
  const queued = s.messages.filter((m) => m.from === 'navigator')
  if (queued.length && (queued.every((m) => m.read) || blinks(u.clock))) flag('MSG', b.x + 1, INK.white, INK.black)
  if (n.source === 'gps' && s.navigator.observed !== null) flag('OBS', middle - 22, INK.black, INK.magenta)
  else if (n.source === 'gps' && s.navigator.suspended) flag('SUSP', middle - 26, INK.black, INK.magenta)
}

// ---- the leg flown ----

const ROLE = { initial: 'i', intermediate: '', final: 'f', missed: 'm' }
type Bend = 'on' | 'left' | 'right' | 'direct' | 'hold' | 'anti'
export function shaped(r: Reading): Bend {
  const path = r.leg.path
  if (path.startsWith('H')) return r.leg.turn === 'left' ? 'anti' : 'hold'
  if (path === 'RF' || path === 'AF') return r.leg.turn === 'left' ? 'left' : 'right'
  return path === 'DF' || path === 'CF' ? 'direct' : 'on'
}
function arrow(c: Context, kind: Bend, x: number, y: number, ink: string): void {
  if (kind === 'direct') { sign(c, 'direct', x, y, 22, ink); return }
  if (kind === 'hold' || kind === 'anti') {
    const way = kind === 'hold' ? 1 : -1
    c.beginPath()
    c.arc(x - 5, y, 5, Math.PI / 2, (Math.PI * 3) / 2)
    c.lineTo(x + 5, y - 5)
    c.arc(x + 5, y, 5, -Math.PI / 2, Math.PI / 2)
    c.closePath()
    c.strokeStyle = ink
    c.lineWidth = 2
    c.stroke()
    shape(c, [[x - 3 * way, y - 9], [x + 4 * way, y - 5], [x - 3 * way, y - 1]], ink)
    return
  }
  if (kind === 'left' || kind === 'right') { const way = kind === 'left' ? 1 : -1; c.beginPath(); c.moveTo(x - 11, y + 5 * way); c.quadraticCurveTo(x, y - 8 * way, x + 8, y + 2 * way); c.strokeStyle = ink; c.lineWidth = 2.4; c.stroke() } else line(c, [[x - 11, y], [x + 7, y]], ink, 2.6)
  shape(c, [[x + 13, y], [x + 4, y - 6], [x + 4, y + 6]], ink)
}
// status is the leg being flown, from and to and after, with what is left of it: in two rows, or in one where the flight display is narrow (3-77).
export function status(c: Context, u: Unit, s: Suite, b: Box): void {
  const r = s.source === 'gps' ? reading(s) : null
  if (!r) return
  const n = s.navigator, legs = n.legs, at = legs.indexOf(r.leg), before = at > 0 ? legs[at - 1] : null, after = !r.suspended && at + 1 < legs.length ? legs[at + 1] : null, one = b.h < 40
  box(c, b.x, b.y, b.w, b.h, [8, 8, 0, 0], 'rgba(0,0,0,0.75)')
  const size = one ? 16 : 18, direct = !before || shaped(r) === 'direct', mark = (l: Leg | null) => (!l ? '' : l.path.startsWith('H') && l.segment === 'missed' ? 'h' : l.role ? (ROLE[l.role] ?? '') : '')
  const d = distance(r.distance, u.setup.units), time = r.time !== null && r.time < 86400 ? clock(r.time, r.time >= 3600) : '__:__', room = one ? b.w - 150 : b.w - 12
  const wide = (l: Leg | null) => (l?.name ? width(c, l.name, size) + (mark(l) ? 20 : 0) + 6 : 0), arrows = 30
  let left = direct ? null : before, right = after?.name ? after : null, all = 0
  const sum = () => (all = wide(left) + arrows + wide(r.leg) + (right ? arrows + wide(right) : 0))
  if (sum() > room) { right = null; if (sum() > room) { left = null; sum() } } // the next goes first, then the one before
  let x = one ? b.x + 8 : b.x + b.w / 2 - all / 2
  const y = one ? b.y + b.h / 2 + 1 : b.y + b.h * 0.27
  const say = (l: Leg, ink: string) => {
    const letter = mark(l), long = width(c, l.name, size)
    write(c, l.name, x + 3, y, size, ink)
    if (letter) { c.beginPath(); c.arc(x + long + 14, y - 1, 8, 0, 7); c.fillStyle = ink; c.fill(); write(c, letter, x + long + 14, y - 1, 14, INK.black, 'center', 700) }
    x += wide(l)
  }
  if (left) say(left, INK.white)
  arrow(c, direct ? 'direct' : shaped(r), x + 15, y, INK.magenta)
  x += arrows
  say(r.leg, INK.magenta)
  if (right) { arrow(c, 'on', x + 15, y, INK.white); x += arrows; say(right, INK.white) }
  if (one) { put(c, d, b.x + b.w - 66, y, 16, INK.magenta, 'right'); write(c, time, b.x + b.w - 6, y, 16, INK.magenta, 'right'); return }
  const foot = b.y + b.h * 0.76
  write(c, 'GPS1', b.x + b.w * 0.12, foot, 15, INK.magenta, 'center')
  write(c, 'DIS', b.x + b.w * 0.31, foot, 14, INK.white)
  put(c, d, b.x + b.w * 0.31 + 30, foot, 17, INK.magenta)
  write(c, 'ETE', b.x + b.w * 0.67, foot, 14, INK.white)
  write(c, time, b.x + b.w * 0.67 + 32, foot, 17, INK.magenta)
}

// ---- the DME window ----

export function ranged(u: Unit, s: Suite): { source: 'nav1' | 'nav2'; name: string; distance: number | null; held: boolean } { // 3-81 to 3-86
  const t = u.setup.tuned, source = t.source === 'auto' ? station(s) : t.source, h = s.heard[source]
  return { source, name: h?.identifier ?? '', distance: h?.ranging ? h.distance : null, held: t.held !== null }
}
export function ranging(c: Context, u: Unit, s: Suite, b: Box): void {
  const g = ranged(u, s), t = u.setup.tuned.held ?? s.radio.tuned[g.source].active
  box(c, b.x, b.y, b.w, b.h, 6, 'rgba(0,0,0,0.78)', INK.edge, 1)
  write(c, g.source === 'nav1' ? 'DME1' : 'DME2', b.x + b.w / 2, b.y + 12, 15, INK.label, 'center')
  if (g.held && blinks(u.clock)) { box(c, b.x + b.w - 17, b.y + 4, 14, 16, 1, INK.white); write(c, 'H', b.x + b.w - 10, b.y + 12, 14, INK.black, 'center', 700) }
  write(c, decimals(t / 1e6, 2), b.x + 4, b.y + 32, 14, INK.white)
  write(c, g.name || '___', b.x + b.w - 4, b.y + 32, 14, INK.white, 'right')
  put(c, distance(g.distance, u.setup.units), b.x + b.w - 8, b.y + 51, 18, g.distance === null ? INK.white : INK.green, 'right')
}

// ---- the source of the needle ----

export const SOURCES: Pointer[] = ['gps', 'nav1', 'nav2']
export function choose(s: Suite, source: Pointer): void {
  s.source = source
  if (source !== 'gps') { const h = s.heard[source]; if (h?.course != null) s.course[source] = turned(h.course - h.variation) } // it turns the course to the localiser's own (3-65)
}
// prompted is whether the needle should be put to the localiser now: the key flashes until it is (3-62).
export function prompted(u: Unit, s: Suite): boolean {
  if (!u.setup.prompting || s.source !== 'gps') return false
  const r = reading(s), guidance = s.navigator.plan.approach?.guidance
  if (!r || r.leg.role !== 'final' || (guidance !== 'ils' && guidance !== 'localiser')) return false
  return SOURCES.some((x) => { if (x === 'gps') return false; const n = needle(s, x), h = s.heard[x]; return n.localiser && n.across !== null && Math.abs(n.across) < 1 && h?.course != null && Math.abs(signed(h.course - s.flight.track)) < 20 * D })
}
export const observing = (s: Suite, on: boolean): boolean => observe(s.navigator, on ? (reading(s)?.course ?? s.flight.track) : null)
