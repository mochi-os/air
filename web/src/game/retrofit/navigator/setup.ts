// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// System Setup and its pages: the needle's scale, the clock, which airports count as
// near, and the pilot's other likes (2-85 to 2-94).

import { type Figure } from '../units'
import { MILE } from '../paint'
import { choose, grid, item, PAGE, quit, setting, type Sheet, toggle } from './frame'
import { digits, number } from './keypad'
import { measure } from './measures'
import { place } from './places'
import { ask, type Desk, open, type Page, type Settings } from './state'
import { naturally } from './words'

const X = PAGE.x + 14, WIDTH = PAGE.w - 28
export const KEYBOARDS: Record<Settings['keyboard'], string> = { alphabet: 'Alphabetical', typewriter: 'QWERTY', slider: 'Slider' }
const STARTS = ['CNXT', 'E6B', 'NAV', 'EMRG', 'FIS', 'FPL', 'TIME', 'FUEL', 'home', 'MAP', 'NRST', 'PROC', 'SXM', 'LTNG', 'TERR', 'TRFC', 'TRIP', 'descent', 'VNAV', 'APT', 'VOR', 'sources'] // 2-89
export function setup(d: Desk, p: Page): Sheet {
  const { u } = d, set = u.settings
  return {
    title: 'System – Setup', sign: 'setup',
    over: p.ask === 'start' ? choose(d, 'Select Startup Page', STARTS.map((k) => [place(k)!.title, k] as const).sort((a, b) => naturally(a[0], b[0])), set.start, (k) => { set.start = k }, 560)
      : p.ask === 'keyboard' ? choose(d, 'Select Keyboard Type', (Object.keys(KEYBOARDS) as Settings['keyboard'][]).map((k) => [KEYBOARDS[k], k] as const), set.keyboard, (k) => { set.keyboard = k }) : null,
    widgets: grid([
      item('CDI', () => open(d, 'scale')), item('Date/Time', () => open(d, 'hours')), item('Nearest Airport', () => open(d, 'criteria')),
      item('COM/NAV', () => open(d, 'radio')), item('Aircraft Weight', () => { set.weight = !set.weight }, { lamp: set.weight }), item('Speed Constraints', () => { set.speeds = !set.speeds }, { lamp: set.speeds }),
      item('Startup Page', () => ask(d, 'start'), { value: place(set.start)?.title ?? 'Home', size: 20, large: 23 }), item('Keyboard', () => ask(d, 'keyboard'), { value: KEYBOARDS[set.keyboard], size: 20, large: 25 }), item('Crossfill', null, { lamp: false }),
      item('GI 275 FPL Import', null, { lamp: false }),
    ], X, 56, WIDTH, 3, 96, 10),
  }
}

// scale is the CDI page: how far off the needle is full over, and whether it goes to a localiser by itself.
const SCALES = [['0.30 NM', 0.3 * MILE], ['1.00 NM', MILE], ['2.00 NM', 2 * MILE], ['Auto', null]] as const
export function scale(d: Desk, p: Page): Sheet {
  const { u, s } = d, unit = s.navigator.unit, now = SCALES.find(([, w]) => w === unit.width)?.[0] ?? 'Auto', x = PAGE.x + 170, w = PAGE.w - 340
  return {
    title: 'System – Setup CDI', sign: 'needle', over: p.ask === 'scale' ? choose(d, 'Select CDI Scale', SCALES.map(([name, w]) => [name, w] as const), unit.width, (w) => { unit.width = w }) : null,
    widgets: [setting(x, 90, w, 120, 'CDI Scale', now, () => ask(d, 'scale'), { size: 23, large: 32 }), setting(x, 226, w, 120, 'ILS CDI Capture', u.settings.capture ? 'Auto' : 'Manual', () => { u.settings.capture = !u.settings.capture }, { size: 23, large: 32 })],
  }
}
// hours is the clock's page.
export function hours(d: Desk, p: Page): Sheet {
  const o = d.u.settings.clock, x = PAGE.x + 170, w = PAGE.w - 340, names = { twelve: 'Local 12hr', local: 'Local 24hr', utc: 'UTC' } as const, size = Math.abs(o.offset), wide = `${o.offset < 0 ? '-' : '+'}${String(Math.floor(size)).padStart(2, '0')}:${String(Math.round((size % 1) * 60)).padStart(2, '0')}`
  return {
    title: 'System – Setup Date/Time', sign: 'date', over: p.ask === 'kind' ? choose(d, 'Select Time Format', (['twelve', 'local', 'utc'] as const).map((k) => [names[k], k] as const), o.kind, (k) => { o.kind = k })
      : p.ask === 'offset' ? choose(d, 'Select Local Offset', Array.from({ length: 105 }, (_, i) => i / 4 - 12).map((n) => [`${n < 0 ? '-' : '+'}${String(Math.floor(Math.abs(n))).padStart(2, '0')}:${String((Math.abs(n) % 1) * 60).padStart(2, '0')}`, n] as const), o.offset, (n) => { o.offset = n }) : null,
    widgets: [setting(x, 90, w, 120, 'Time Format', names[o.kind], () => ask(d, 'kind'), { size: 23, large: 32 }), setting(x, 226, w, 120, 'Local Offset', wide, o.kind === 'utc' ? null : () => ask(d, 'offset'), { size: 23, large: 32 })],
  }
}
// criteria says which airports are listed as near and counted on by the terrain system (2-92). Runways are measured in feet, or in metres where heights are.
const SURFACES = { any: 'Any', hard: 'Hard Only', soft: 'Hard/Soft', water: 'Water' } as const
export function criteria(d: Desk, p: Page): Sheet {
  const o = d.u.settings.nearest, m = measure(d, 'altitude'), x = PAGE.x + 170, w = PAGE.w - 340, value: Figure = { text: String(Math.round(o.length / m.size)), unit: m.unit }
  if (p.ask === 'length') return number(d, { title: 'Minimum Runway Length', unit: m.unit, most: 5, top: 25000 * 0.3048 / m.size, shut: quit(d), done: (n) => { o.length = n * m.size; d.u.near = {} } })
  return {
    title: 'System – Setup Nearest Airport', sign: 'nearest', over: p.ask === 'surface' ? choose(d, 'Select Runway Surface', (['any', 'hard', 'soft', 'water'] as const).map((k) => [SURFACES[k], k] as const), o.surface, (k) => { o.surface = k; d.u.near = {} }) : null,
    widgets: [setting(x, 66, w, 112, 'Runway Surface', SURFACES[o.surface], () => ask(d, 'surface'), { size: 23, large: 32 }), setting(x, 192, w, 112, 'Minimum Runway Length', value, () => ask(d, 'length', digits(o.length / m.size)), { size: 23, large: 32 }), toggle(x, 318, w, 112, 'Include User Airports', o.own, () => { o.own = !o.own; d.u.near = {} }, { size: 26 })],
  }
}
