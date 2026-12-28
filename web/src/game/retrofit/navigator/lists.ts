// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The aircraft's checklists (4-20 to 4-23), ticked off by hand, and what the unit records
// and what its other sensors would show: the logs, which go to a card, and the carbon
// monoxide detector, which this aircraft has none of (2-117, 5-153).

import { box, INK, line, width, write } from '../paint'
import { group, key, type Layout, panel, type Widget, words, zone } from '../touch'
import { choose, item, list, PAGE, quit, setting, type Sheet, slide, toggle } from './frame'
import { picture } from './icons'
import { ask, type Desk, type Page } from './state'

const mark = (list: number, i: number): string => `${list}:${i}`
export function checklist(d: Desk, p: Page): Sheet {
  const { u, s } = d, all = s.profile.lists, now = Math.min(Math.max(0, all.length - 1), Number(p.tab) || 0), one = all[now], done = one ? one.items.every((_, i) => u.ticked[mark(now, i)]) : false, x = PAGE.x + 6, w = PAGE.w - 12, group = s.profile.name
  const turned = (to: number): void => { p.tab = String(to); delete u.touching.scroll.checklist }, clear = (index: number | null): void => { u.ticked = index === null ? {} : Object.fromEntries(Object.entries(u.ticked).filter(([k]) => !k.startsWith(`${index}:`))); quit(d)() }
  const over = ((): Layout | null => {
    if (!one) return null
    if (p.ask === 'menu') return slide(d, 'Checklist Menu', [{ columns: 2, high: 88, items: [item('Group', () => ask(d, 'group'), { value: group, size: 20, large: 25 }), item('Checklist', () => ask(d, 'list'), { value: one.name, size: 20, large: 25 }), item('Clear Current Checklist', () => clear(now)), item('Clear All Checklists', () => clear(null))] }])
    if (p.ask === 'group') return choose(d, 'Select Checklist Group', [[group, 0] as const], 0, () => undefined, 560)
    if (p.ask === 'list') return choose(d, 'Select Checklist', all.map((o, i) => [o.name, i] as const), now, turned, 640)
    return null
  })()
  if (!one) return { title: 'Checklists', sign: 'checklist', widgets: [panel(x, 50, w, 430, { tint: INK.black, name: 'well' }), words(PAGE.x + PAGE.w / 2, 240, 'No Checklists', 26, { align: 'center', ink: INK.grey })] }
  const wide = w - 16, high = 66, rows = one.items.flatMap((o, i): Widget[] => {
    const on = !!u.ticked[mark(now, i)], ink = on ? INK.green : INK.white, tick = (): void => { u.ticked = { ...u.ticked, [mark(now, i)]: !on } }
    return [zone(2, i * high + 2, wide - 12, high - 4, { name: `item ${o.ask}`, press: tick, paint: (c) => {
      box(c, 1, 1, 58, high - 6, 5, '#12161d', INK.edge, 1.6)
      if (on) picture(c, 'check', 30, (high - 4) / 2, 40)
      const end = wide - 24, size = Math.min(25, (25 * (end - 90)) / Math.max(1, width(c, o.ask, 25) + width(c, o.answer, 25) + 30)), from = 74 + width(c, o.ask, size) + 8, to = end - width(c, o.answer, size) - 8, y = (high - 4) / 2
      write(c, o.ask, 74, y, size, ink); write(c, o.answer, end, y, size, ink, 'right')
      c.save(); c.setLineDash([2, 6]); if (to > from) line(c, [[from, y + size * 0.3], [to, y + size * 0.3]], ink, 1.6); c.restore()
    } })]
  })
  rows.push(key(2, one.items.length * high + 6, wide - 12, 70, 'Go to Next Checklist', now < all.length - 1 ? () => turned(now + 1) : null, { size: 25 }))
  return {
    title: one.name, sign: 'checklist', menu: () => ask(d, 'menu'), over, widgets: [panel(x, 48, w, 390, { tint: INK.black, name: 'well' }), panel(x, 442, w, 40, { tint: INK.panel, name: 'state' }), words(PAGE.x + PAGE.w / 2, 462, done ? 'Checklist is complete' : 'Checklist is not complete', 24, { align: 'center', ink: done ? INK.green : INK.white })],
    lists: [list(d, 'checklist', x + 8, 52, wide, 382, rows)],
  }
}

// logs is what the unit has recorded of itself, each kind to be written to a card in its slot; there is none in it.
export function logs(d: Desk): Sheet {
  void d
  const x = PAGE.x + 160, w = PAGE.w - 320
  return { title: 'Utilities – Logs', sign: 'log', widgets: [...['WAAS Diagnostic Log', 'Flight Data Log', 'Database System ID Log'].map((name, i) => key(x, 76 + i * 108, w, 96, name, null, { size: 27 })), words(PAGE.x + PAGE.w / 2, 430, 'No SD Card', 24, { align: 'center', ink: INK.grey })] }
}
// monoxide has the detector's page without a detector: every field empty, every control grey.
export function monoxide(d: Desk): Sheet {
  void d
  const x = PAGE.x + 14, w = PAGE.w - 28, half = (w - 10) / 2, right = x + half + 10
  return { title: 'Utilities – CO Monitor', sign: 'gas', widgets: [
    panel(x, 54, half, 200, { tint: INK.black, name: 'level' }), words(x + half / 2, 86, 'Current CO Level', 21, { align: 'center', ink: INK.label }), { ...words(x + half / 2, 160, '', 60, { align: 'center' }), value: { text: '___', unit: 'PPM' } }, words(x + half / 2, 226, 'No Data', 22, { align: 'center', ink: INK.grey }),
    toggle(right, 54, half, 94, 'Inhibit CO Alerts', false, null, { size: 26 }), panel(right, 158, half, 96, { tint: INK.black, name: 'times' }), words(right + 16, 184, 'Alert Time Elapsed', 20, { ink: INK.label }), words(right + half - 16, 184, '__:__', 24, { align: 'right' }), words(right + 16, 228, 'Sensor Expiration Date', 20, { ink: INK.label }), words(right + half - 16, 228, '__/__/__', 24, { align: 'right' }),
    group(x, 280, w, 150, 'Custom CO Advisory', { size: 20 }), setting(x + 14, 306, half - 20, 108, 'CO Level', 'None', null, { large: 28 }), setting(right + 6, 306, half - 20, 108, 'Issue After', { text: '__', unit: 'MIN' }, null, { large: 28 }),
  ] }
}
