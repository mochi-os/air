// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The windows that come up by themselves for the ground and for traffic while another
// page is open (2-109, 5-100, 5-150). The ground's comes first.

import { box, type Context, INK, plate, within } from '../paint'
import { tells } from '../suite'
import { key, type Layout, panel, type Widget, zone } from '../touch'
import { PAGE } from './frame'
import { type Desk, open, top } from './state'
import { land } from './terrain'
import { mute, scope } from './traffic'

// picture is the left of such a window: the page it speaks of, small.
const FRAME = { x: PAGE.x + 14, y: 14, w: 470, h: PAGE.h - 28 }, SIDE = { x: FRAME.x + FRAME.w + 12, w: PAGE.w - 28 - FRAME.w - 12 }
const framed = (paint: (c: Context) => void): Widget[] => [panel(PAGE.x + 4, 4, PAGE.w - 8, PAGE.h - 8, { tint: '#05070a', name: 'window' }), zone(FRAME.x, FRAME.y, FRAME.w, FRAME.h, { name: 'enlarged', paint: (c) => { within(c, 0, 0, FRAME.w, FRAME.h, () => paint(c)); box(c, 1, 1, FRAME.w - 2, FRAME.h - 2, 10, null, '#7fb2d8', 4) } })]
const keys = (page: string, told: string, back: string, ink: string, go: () => void, last: Widget, shut: () => void): Widget[] => {
  const half = (SIDE.w - 8) / 2
  return [key(SIDE.x, 18, SIDE.w, 126, `Go to ${page}`, go, { size: 27 }), zone(SIDE.x, 160, SIDE.w, 134, { name: 'threat', paint: (c) => plate(c, told, SIDE.w / 2, 67, 32, ink, back) }), last, key(SIDE.x + half + 8, 310, half, 156, 'Close', shut, { size: 25 })]
}
export function warned(d: Desk): Layout | null {
  const { u, s } = d, worst = s.alerts[0], page = top(u).name, half = (SIDE.w - 8) / 2
  if (worst && page !== 'terrain') {
    const told = tells(worst), name = `ground ${told.window}`, shut = (): void => { u.shut = name }
    if (u.shut === name) return null
    return { widgets: [...framed((c) => land(c, d, { x: 0, y: 0, w: FRAME.w, h: FRAME.h, key: 'warned', ring: 176, middle: { x: FRAME.w / 2, y: 262 }, size: 17 })), ...keys('Terrain', told.window, worst.level === 'warning' ? INK.red : INK.yellow, worst.level === 'warning' ? INK.white : INK.black, () => { shut(); open(d, 'terrain') }, key(SIDE.x, 310, half, 156, 'HTerrain Inhibit', () => { shut(); s.terrain.inhibited = true }, { size: 23, lamp: s.terrain.inhibited }), shut)], shut }
  }
  const near = s.contacts.find((c) => c.level === 'advisory')
  if (!near || page === 'traffic' || s.flight.grounded) return null
  const name = `traffic ${near.identifier}`, shut = (): void => { u.shut = name }
  if (u.shut === name) return null
  return { widgets: [...framed((c) => scope(c, d, { x: 0, y: 0, w: FRAME.w, h: FRAME.h, across: FRAME.w / 2, down: 218, ring: 188, size: 18 })), ...keys('Traffic', 'TRAFFIC', INK.yellow, INK.black, () => { shut(); open(d, 'traffic') }, key(SIDE.x, 310, half, 156, 'Mute Alert', u.silenced === near.identifier ? null : () => mute(d, near.identifier), { size: 23 }), shut)], shut }
}
