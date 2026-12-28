// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The GI 275's radar altimeter (252 to 257), its MFD Data page of six fields (241) and
// its transponder's keys (269, 276, 277).

import type { Airport } from '../../garmin/database'
import { trip } from '../../garmin/guidance'
import { signed } from '../../garmin/path'
import { box, type Context, D, fall, FOOT, INK, line, MILE, put, shape, write } from '../paint'
import { here, identify, identifying, reading, replying, squawk, VFR } from '../suite'
import type { Widget } from '../touch'
import { altitude, distance, type Figure, hour, span, speed, temperature } from '../units'
import { field } from './attitude'
import { lines, MIDDLE, press, rounded, TONE } from './glass'
import { type At, below, focused, located, open, radar, TESTING, written } from './state'

// ---- the radar altimeter ----

// placed is where a height stands on the dial, degrees from its top: thirty for each hundred feet to five hundred, then twenty for each five hundred.
const placed = (feet: number): number => (feet <= 500 ? feet * 0.3 : 150 + (feet - 500) * 0.04)
export function altimeter(c: Context, x: At): void {
  const { s, u } = x, h = radar(u, s), metres = u.units.altitude === 'metres', low = below(u, s), ink = low ? TONE.yellow : INK.white, test = s.time - u.tested.radar < TESTING
  // a dial in metres is marked every 30 to 150 and 150 to 750, the same steps
  const at = (angle: number, r: number): [number, number] => [MIDDLE + r * Math.sin(angle * D), 245 - r * Math.cos(angle * D)]
  for (let n = 0; n <= 500; n += 10) { const a = placed(n), long = n % 100 === 0 ? 31 : n % 50 === 0 ? 24 : 16; line(c, [at(a, 193), at(a, 193 - long)], INK.white, n % 50 ? 2 : 3.2) }
  for (let n = 600; n <= 2500; n += 100) { const a = placed(n), long = n % 500 === 0 ? 31 : 16; line(c, [at(a, 193), at(a, 193 - long)], INK.white, n % 500 ? 2 : 3.2) }
  for (const n of [0, 50, 100, 200, 300, 400, 500, 1000, 1500, 2000, 2500]) {
    const [left, down] = at(placed(n), n === 0 || n === 50 ? 150 : 145), value = metres ? Math.round((n * 0.3) / 10) * 10 : n === 50 ? 50 : n / 100
    write(c, String(value), left, down, metres ? 19 : n === 0 || n === 50 ? 21 : 29, n === 50 ? '#8b9ba8' : INK.white, 'center')
  }
  write(c, 'Rad Alt', MIDDLE, 224, 23, '#c3cad0', 'center')
  write(c, metres ? 'M' : 'x 100FT', MIDDLE, 248, 21, '#c3cad0', 'center')
  box(c, 84, 119, 122, 53, 2, INK.black, '#8a959e', 1.4)
  if (h !== null) write(c, altitude(h, u.units).text, 199, 147, 41, ink, 'right')
  else if (s.flight.height === null && !test) write(c, '----', 199, 147, 41, INK.white, 'right')
  c.save()
  c.translate(MIDDLE, 245)
  c.rotate(placed(Math.min(2500, u.decision.height / FOOT)) * D)
  shape(c, [[-18, -215], [18, -215], [18, -196], [10, -196], [0, -206], [-10, -196], [-18, -196]], low ? TONE.yellow : TONE.value, INK.black, 1)
  c.restore()
  if (h !== null) {
    c.save()
    c.translate(MIDDLE, 245)
    c.rotate(placed(h / FOOT) * D)
    shape(c, [[-5, -60], [5, -60], [5, -138], [16, -138], [0, -176], [-16, -138], [-5, -138]], INK.white, INK.black, 1)
    c.restore()
  }
  if (low) { c.beginPath(); c.arc(103, 206, 21, 0, 7); c.fillStyle = TONE.yellow; c.fill(); write(c, 'DH', 103, 208, 24, INK.black, 'center', 600) }
  if (test) { box(c, MIDDLE - 48, 291, 96, 28, 0, INK.white); write(c, 'RA TEST', MIDDLE, 306, 22, INK.black, 'center', 600) }
  if (u.decision.muted) write(c, 'RA MUTE', 100, 330, 18, INK.white, 'center')
}
// minimum is the decision height: the small knob turns it, and a finger opens the keypad (253).
export const minimum = (x: At): Widget[] => [press('DH', 14, 238, 112, 60, { label: 'DH', value: altitude(x.u.decision.height, x.u.units), size: 24, large: 25, ink: INK.white, bright: true }, () => open(x.u, 'Decision Height'))]

// ---- keys cut to the glass ----

const RIM = 222
// cut is a key whose outer side is the edge of the glass.
function cut(name: string, left: number, top: number, w: number, h: number, words: string, value: Figure | string, how: { act: (() => void) | null; on: boolean; plain?: boolean; tint?: string; dim?: boolean }): Widget {
  return press(name, left, top, w, h, { label: words, value }, how.act, { off: how.act === null, paint: (c) => {
    const edge = how.on ? TONE.bright : how.act && !how.dim ? '#a9b4bd' : '#3a4249', ink = how.dim ? '#33507a' : TONE.label
    c.save()
    c.translate(-left, -top)
    rounded(c, RIM)
    c.clip()
    box(c, left, top, w, h, 7, '#05070a', how.plain ? '#05070a' : edge, how.on ? 3 : 2)
    if (!how.plain) box(c, left + 2, top + 2, w - 4, 14, 6, fall(c, top + 2, 14, how.dim ? 'rgba(80, 90, 100, 0.3)' : 'rgba(160, 172, 184, 0.75)', 'rgba(20, 26, 32, 0)'))
    c.beginPath()
    c.rect(left, top, w, h)
    c.clip()
    if (!how.plain) { rounded(c, RIM - 1); c.strokeStyle = edge; c.lineWidth = how.on ? 3 : 2.2; c.stroke() }
    // its words in the middle of what the edge leaves of it
    const deep = (y: number) => Math.sqrt(Math.max(0, RIM * RIM - (y - MIDDLE) ** 2)), most = Math.min(deep(top + h * 0.3), deep(top + h * 0.7)), from = Math.max(left, MIDDLE - most), to = Math.min(left + w, MIDDLE + most), middle = (from + to) / 2, wide = to - from - 12
    c.translate(middle - wide / 2 - 7, top)
    lines(c, { label: words, value: value === '' ? undefined : value, size: 25, large: 28, ink, tint: how.tint ?? (how.dim ? '#1d5f69' : TONE.value) }, wide + 14, h)
    c.restore()
  } })
}
// ---- the transponder ----

export const MODES = { standby: 'Standby', on: 'On', altitude: 'ALT Reporting' } as const
const ROWS = [134, 232, 328] as const
export function transponder(x: At): Widget[] {
  const { s, u } = x, t = s.transponder, still = t.mode === 'standby', on = focused(u) === 'keys' ? u.picked : -1
  return [
    cut('code', 40, 15, 400, 103, 'XPDR1', t.code, { act: () => open(u, 'XPDR Entry'), on: on === 0 }),
    cut('IDENT', 8, ROWS[0], 226, 82, 'IDENT', '', { act: still ? null : () => identify(s), on: on === 1, dim: still }),
    u.previous ? cut('Previous Code', 246, ROWS[0], 226, 82, 'Previous\nCode', '', { act: () => { const now = t.code; if (squawk(s, u.code)) u.code = now; u.previous = false }, on: on === 2 })
      : cut('VFR', 246, ROWS[0], 226, 82, 'VFR', '', { act: () => { if (t.code !== VFR) { u.code = t.code; squawk(s, VFR); u.previous = true } }, on: on === 2 }),
    cut('XPDR Mode', 8, ROWS[1], 226, 82, 'XPDR Mode', MODES[t.mode], { act: () => open(u, 'XPDR Mode'), on: on === 3 }),
    cut('Flight ID', 246, ROWS[1], 226, 82, 'Flight ID', t.flight || '_______', { act: () => open(u, 'Flight ID'), on: on === 4 }),
    cut('Pressure Alt', 8, ROWS[2], 226, 84, 'Pressure Alt', altitude(u.failed.air ? null : Math.round(s.flight.pressure / (25 * FOOT)) * 25 * FOOT, u.units), { act: null, on: false, plain: true, tint: INK.white }),
    cut('Active XPDR1', 246, ROWS[2], 226, 84, 'Active', 'XPDR1', { act: null, on: false, dim: true }), // the only one fitted
  ]
}
// answers are the R and the word that show it is being asked and is naming itself.
export function answers(c: Context, x: At): void {
  const { s } = x
  if (identifying(s)) write(c, 'IDNT', 340, 88, 20, TONE.green, 'center', 600)
  else if (replying(s)) write(c, 'R', 340, 88, 22, INK.white, 'center', 600)
}

// ---- six fields ----

export const DATA = ['Active WPT', 'BRG', 'DALT', 'DIS', 'DIS to DEST', 'DTK', 'ETA', 'ETA at DEST', 'ETE', 'ETE to DEST', 'GS', 'GSL', 'MSA', 'OAT (Static)', 'OAT (Total)', 'Time', 'TKE', 'TRK', 'XTK'] as const
const NONE: Figure = { text: '____', unit: '' }
// datum is one of them (142). Air has no minimum safe altitudes, so that one is always blank.
export function datum(x: At, name: string): Figure {
  const { s, u } = x, r = located(u) ? reading(s) : null, all = located(u) ? trip(s.navigator, here(s)) : [], fit = all.filter((t) => t.leg.segment !== 'missed'), f = s.flight, end = r ? fit[fit.length - 1] : undefined, when = (after: number | null | undefined): Figure => (after == null ? { text: '__:__', unit: u.clock.kind === 'utc' ? 'UTC' : 'LCL' } : hour(f.time + after, u.clock))
  switch (name) {
    case 'Active WPT': return r ? { text: r.leg.name, unit: '' } : NONE
    case 'BRG': return written(u, s, r?.bearing ?? null)
    case 'DIS': return distance(r?.distance ?? null, u.units)
    case 'DIS to DEST': return distance(end?.distance ?? null, u.units)
    case 'DTK': return written(u, s, r?.course ?? null)
    case 'ETA': return when(r?.time)
    case 'ETA at DEST': return when(end?.time)
    case 'ETE': return { text: span(r?.time ?? null), unit: '' }
    case 'ETE to DEST': return { text: span(end?.time ?? null), unit: '' }
    case 'GS': return speed(located(u) ? f.speed : null, u.units)
    case 'GSL': return altitude(located(u) ? f.place.altitude : null, u.units)
    case 'OAT (Static)': return field(x, 'OAT') ?? NONE
    case 'OAT (Total)': return temperature(u.failed.air ? null : (f.outside + 273.15) * (1 + 0.2 * (f.true / (20.0468 * Math.sqrt(f.outside + 273.15))) ** 2) - 273.15, u.units)
    case 'TKE': { if (!r) return { text: '___', unit: '°' }; const off = Math.round(signed(f.track - r.course) / D); return { text: `${off < 0 ? 'L ' : off > 0 ? 'R ' : ''}${Math.abs(off)}`, unit: '°' } }
    case 'TRK': return written(u, s, located(u) && f.speed > 2 ? f.track : null)
    case 'Time': return hour(f.time, u.clock)
    case 'XTK': { const d = distance(r ? Math.abs(r.across) : null, u.units); return r ? { text: `${r.across > 0 ? 'L ' : 'R '}${d.text}`, unit: d.unit } : d }
    case 'DALT': return altitude(u.failed.air ? null : f.pressure + 118.8 * FOOT * (f.outside - (15 - f.pressure * 0.0065)), u.units)
  }
  return { text: '____', unit: name === 'MSA' ? (u.units.altitude === 'feet' ? 'FT' : 'M') : '' }
}
const HARD = /^(ASP|BIT|CON|HARD|MAC|PAV|PEM|TAR)/i
// closest is the airport told of at the top: the nearest the pilot could use (139).
export function closest(x: At): { airport: Airport; distance: number; bearing: number } | null {
  const { s, u, w } = x, fits = (a: Airport) => a.runways.some((r) => r.length >= u.criteria.length && (u.criteria.surface === 'Any' || HARD.test(r.surface) || (u.criteria.surface === 'Hard/Soft' && !/^WAT/i.test(r.surface))))
  if (!w.database || !located(u)) return null
  const a = w.database.nearest(s.flight.place, ['airport'], 1, 200 * MILE, (n) => fits(n as Airport))[0]
  return a ? { airport: a.record as Airport, distance: a.distance, bearing: a.bearing } : null
}
const POINTS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
export function data(x: At): Widget[] {
  const { u } = x, on = focused(u) === 'keys' ? u.picked : -1
  return u.boxes.map((name, k) => cut(`box ${k + 1}`, k % 2 ? 246 : 8, ROWS[k >> 1], 226, k > 3 ? 84 : 82, name.replace(' (Static)', '').replace(' (Total)', ' (T)'), datum(x, name), { act: () => open(u, `Box:${k}`), on: on === k, tint: INK.white }))
}
// overhead is the plain cap over the six.
export function overhead(c: Context, x: At): void {
  const n = closest(x), away = distance(n?.distance ?? null, x.u.units)
  c.save()
  rounded(c, RIM)
  c.clip()
  box(c, 8, 8, 464, 114, 0, '#05070a')
  c.restore()
  write(c, 'D/B APT', MIDDLE, 46, 27, TONE.label, 'center')
  // the bearing told is the aircraft's from the airport, as a pilot reports it
  put(c, { text: away.text, unit: ` ${away.unit} ${n ? POINTS[Math.round((((n.bearing + Math.PI) / D) % 360) / 45) % 8] : '_'}` }, MIDDLE, 78, 25, INK.white, 'center')
  write(c, `of ${n?.airport.identifier ?? '______'}`, MIDDLE, 106, 25, INK.white, 'center')
}
export const backing = (c: Context): void => { c.fillStyle = '#1a1e2b'; c.fillRect(0, 0, 480, 480) }
