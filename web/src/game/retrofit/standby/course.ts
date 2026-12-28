// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The GI 275's HSI page and CDI page (50 to 60): the compass card, the course needle of
// the source chosen, the two bearing pointers, and the keys that choose the heading, the
// source and the course.

import { observe, read } from '../../garmin/guidance'
import { turned } from '../../garmin/path'
import { box, clamp, type Context, D, INK, line, put, shape, write } from '../paint'
import { here, reading, type Source, turn, unread } from '../suite'
import type { Widget } from '../touch'
import { distance, type Figure, span, wind } from '../units'
import { field, glide } from './attitude'
import { about, bug, diamond, lubber, MIDDLE, own, press, round, TONE, tone } from './glass'
import { type At, card, choose, cycle, deviation, focused, headed, located, nose, path, titled, written } from './state'

// chosen is the course as it stands: the plan's own, or what the pilot has turned.
export function course(x: At): { bearing: number; free: boolean } {
  const { s, u } = x, n = deviation(u, s)
  return u.source === 'gps' ? { bearing: n.course, free: s.navigator.observed !== null && located(u) } : { bearing: n.course, free: s.heard[u.source]?.kind !== 'LOC' }
}
// steer turns the course by clicks, a degree each: the receiver's, or the navigator's while it holds one course (54).
export function steer(x: At, clicks: number): void {
  const { s, u } = x
  if (u.source !== 'gps') { turn(s, u.source, clicks); return }
  if (s.navigator.observed === null) return
  observe(s.navigator, turned((Math.round(turned(s.navigator.observed - s.variation) / D) + clicks) * D + s.variation))
}
// direct sets the course straight to the station or the fix (53).
export function direct(x: At): void {
  const { s, u } = x
  if (u.source !== 'gps') { const h = s.heard[u.source]; if (h && h.course === null) s.course[u.source] = Math.round(turned(h.radial + Math.PI - h.variation) / D) * D; return }
  const r = reading(s)
  if (r && s.navigator.observed !== null) observe(s.navigator, r.bearing)
}
const held = (x: At): string => { const n = x.s.navigator; return x.u.source !== 'gps' || !located(x.u) ? '' : n.observed !== null ? 'OBS' : n.suspended ? 'SUSP' : '' }
// aside is how far off the track the aircraft is once the needle is against its stop (47).
const aside = (x: At): Figure | null => {
  if (x.u.source !== 'gps' || !located(x.u)) return null
  const r = reading(x.s)
  return r && Math.abs(r.across) > r.scale ? { text: `${r.across > 0 ? '←' : '→'}${distance(Math.abs(r.across), x.u.units).text}`, unit: distance(0, x.u.units).unit } : null
}
// ahead is the active fix, how far it is and how long.
function ahead(x: At, source: Source = x.u.source): { name: string; distance: number | null; time: number | null } {
  const { s, u } = x, n = deviation(u, s, source)
  if (source === 'gps') { const r = located(u) ? reading(s) : null; return { name: n.name, distance: r?.distance ?? null, time: r?.time ?? null } }
  const h = s.heard[source]
  return { name: n.name, distance: h ? h.distance : null, time: h && s.flight.speed > 5 ? h.distance / s.flight.speed : null } // by the satellites, from the beacon's place (58)
}
// toward is where a bearing pointer points, true, or null with nothing to point to (59).
export function toward(x: At, source: Source): { bearing: number; name: string; distance: number | null } | null {
  const { s, u } = x
  if (source === 'gps') { const r = located(u) ? read(s.navigator, here(s)) : null; return r ? { bearing: r.bearing, name: r.leg.name, distance: r.distance } : null }
  const h = s.heard[source]
  return h && h.course === null ? { bearing: turned(h.radial + Math.PI), name: h.identifier, distance: h.distance } : null
}

// pointers are the bearing pointers, one line and two, which are away without a heading (59).
export function pointers(c: Context, x: At, up: number, edge: number, inner: number): void {
  const { u } = x
  if (!headed(u)) return
  u.pointers.forEach((p, k) => {
    if (!p.on) return
    const to = toward(x, p.source)
    if (!to) return
    about(c, card(u, x.s, to.bearing) - up, () => {
      const two = k === 1, ink = TONE.value
      if (two) {
        for (const side of [-5, 5]) { line(c, [[side, -edge + 24], [side, -inner]], ink, 2.4); line(c, [[side, inner], [side, edge - 6]], ink, 2.4) }
        line(c, [[-16, -edge + 26], [0, -edge + 8], [16, -edge + 26]], ink, 2.6)
      } else {
        line(c, [[0, -edge + 6], [0, -inner]], ink, 2.6)
        line(c, [[-12, -edge + 26], [0, -edge + 10], [12, -edge + 26]], ink, 2.6)
        line(c, [[0, inner], [0, edge - 6]], ink, 2.6)
      }
    })
  })
}
const sourced = (x: At, k: 0 | 1): { label: string; words: string } | null => {
  const p = x.u.pointers[k]
  if (!p.on || !headed(x.u)) return null
  const to = toward(x, p.source)
  return { label: p.source === 'gps' ? `GPS${k + 1}` : titled(x.s, p.source).replace('VOR', 'NAV').replace('LOC', 'NAV'), words: to ? to.name : 'NO DATA' }
}
// sources are the names of what each bearing pointer points to, over the keys, each with its needle's own mark (59).
export function sources(c: Context, x: At, y: number): void {
  for (const [k, middle] of [[0, 140], [1, 336]] as const) {
    const t = sourced(x, k)
    if (!t) continue
    box(c, middle - 42, y, 84, 29, 4, INK.black, INK.white, 1.2)
    if (t.words === 'NO DATA') { write(c, t.label, middle, y + 8, 13, INK.white, 'center'); write(c, t.words, middle, y + 21, 13, INK.white, 'center') } else { write(c, k ? '⇑' : '↑', middle - 28, y + 15, 22, TONE.value, 'center'); write(c, t.label, middle + 9, y + 16, 21, INK.white, 'center') }
  }
}
// arrow is the course needle: its ends, the bar between them and the four dots it moves over.
function arrow(c: Context, x: At, up: number): void {
  const { s, u } = x, n = deviation(u, s), colour = tone(u.source), twin = u.source === 'nav2'
  about(c, card(u, s, n.course, true) - up, () => {
    for (const k of [-92, -46, 46, 92]) { c.beginPath(); c.arc(k, 0, 8, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 2.4; c.stroke() }
    if (n.across !== null || u.source !== 'gps') {
      const bars = twin ? [-4, 4] : [0], thick = twin ? 2.6 : 7
      for (const b of bars) { line(c, [[b, -160], [b, -102]], colour, thick); line(c, [[b, 102], [b, 212]], colour, thick) }
      shape(c, [[0, -218], [17, -164], [-17, -164]], twin ? null : colour, colour, 2.4)
      if (n.across !== null) { const at = clamp(-n.across, -1.1, 1.1) * 92; for (const b of bars) line(c, [[at + b, -96], [at + b, 96]], colour, thick) }
      if (n.across !== null) shape(c, n.from ? [[-12, 92], [12, 92], [0, 112]] : [[-12, -78], [12, -78], [0, -98]], colour, INK.black, 1) // to it or from it (53)
    }
  })
}
export function compass(c: Context, x: At): void {
  const { s, u } = x, up = card(u, s, nose(u, s)), n = deviation(u, s), colour = tone(u.source), known = headed(u), f = s.flight, to = ahead(x), off = aside(x)
  round(c, up, 236, 197, 27)
  if (headed(u) && u.pointers.some((p) => p.on)) { c.beginPath(); c.arc(MIDDLE, MIDDLE, 152, 0, 7); c.strokeStyle = '#5a626a'; c.lineWidth = 2; c.stroke() }
  pointers(c, x, up, 176, 152)
  arrow(c, x, up)
  about(c, card(u, s, s.bugs.heading, true) - up, () => bug(c, 236))
  if (located(u) && f.speed > 2) about(c, card(u, s, f.track) - up, () => diamond(c, 226))
  lubber(c, written(u, s, nose(u, s)), known, 76)
  own(c, s.profile.rotor)
  write(c, titled(s, u.source), 142, 166, 27, colour, 'center')
  const word = u.source === 'gps' && !located(u) ? '' : held(x) || (n.phase === 'VOR' || n.phase === 'LOC' ? '' : n.phase)
  if (word) write(c, word, 334, 166, 27, colour, 'center')
  if (n.name) write(c, n.name, 64, 278, 25, colour)
  if (to.distance !== null || n.name) {
    write(c, 'DIS:', 64, 307, 21, TONE.label); put(c, distance(to.distance, u.units), 108, 307, 22, colour)
    write(c, 'ETE:', 256, 307, 21, TONE.label); write(c, span(to.time), 304, 307, 22, colour)
  }
  if (off) { box(c, MIDDLE - 48, 326, 96, 28, 3, 'rgba(0, 0, 0, 0.7)'); put(c, off, MIDDLE, 340, 25, colour, 'center') }
  if (u.source === 'gps' && !located(u)) write(c, 'No GPS POS', MIDDLE, 210, 30, TONE.yellow, 'center', 600)
  glide(c, x, 437, 240, INK.black)
  const name = u.field.HSI
  if (name) {
    box(c, 107, 104, 74, 44, 4, INK.black, '#5a636c', 1.2)
    write(c, name === 'G Meter' ? 'G' : name === 'Wind' ? 'WIND' : name, 144, 115, 15, INK.white, 'center')
    if (name === 'Wind') write(c, f.wind.speed < 0.5 || !located(u) ? 'CALM' : `${written(u, s, f.wind.from).text}/${wind(f.wind.speed, u.units).text}`, 144, 135, 18, INK.white, 'center')
    else put(c, field(x, name) ?? { text: '', unit: '' }, 144, 135, 21, INK.white, 'center')
  }
  sources(c, x, 328)
  if (unread(s, 'navigator')) { box(c, 202, 372, 76, 19, 2, INK.white, INK.black, 1); write(c, 'MSG', MIDDLE, 382, 15, INK.black, 'center', 700) }
  if (u.preview) preview(c, x)
  prompt(c, x)
}
// preview is the needle of the source that the CDI key would choose next, small above the keys (53).
function preview(c: Context, x: At): void {
  const { s, u } = x, next: Source = u.source === 'gps' ? 'nav1' : u.source === 'nav1' ? 'nav2' : 'gps', n = deviation(u, s, next), colour = tone(next)
  box(c, 176, 262, 128, 32, 3, 'rgba(0, 0, 0, 0.72)', '#5a636c', 1)
  write(c, titled(s, next), MIDDLE, 254, 14, colour, 'center')
  for (const k of [-48, -24, 24, 48]) { c.beginPath(); c.arc(MIDDLE + k, 278, 4, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 1.6; c.stroke() }
  line(c, [[MIDDLE, 269], [MIDDLE, 287]], INK.white, 1.6)
  if (n.across !== null) line(c, [[MIDDLE - clamp(n.across, -1.1, 1.1) * 48, 266], [MIDDLE - clamp(n.across, -1.1, 1.1) * 48, 290]], colour, 4)
}
// wanted is a localiser of the approach that is received while the needle still shows the plan (55).
export function wanted(x: At): { source: 'nav1' | 'nav2'; name: string } | null {
  const { s, u } = x
  if (!u.prompting || u.source !== 'gps' || !s.navigator.plan.approach || !['ils', 'localiser'].includes(s.navigator.plan.approach.guidance)) return null
  for (const source of ['nav1', 'nav2'] as const) { const h = s.heard[source]; if (h?.kind === 'LOC' && h.identifier !== u.localiser) return { source, name: h.identifier } }
  return null
}
function prompt(c: Context, x: At): void {
  const p = wanted(x)
  if (!p) return
  box(c, 126, 206, 228, 62, 6, INK.black, TONE.yellow, 2)
  write(c, `Select ${titled(x.s, p.source)} for`, MIDDLE, 224, 20, TONE.yellow, 'center')
  write(c, `${p.name} approach?`, MIDDLE, 249, 20, TONE.yellow, 'center')
}

// dial is the CDI page: the card turned to the course, and a needle over a scale of dots (51).
export function dial(c: Context, x: At): void {
  const { s, u } = x, set = course(x), up = card(u, s, set.bearing, true), n = deviation(u, s), colour = tone(u.source), off = aside(x), slope = path(u, s)
  c.beginPath()
  c.arc(MIDDLE, MIDDLE, 180, 0, 7)
  c.fillStyle = '#14191c'
  c.fill()
  round(c, up, 222, 0, 0)
  for (let k = 0; k < 12; k++) { // the letters stand outside the marks
    const angle = k * 30 * D - up
    c.save()
    c.translate(MIDDLE + 208 * Math.sin(angle), MIDDLE - 208 * Math.cos(angle))
    c.rotate(angle)
    box(c, -20, -15, 40, 30, 0, INK.black)
    write(c, ['N', '3', '6', 'E', '12', '15', 'S', '21', '24', 'W', '30', '33'][k], 0, 0, 27, INK.white, 'center')
    c.restore()
  }
  shape(c, [[MIDDLE, 59], [MIDDLE + 9, 74], [MIDDLE - 9, 74]], INK.white)
  for (let k = 1; k <= 5; k++) for (const side of [-1, 1]) {
    const at = side * k * 22.5
    shape(c, [[MIDDLE + at, MIDDLE - 9], [MIDDLE + at + 4, MIDDLE], [MIDDLE + at, MIDDLE + 9], [MIDDLE + at - 4, MIDDLE]], INK.white)
    if (slope) shape(c, [[MIDDLE - 9, MIDDLE + at], [MIDDLE, MIDDLE + at - 4], [MIDDLE + 9, MIDDLE + at], [MIDDLE, MIDDLE + at + 4]], INK.white)
  }
  c.beginPath()
  c.arc(MIDDLE, MIDDLE, 23, 0, 7)
  c.strokeStyle = INK.white
  c.lineWidth = 2.4
  c.stroke()
  if (n.across !== null) {
    const at = MIDDLE - clamp(n.across, -1.1, 1.1) * 112.5
    line(c, [[at, 104], [at, 378]], colour, 8)
    const y = n.from ? 1 : -1
    shape(c, [[358, 152 + y * 19], [380, 152 - y * 19], [336, 152 - y * 19]], INK.white)
    write(c, n.from ? 'FROM' : 'TO', 358, 192, 27, INK.white, 'center')
  }
  if (slope) line(c, [[104, MIDDLE + clamp(slope.deviation, -1.1, 1.1) * 112.5], [376, MIDDLE + clamp(slope.deviation, -1.1, 1.1) * 112.5]], slope.kind === 'GS' ? TONE.green : TONE.magenta, 6)
  write(c, titled(s, u.source), 126, 295, 28, colour, 'center')
  const word = u.source === 'gps' && !located(u) ? '' : held(x) || (n.phase === 'VOR' || n.phase === 'LOC' ? '' : n.phase)
  if (word) write(c, word, word === held(x) ? 340 : 126, 340, 28, colour, 'center')
  if (off) put(c, off, MIDDLE, 378, 24, colour, 'center')
  if (u.source === 'gps' && !located(u)) write(c, 'No GPS POS', MIDDLE, 186, 28, TONE.yellow, 'center', 600)
  else if (n.across === null && u.source !== 'gps') { box(c, MIDDLE - 34, 118, 68, 34, 3, TONE.red); write(c, 'NAV', MIDDLE, 136, 25, INK.white, 'center', 600) }
  box(c, MIDDLE - 32, 404, 64, 29, 2, INK.black, '#8a959e', 1.6)
  put(c, written(u, s, nose(u, s)), MIDDLE, 419, 24, headed(u) ? INK.white : TONE.magenta, 'center')
}

const source = (x: At, left: number, y: number): Widget => press('CDI', left, y, 74, 40, { label: 'CDI', value: titled(x.s, x.u.source), size: 17, large: 19, ink: INK.white, tint: tone(x.u.source) }, () => cycle(x.u, x.s))
// keys are the heading, the source and the course under the compass (58).
export function keys(x: At, y: number, set: (focus: 'heading' | 'course') => void, wide = 78): Widget[] {
  const { s, u } = x, on = focused(u), c = course(x), out: Widget[] = []
  const p = wanted(x)
  out.push(press('HDG', 104, y, wide, 60, { label: headed(u) ? 'HDG' : 'TRK', value: written(u, s, s.bugs.heading, true), size: 23, large: 26, ink: INK.white, chosen: on === 'heading' }, () => set('heading')))
  out.push(source(x, 203, y + 20))
  out.push(press('CRS', 298, y, wide, 60, { label: 'CRS', value: written(u, s, c.bearing, true), size: 23, large: 26, ink: INK.white, tint: tone(u.source), chosen: on === 'course' && c.free, bare: !c.free }, c.free ? () => set('course') : null, { hold: c.free ? () => direct(x) : undefined }))
  if (p) out.push(press('Yes', 126, 272, 110, 44, { label: 'Yes', size: 22, bright: true }, () => { choose(u, s, p.source); u.localiser = p.name }), press('No', 244, 272, 110, 44, { label: 'No', size: 22 }, () => { u.localiser = p.name }))
  return out
}
export function selectors(x: At, set: () => void): Widget[] {
  const { s, u } = x, c = course(x), words = s.navigator.observed === null && u.source === 'gps' ? 'DTK' : 'OBS'
  return [
    press('OBS', 202, 8, 76, 48, { label: words, value: written(u, s, c.bearing, true), size: 20, large: 25, ink: INK.white, tint: tone(u.source), chosen: c.free && s.time - u.used < 5, bare: !c.free }, c.free ? set : null, { hold: c.free ? () => direct(x) : undefined }),
    press('CDI', 296, 372, 74, 56, { label: 'CDI', value: titled(s, u.source), size: 21, large: 22, ink: INK.white, tint: tone(u.source) }, () => cycle(u, s)),
  ]
}
