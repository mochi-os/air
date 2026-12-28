// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Flight Plan Catalog (3-107 to 3-110): the plans kept, what may be done with one,
// and its preview, map and legs side by side or the map alone.

import { fresh, invert, type Plan, route } from '../../garmin/plan'
import { INK, write } from '../paint'
import { key, type Layout, type Widget, words } from '../touch'
import { empty, replace } from './editing'
import { confirm, identity, item, list, PAGE, quit, type Sheet, slide, trimmed, well } from './frame'
import { letters } from './keypad'
import { preview } from './mapping'
import { board, called, ends, spotted } from './plans'
import { ask, type Desk, go, leave, open, type Page, top } from './state'

const MOST = 99
export function catalogue(d: Desk, p: Page): Sheet {
  const { u } = d, i = p.about.index ?? -1, plan = u.catalogue[i], wide = PAGE.w - 28
  if (u.catalogue.some(empty)) u.catalogue = u.catalogue.filter((o) => !empty(o)) // one begun and left empty
  const flown = (o: Plan): void => { replace(d, o); go(d, 'plan') }, about = (what: string) => () => { ask(d, what) }
  const rows = u.catalogue.map((o, k): Widget => key(2, k * 82 + 2, wide - 8, 76, '', () => { p.about = { ...p.about, index: k }; ask(d, 'options') }, { name: `route ${ends(o)}`, paint: (c) => { write(c, ends(o), 16, o.name ? 26 : 38, 29, INK.cyan); if (o.name) write(c, trimmed(o.name, 40), 16, 57, 20, INK.white) } }))
  rows.push(key(2, u.catalogue.length * 82 + 2, wide - 8, 76, 'Create New Catalog Route', u.catalogue.length < MOST ? () => { u.catalogue.push(fresh()); open(d, 'stored', { index: u.catalogue.length - 1 }) } : null, { size: 25 }))
  const over = ((): Layout | null => {
    if (p.ask === 'menu') return slide(d, 'Catalog Menu', [{ columns: 3, high: 88, items: [item('Import', null), item('Delete All', u.catalogue.length ? about('all') : null), item('Delete Pending', null)] }]) // nothing to import from, so nothing pending
    if (p.ask === 'all') return confirm(d, 'Delete all flight plans\nin the catalog?', () => { u.catalogue = [] })
    if (!plan) return null
    if (p.ask === 'options') return slide(d, `Route Options – ${ends(plan)}`, [{ columns: 3, high: 88, items: [item('Activate', about('activate')), item('Invert & Activate', about('invert')), item('Preview', () => { quit(d)(); open(d, 'preview', { index: i }) }, { sign: 'plan' }), item('Edit', () => { quit(d)(); open(d, 'stored', { index: i }) }), item('Copy', u.catalogue.length < MOST ? () => { quit(d)(); u.catalogue.push({ ...plan, name: plan.name }) } : null), item('Delete', about('delete'))] }])
    if (p.ask === 'activate') return confirm(d, 'Activate stored flight plan?', () => flown(plan))
    if (p.ask === 'invert') return confirm(d, 'Invert and activate\nstored flight plan?', () => flown(invert(plan)))
    if (p.ask === 'delete') return confirm(d, `Delete ${ends(plan)}\nfrom the catalog?`, () => { u.catalogue = u.catalogue.filter((_, k) => k !== i) })
    return null
  })()
  return { title: 'Flight Plan Catalog', sign: 'plan', menu: () => ask(d, 'menu'), over, widgets: [well(PAGE.x + 4, 48, PAGE.w - 8, 434)], lists: [list(d, 'catalogue', PAGE.x + 12, 54, wide, 422, rows)] }
}
// comment is the words kept with a stored plan.
export const comment = (d: Desk, index: number): Sheet => ({ ...letters(d, { title: 'Comment', most: 22, words: true, done: (text) => { const o = d.u.catalogue[index]; if (o) d.u.catalogue[index] = { ...o, name: text }; top(d.u).ask = '' } }), back: quit(d) })

// glance is a plan's legs beside its map (3-108).
export function glance(d: Desk, p: Page): Sheet {
  const { u } = d, b = board(d, p), whole = p.tab === 'full', side = whole ? 0 : 290, area = { x: PAGE.x + side + 4, y: 50, w: PAGE.w - side - 8, h: 348 }, view = preview(d, b.plan, { ...area, key: 'preview', ring: 130 })
  const legs = route(b.plan).map((l, i): Widget => { const spot = spotted(d, l); return spot ? { ...identity(d, 2, i * 48 + 2, side - 24, 46, { ...spot, title: '' }) } : { kind: 'words', x: 14, y: i * 48 + 25, w: 0, h: 0, words: called(d, l)[0], size: 21 } })
  const stored = p.about.index !== undefined, x = PAGE.x + 4, w = PAGE.w - 8, third = (w - 16) / 3
  return {
    title: 'Flight Plan Preview', sign: 'plan', picture: view.picture, zoom: view.zoom,
    widgets: [
      view.hand, ...(whole ? [] : [well(PAGE.x + 4, 50, side - 4, 348), words(PAGE.x + side / 2, 66, 'Sequence', 18, { align: 'center', ink: INK.label })]),
      key(x, 404, third, 76, whole ? 'Split' : 'Full', () => { p.tab = whole ? '' : 'full'; u.charts.preview.middle = null }, { sign: whole ? 'split' : 'full', size: 21 }), key(x + third + 8, 404, third, 76, 'Store', stored ? null : () => { u.catalogue.push(b.plan); leave(d) }, { size: 25 }), key(x + 2 * (third + 8), 404, third, 76, 'Activate', empty(b.plan) ? null : () => ask(d, 'activate'), { size: 25 }),
    ],
    lists: whole ? [] : [list(d, 'sequence', PAGE.x + 10, 80, side - 16, 314, legs)], over: p.ask === 'activate' ? confirm(d, 'Activate stored flight plan?', () => { replace(d, b.plan); go(d, 'plan') }) : null,
  }
}
