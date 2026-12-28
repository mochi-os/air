// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// VCALC, the vertical calculator (4-4 to 4-6): when to start down so as to be at an
// altitude some way before or after a waypoint of the plan, and how fast.

import { trip, type Trip } from '../../garmin/guidance'
import { DESTINATION } from '../../garmin/plan'
import { FOOT, INK, KNOT, MILE, MINUTE } from '../paint'
import { here } from '../suite'
import { panel, words } from '../touch'
import * as units from '../units'
import { choose, item, PAGE, quit, setting, type Sheet, slide } from './frame'
import { digits, number } from './keypad'
import { amount, keyed } from './measures'
import { ask, type Desk, type Page } from './state'

export interface Descent { words: string; time: number | null; required: number | null; altitude: number | null; goal: Trip | null } // time: s to the top of it, below nothing once it is passed
const SLOWEST = 35 * KNOT
export const goals = (d: Desk): Trip[] => trip(d.s.navigator, here(d.s)).filter((t) => t.leg.place && t.leg.segment !== 'missed' && t.leg.path[0] !== 'H')
export function descent(d: Desk): Descent {
  const { u, s } = d, o = u.descent, n = s.navigator, all = goals(d), goal = all.find((t) => t.leg.key === o.key) ?? all[all.length - 1] ?? null, final = n.legs.findIndex((l) => l.role === 'final'), at = n.legs.findIndex((l) => l.key === n.active)
  const none = (words: string): Descent => ({ words, time: null, required: null, altitude: null, goal })
  if (!goal) return none('No Active Flight Plan')
  if (n.suspended) return none('VCALC Inhibited: SUSP')
  if (n.observed !== null) return none('VCALC Inhibited: OBS')
  if (final >= 0 && at > final) return none('VCALC Inhibited: Past FAF')
  const field = goal.leg.kind === 'airport' || goal.leg.kind === 'heliport', altitude = o.altitude + (o.above && field ? goal.leg.place!.altitude : 0)
  if (s.flight.speed < SLOWEST) return { ...none('Ground Speed Too Low'), altitude }
  const away = goal.distance + (o.before ? -o.offset : o.offset), down = altitude - s.altitude, needed = Math.abs(down) / o.rate, time = away / s.flight.speed - needed
  if (away <= 0) return { ...none('Past Target'), altitude }
  if (Math.abs(down) < 50 * FOOT) return { words: 'At Target Altitude', time: null, required: 0, altitude, goal }
  return { words: time > 0 ? (down < 0 ? 'Time to TOD' : 'Time to BOC') : down < 0 ? 'Descend to Target' : 'Climb to Target', time: time > 0 ? time : null, required: (down * s.flight.speed) / away, altitude, goal }
}
export function calculator(d: Desk, p: Page): Sheet {
  const { u } = d, o = u.descent, set = u.settings.units, r = descent(d), all = goals(d), last = !!r.goal && r.goal === all[all.length - 1], field = !!r.goal && (r.goal.leg.kind === 'airport' || r.goal.leg.kind === 'heliport'), shut = quit(d)
  if (p.ask === 'altitude') return amount(d, 'altitude', { title: 'Target ALT', most: 5, top: 15000, shut, done: (v) => { o.altitude = v; o.told = false } })
  if (p.ask === 'rate') return number(d, { title: 'VS Profile', unit: 'FPM', most: 4, least: 100, top: 6000, shut, done: (v) => { o.rate = v * MINUTE; o.told = false } })
  if (p.ask === 'offset') return amount(d, 'distance', { title: 'Offset', places: 1, most: 3, top: 99.9 * MILE, shut, done: (v) => { o.offset = v; o.told = false } })
  const x = PAGE.x + 6, gap = 8, wide = (PAGE.w - 12 - 2 * gap) / 3, at = (n: number): number => x + n * (wide + gap), down = !r.altitude || r.altitude <= d.s.altitude
  if (last) o.before = true
  return {
    title: 'Utilities – VCALC', sign: 'profile', menu: () => ask(d, 'menu'),
    over: p.ask === 'menu' ? slide(d, 'VCALC Menu', [{ columns: 2, high: 92, items: [item('Restore Defaults', () => { Object.assign(o, { altitude: 1000 * FOOT, above: true, rate: 500 * MINUTE, offset: 3 * MILE, before: true, told: false }); shut() }), item('Display Messages', () => { o.on = !o.on }, { lamp: o.on })] }])
      : p.ask === 'goal' ? choose(d, 'Select Target Waypoint', all.map((t) => [t.leg.name, t.leg.key] as const), r.goal?.leg.key ?? null, (k) => { o.key = k === DESTINATION ? null : k; o.told = false }) : null,
    widgets: [
      setting(at(0), 54, wide, 96, 'Target ALT', units.altitude(o.altitude, set), () => ask(d, 'altitude', keyed(d, 'altitude', o.altitude)), { large: 29 }), setting(at(1), 54, wide, 96, 'Altitude Type', o.above && field ? 'Above WPT' : 'MSL', field ? () => { o.above = !o.above; o.told = false } : null, { large: 29 }), setting(at(2), 54, wide, 96, 'VS Profile', units.climb((down ? -1 : 1) * o.rate, set), () => ask(d, 'rate', digits(o.rate / MINUTE)), { large: 29 }),
      setting(at(0), 158, wide, 96, 'Offset', units.distance(o.offset, set), () => ask(d, 'offset', keyed(d, 'distance', o.offset, 1)), { large: 29 }), setting(at(1), 158, wide, 96, 'Before/After', o.before ? 'Before' : 'After', last || !r.goal ? null : () => { o.before = !o.before; o.told = false }, { large: 29 }), setting(at(2), 158, wide, 96, 'Target Waypoint', r.goal?.leg.name ?? '______', all.length ? () => ask(d, 'goal') : null, { large: 29 }),
      panel(x, 270, PAGE.w - 12, 206, { tint: INK.black, name: 'status' }), words(PAGE.x + PAGE.w * 0.3, 306, 'Status', 20, { align: 'center', ink: INK.label }), words(PAGE.x + PAGE.w * 0.3, r.time === null ? 366 : 346, r.words, 28, { align: 'center' }), ...(r.time === null ? [] : [words(PAGE.x + PAGE.w * 0.3, 396, units.span(r.time), 40, { align: 'center' })]),
      words(PAGE.x + PAGE.w * 0.75, 306, 'VS Required', 20, { align: 'center', ink: INK.label }), { ...words(PAGE.x + PAGE.w * 0.75, 366, '', 38, { align: 'center' }), value: units.climb(r.required, set) },
    ],
  }
}
