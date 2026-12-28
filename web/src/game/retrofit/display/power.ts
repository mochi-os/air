// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The unit as it comes on, and as it is put off: the first page while the databases are
// looked at, their list where one is missing, the choice of a crew, and the power key's
// menu. The navigator answers for the databases, so with nothing wrong it goes straight on.
// (190-01717-10 Rev U, 2-2 to 2-10.)

import { box, type Context, INK, line, write } from '../paint'
import type { Suite, World } from '../suite'
import { key, type Layout, type List, panel, type Widget, words, zone } from '../touch'
import { activate, type Room, type Unit } from './state'
import { wrapped } from './windows'

export const VERSION = '3.85' // the newest the guide tells of
const CHECK = 6 // s the first page stands: a guess

// ---- the databases ----

const MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'], two = (n: number) => String(n).padStart(2, '0')
// calendar is the day a time falls on, UTC.
export function calendar(time: number): { year: number; month: number; day: number } {
  const z = Math.floor(time / 86400) + 719468, era = Math.floor(z / 146097), of = z - era * 146097, year = Math.floor((of - Math.floor(of / 1460) + Math.floor(of / 36524) - Math.floor(of / 146096)) / 365), from = of - (365 * year + Math.floor(year / 4) - Math.floor(year / 100)), m = Math.floor((5 * from + 2) / 153)
  const month = m < 10 ? m + 3 : m - 9
  return { year: year + era * 400 + (month <= 2 ? 1 : 0), month, day: from - Math.floor((153 * m + 2) / 5) + 1 }
}
export const dated = (d: { year: number; month: number; day: number }): string => `${two(d.day)}-${MONTHS[d.month - 1]}-${two(d.year % 100)}`
const parsed = (text: string) => { const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(text); return m ? { year: Number(m[1]), month: Number(m[2]), day: Number(m[3]) } : null }
export interface Held { name: string; cycle: string; effective: string; expires: string; fault: string; kept: boolean; needed: boolean }
// databases is every one the unit can hold: those the world does not have are not available, and one past its day is said to be (2-7, 2-8).
export function databases(w: World, time: number): Held[] {
  const of = w.database?.source, today = calendar(time), order = (d: { year: number; month: number; day: number }) => d.year * 10000 + d.month * 100 + d.day
  const from = of ? parsed(of.effective) : null, until = of ? parsed(of.expires) : null
  const none = (name: string, needed = false): Held => ({ name, cycle: '', effective: '', expires: '', fault: 'Not Available', kept: false, needed })
  const dates = (name: string): Held => !of ? none(name, true) : { name, cycle: from ? `${two(from.year % 100)}${two(from.month)}${two(from.day)}` : '', effective: from ? dated(from) : '', expires: until ? dated(until) : '', kept: true, needed: true, fault: !from || !until ? 'No Date' : order(today) < order(from) ? 'Not Effective' : order(today) > order(until) ? 'Expired' : '' }
  return [dates('Navigation'), none('Basemap'), dates('Obstacle/HOT'), w.relief ? { name: 'Terrain', cycle: '', effective: '', expires: '', fault: '', kept: true, needed: true } : none('Terrain', true), none('SafeTaxi'), none('ChartView'), none('FliteCharts'), none('Airport Directory')]
}
export const missing = (w: World, time: number): boolean => databases(w, time).some((d) => d.needed && !d.kept)
// until is when it runs: to its last day, or from its first where that is yet to come.
export const until = (d: Held): string => (!d.expires ? '' : d.fault === 'Not Effective' ? `Eff. ${d.effective} to ${d.expires}` : `${d.fault === 'Expired' ? 'Expired' : 'Expires'} ${d.expires}`)
// listed is a database's line: yellow where there is something wrong with it.
export function listed(d: Held, x: number, y: number, wide: number): Widget[] {
  const ink = d.fault ? INK.yellow : INK.white, right = d.fault && !d.kept ? d.fault : [d.cycle, until(d)].filter(Boolean).join(', ') || 'Installed'
  return [words(x, y, d.name, 17, { ink }), words(x + wide, y, right, 17, { ink, align: 'right' })]
}

// ---- coming on ----

export function start(u: Unit): void { u.power = { stage: 'splash', since: u.clock } }
const run = (u: Unit): void => {
  u.power = { stage: 'running', since: u.clock }
  u.trail = u.setup.start === 'home' ? ['home'] : ['home', u.setup.start]
  u.extreme = { least: 1, most: 1 } // the setting of the G-meter is kept, its extremes are not (3-94)
  u.setup.approach = {} // and the approach alerts are all heard again (4-49)
}
const onward = (u: Unit, w: World, time: number): void => { if (u.power.stage === 'splash' && (missing(w, time) || u.profiles.length > 1)) u.power = { stage: 'databases', since: u.clock }; else run(u) }
// rise takes the unit on from its first page once that has stood long enough.
export const rise = (u: Unit, s: Suite, w: World): void => { if (u.power.stage === 'splash' && u.clock - u.power.since > CHECK) onward(u, w, s.flight.time) }
const title = (wide: number): Widget[] => [zone(0, 0, wide, 768, { paint: (c) => { c.fillStyle = '#000'; c.fillRect(0, 0, wide, 768) } })]
export function starting(r: Room): Layout {
  const { u, s, w } = r, time = s.flight.time, x = r.wide / 2 - 250
  if (u.power.stage === 'splash') {
    return { widgets: [...title(r.wide), words(r.wide / 2, 30, 'Remain on this page for automatic database installation', 18, { align: 'center' }), words(r.wide / 2, 350, 'G500H TXi', 54, { align: 'center', ink: '#aeb6bf', weight: 600 }), words(r.wide / 2, 405, 'Checking for Databases...', 19, { align: 'center' }), key(230, 650, 140, 70, 'Continue', () => onward(u, w, time), { size: 20 })] }
  }
  const held = databases(w, time), many = u.profiles.length > 1, faults = held.some((d) => d.fault && d.needed), top = 170
  const out: Widget[] = [...title(r.wide), words(r.wide / 2, 60, 'G500H TXi', 30, { align: 'center', ink: '#8fb4d8', weight: 600 }), words(x, 120, `Software Version     ${VERSION}`, 17), zone(x, 136, 500, 2, { paint: (c) => line(c, [[0, 0], [500, 0]], '#7e868f', 1.4) })]
  if (faults || !many) {
    held.forEach((d, i) => out.push(...listed(d, x, top + i * 28, 500)))
    out.push(words(x, top + 250, wrapped('All map and terrain data provided is only to be used as a general reference to your surroundings and as an aid to situational awareness.', 62).join('\n'), 15, { ink: INK.label }))
  }
  const lists: List[] = []
  if (many) {
    const y = faults ? 510 : 190, high = faults ? 150 : 400
    out.push(words(r.wide / 2, y - 16, 'Select Crew Profile', 19, { align: 'center' }), panel(x, y, 500, high))
    lists.push({ name: 'crews', x: x + 6, y: y + 6, w: 488, h: high - 12, high: u.profiles.length * 72, widgets: u.profiles.map((p, i) => key(0, i * 72, 474, 68, p.name, () => activate(u, i), { size: 21, ink: i === u.active ? INK.green : INK.white, name: `crew ${i}` })) })
  }
  out.push(key(x + 350, 680, 150, 70, 'Continue', () => run(u), { size: 20 }))
  return { widgets: out, lists }
}

// ---- going off ----

// options is what the power key's count shows as it is held in: at nought the unit is off (2-6).
export function options(c: Context, left: number): void {
  box(c, 470, 270, 340, 190, 8, '#07090b', INK.edge, 2)
  write(c, 'Unit powering off in:', 640, 320, 24, INK.white, 'center')
  write(c, String(Math.max(1, Math.ceil(left))), 640, 395, 46, INK.white, 'center')
}
export function closing(r: Room): Layout {
  const w = 330, x = (r.wide - w) / 2, y = 250
  return {
    shut: () => { r.p.windows = r.p.windows.filter((n) => n !== 'menu:display') },
    widgets: [panel(x, y, w, 210, { tint: '#07090b' }), words(x + w / 2, y + 24, 'Display Options', 21, { align: 'center' }), key(x + 24, y + 48, 132, 72, 'Power Off', () => { r.u.power = { stage: 'off', since: r.u.clock }; r.p.windows = [] }, { size: 20 }), key(x + 174, y + 48, 132, 72, 'Display Backup', null, { lamp: false, size: 19 }), key(x + 99, y + 128, 132, 72, 'Close', () => { r.p.windows = r.p.windows.filter((n) => n !== 'menu:display') }, { size: 20 })],
  }
}
