// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The transponder's panel (2-75 to 2-83): its code, its mode, IDENT, the code for
// flight by sight, and its flight ID and ADS-B Out behind the Menu key.

import { INK } from '../paint'
import { identify, squawk as code, VFR } from '../suite'
import { group, key, words, zone } from '../touch'
import { altitude } from '../units'
import { heading, item, PAGE, plain, type Sheet, slide, toggle } from './frame'
import { entry, letters, put, round, rub, wrong } from './keypad'
import { ask, type Desk, leave, type Page, typed } from './state'

export function squawk(d: Desk, p: Page): Sheet {
  const { u, s } = d, t = u.typed, x = PAGE.x, on = s.transponder
  if (p.ask === 'flight') return { ...letters(d, { title: 'Flight ID', most: 8, done: (text) => { on.flight = text; p.ask = '' } }), back: () => { p.ask = '' } }
  const text = t.fresh ? on.code : t.text.padEnd(4, '_'), enter = (): void => { if (t.fresh || code(s, t.text)) leave(d); else t.wrong = 'Enter four digits.' }
  const mode = (name: string, is: typeof on.mode, at: number) => toggle(x + 556, at, 240, 80, name, on.mode === is, () => { on.mode = is }, { size: 23 })
  return {
    ground: 'black', menu: () => ask(d, 'menu'), push: enter, hint: 'Num Entry / Psh Enter',
    turn: (ring, clicks) => {
      if (t.fresh) { t.text = on.code; t.at = 0; t.fresh = false }
      if (ring === 'outer') { t.at = Math.max(0, Math.min(3, t.at + Math.sign(clicks))); return }
      const figures = t.text.padEnd(4, '0'), at = Math.min(3, t.at), next = (((Number(figures[at]) + clicks) % 8) + 8) % 8
      t.text = figures.slice(0, at) + String(next) + figures.slice(at + 1)
    },
    widgets: [
      zone(x, 0, PAGE.w, PAGE.h, { name: 'panel', paint: (c) => { plain(c, 0, 0, PAGE.w, PAGE.h); heading(c, 'XPDR', undefined, 0, PAGE.w) } }),
      entry(x + 40, 46, 250, 62, text, '', t.at, t.fresh || t.text.length === 4, 46, s.time, undefined, 'center'), key(x + 306, 44, 130, 66, 'Backspace', () => rub(d), { sign: 'erase', size: 19 }),
      ...[0, 1, 2, 3, 4, 5, 6, 7].map((f, i) => round(x + 88 + (i % 4) * 116, 178 + Math.floor(i / 4) * 112, 48, String(f), () => { put(d, String(f), 4); if (d.u.typed.text.length === 4) d.u.typed.at = 4 })),
      key(x + 30, 360, 150, 104, 'VFR', () => { u.typed = { ...typed(VFR), fresh: false }; code(s, VFR) }, { size: 28 }), key(x + 192, 360, 160, 104, 'IDENT', on.mode === 'standby' ? null : () => { if (t.text.length === 4 && !t.fresh) code(s, t.text); identify(s) }, { size: 28 }), key(x + 364, 360, 160, 104, 'Enter', enter, { size: 26, sign: 'enter' }),
      group(x + 544, 58, 264, 300, 'Mode', { size: 20 }), mode('Standby', 'standby', 84), mode('On', 'on', 172), mode('Altitude Reporting', 'altitude', 260),
      words(x + 676, 390, 'PRESS ALT', 20, { align: 'center', ink: INK.label }), { ...words(x + 676, 424, '', 28, { align: 'center' }), value: altitude(s.flight.pressure, u.settings.units) },
    ].map((w) => (u.shown === 'flight' && w.words === 'PRESS ALT' ? { ...w, words: 'FLT ID' } : u.shown === 'flight' && w.kind === 'words' && w.value !== undefined ? { ...w, value: on.flight || '________' } : w)),
    over: t.wrong ? wrong(d) : p.ask === 'menu' ? slide(d, 'XPDR Menu', [{ columns: 3, high: 96, items: [
      item('Data Field', () => { u.shown = u.shown === 'flight' ? 'pressure' : 'flight' }, { value: u.shown === 'flight' ? 'FLT ID' : 'PRESS ALT', size: 22, large: 27 }), item('ADS-B Out', () => { on.out = !on.out }, { lamp: on.out, size: 26 }), item('Flight ID', () => ask(d, 'flight', on.flight), { value: on.flight || '________', size: 22, large: 27 }),
    ] }]) : null,
  }
}
