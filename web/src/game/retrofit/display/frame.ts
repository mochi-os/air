// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the map side's pages have in common: the ground and the title, the row of keys
// at the foot, the bar under them that says what the knob goes to, and the tabs down the
// left of a page that has more than one.
// (190-01717-10 Rev U, 1-17 to 1-24.)

import { box, type Context, fall, INK, line, shape, sign, width, write } from '../paint'
import { messages, unread } from '../suite'
import { key, type Layout, type List, type Widget, zone } from '../touch'
import { controls, LABEL } from './controls'
import { back, blinks, open, page, type Room, type Unit, visit } from './state'
import { FOOTER, STRIP } from './windows'

const ZOOMS = /^(map|traffic|terrain|weather\/(broadcast|sirius|connext|scope|radar)|waypoint\/(airport|fix|vor|ndb))$/ // the pages whose range the inner knob changes
export const SPLITS = 75 // from one key of the row to the next
const SERVICE: Record<string, string> = { sirius: 'SXM', broadcast: 'FISB', connext: 'CNXT', scope: 'STRM' }
// PAGES is where the outer knob goes, by the names the bar has for them. The last is the pilot's own choice (2-32).
export const stops = (u: Unit): [string, string][] => [['MAP', 'map'], ['TRFC', 'traffic'], ['TERR', 'terrain'], ['CHRT', 'charts'], [SERVICE[u.setup.shortcut.split('/')[1]] ?? 'WX', u.setup.shortcut]]
export function strip(r: Room): Widget {
  const { u } = r
  return zone(0, STRIP, r.wide, 768 - STRIP, { paint: (c) => {
    c.fillStyle = '#000'
    c.fillRect(0, 0, r.wide, 30)
    const all: [string, boolean][] = u.borrowed ? controls(u).map((o) => [LABEL[o], u.control.which === o]) : stops(u).map(([name, to]) => [name, page(u) === to]), zooms = ZOOMS.test(page(u))
    let x = 8
    const word = u.borrowed ? 'Push Sync' : zooms ? 'Zoom' : ''
    if (word) { write(c, word, x, 15, 15, INK.white); x += width(c, word, 15) + 6; line(c, [[x, 15], [x + 9, 15]], INK.cyan, 2); shape(c, [[x + 14, 15], [x + 8, 10], [x + 8, 20]], INK.cyan); c.beginPath(); c.arc(x + 20, 15, 5, 0, 7); c.strokeStyle = INK.cyan; c.lineWidth = 2; c.stroke(); x += 34 }
    const wide = all.reduce((n, [name]) => n + width(c, name, 14) + 15, 0)
    box(c, x, 4, wide, 22, 3, '#0a0c0f', '#69727b', 1)
    for (const [name, lit] of all) {
      const w = width(c, name, 14) + 15
      if (lit) box(c, x + 1, 5, w - 3, 20, 2, '#0a5058')
      write(c, name, x + w / 2 - 1, 15.5, 14, lit ? INK.cyan : INK.white, 'center')
      x += w
      if (name !== all[all.length - 1][0]) line(c, [[x - 1, 7], [x - 1, 23]], '#767f88', 1)
    }
  } })
}
// advisory is the key that stands while there is anything to tell the pilot, and flashes while it is new (11-2).
export function advisory(r: Room, x: number, y: number): Widget[] {
  if (!messages(r.s, 'display').length) return []
  const lit = unread(r.s, 'display') && blinks(r.u.clock)
  return [key(x, y, 70, 77, 'Advisory', () => visit(r.u, 'advisories'), { sign: 'advisory', size: 14, chosen: lit })]
}
// foot is the row of keys: Back and Home always, the advisories while there are any, a menu where the page has one, then the page's own.
export function foot(r: Room, menu: string | null, more: ((x: number, y: number) => Widget)[] = [], leave?: () => void): Widget[] {
  const { u } = r, out: Widget[] = []
  let x = 5
  const put = (k: Widget[]) => { out.push(...k); x += SPLITS * k.length }
  put([key(x, FOOTER, 70, 77, 'Back', leave ?? (() => back(u)), { sign: 'back', size: 17 })])
  put([key(x, FOOTER, 70, 77, 'Home', () => visit(u, 'home'), { sign: 'home', size: 17 })])
  put(advisory(r, x, FOOTER))
  if (menu) put([key(x, FOOTER, 70, 77, 'Menu', () => open(u, r.p, menu), { sign: 'menu', size: 17 })])
  for (const m of more) put([m(x, FOOTER)])
  out.push(strip(r))
  return out
}
// ground is a page's own, with its title.
export const ground = (r: Room, title: string, mark?: string): Widget => zone(0, 0, r.wide, STRIP, { name: 'ground', paint: (c) => {
  c.fillStyle = '#25282d'
  c.fillRect(0, 0, r.wide, STRIP)
  box(c, 0, 0, r.wide, 32, 0, fall(c, 0, 32, '#454a51', '#15181c'))
  if (title) heading(c, title, r.wide / 2, 17, mark)
} })
export function heading(c: Context, title: string, x: number, y: number, mark?: string): void {
  write(c, title, x + (mark ? 13 : 0), y, 19, INK.white, 'center')
  if (mark) sign(c, mark, x - width(c, title, 19) / 2 - 4, y, 21)
}
// tabs are keys down the left edge, the one open lying over the pane it belongs to (1-19).
export function tabs(r: Room, name: string, names: string[], y: number, high: number, wide = 104, dark: string[] = []): Widget[] {
  const { u } = r, now = u.tab[name] ?? names[0], each = Math.min(82, high / names.length)
  return names.map((n, i) => zone(4, y + i * each, wide, each - 4, { name: `tab ${n}`, words: n, press: dark.includes(n) ? undefined : () => { u.tab[name] = n }, paint: (c) => {
    const on = n === now, h = each - 4
    box(c, 0, 0, wide + (on ? 4 : 0), h, [7, 0, 0, 7], on ? fall(c, 0, h, '#f2f7fb', '#c4d3e0') : dark.includes(n) ? fall(c, 0, h, '#4a5868', '#36424f') : fall(c, 0, h, '#8ea6bb', '#5d7488'), dark.includes(n) ? '#66737f' : '#dfe8ef', 1.4)
    const parts = n.split(' ').length > 1 && width(c, n, 17) > wide - 12 ? n.split(' ') : [n]
    parts.forEach((p, k) => write(c, p, wide / 2, h / 2 + (k - (parts.length - 1) / 2) * 19, 17, on ? '#0b0f14' : dark.includes(n) ? '#1a222b' : '#101820', 'center', on ? 600 : 500))
  } }))
}
export const chosen = (u: Unit, name: string, names: string[]): string => u.tab[name] ?? names[0]
// pane is the frame a tab's list lies in.
export const pane = (x: number, y: number, w: number, h: number): Widget => zone(x, y, w, h, { name: 'pane', paint: (c) => { box(c, 0, 0, w, h, 9, '#0b0d10', '#b9cddd', 3) } })
export const list = (name: string, x: number, y: number, w: number, h: number, high: number, widgets: Widget[]): List => ({ name, x, y, w, h, high, widgets })
// framed is a page of one kind: a title, what is on it, and the row of keys.
export const framed = (r: Room, title: string, widgets: Widget[], lists: List[] = [], menu: string | null = null, more: ((x: number, y: number) => Widget)[] = [], mark?: string): Layout => ({ widgets: [ground(r, title, mark), ...widgets, ...foot(r, menu, more)], lists })
