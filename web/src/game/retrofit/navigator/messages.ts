// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The messages (8-2 to 8-22): the newest first, each with what to do about it where the
// unit can do it. MSG again acknowledges them all.

import { INK, line, write } from '../paint'
import { messages as standing } from '../suite'
import { key, panel, type Widget, words, zone } from '../touch'
import { list, PAGE, type Sheet, trimmed } from './frame'
import { type Desk, open, top } from './state'

// Something that is told only once stands under a name that begins so, and goes as it is acknowledged; anything else stands for as long as it is so.
export const ONCE = 'once '
const HIGH = 84
export function messages(d: Desk): Sheet {
  const { s } = d, all = standing(s, 'navigator'), w = PAGE.w - 28
  // what a message offers besides being read
  const deed = (name: string): { words: string; press: () => void } | null => {
    if (name === 'satellites') return { words: 'SBAS Providers', press: () => { open(d, 'satellites'); top(d.u).ask = 'providers' } }
    if (name.startsWith(`${ONCE}notice `)) { const index = Number(name.slice(ONCE.length + 7)); return d.u.notices.some((o) => o.name === index) ? { words: 'Edit', press: () => open(d, 'notice', { index }) } : null }
    if (name === 'runway') return { words: 'Select Runway', press: () => open(d, 'procedure', { kind: 'arrival' }) }
    return null
  }
  const rows: Widget[] = all.flatMap((m, i) => {
    const does = deed(m.name), y = i * HIGH
    return [
      zone(2, y, w - 14, HIGH, { name: `message ${m.name}`, paint: (c) => { write(c, m.title, 10, 24, 25, INK.white, 'left', 700); write(c, trimmed(m.words, does ? 62 : 82), 10, 55, 21, m.read ? INK.label : INK.white); line(c, [[0, HIGH - 1], [w - 14, HIGH - 1]], INK.dim, 1) } }),
      ...(does ? [key(w - 188, y + 6, 170, HIGH - 14, does.words, does.press, { size: 21, name: `do ${m.name}` })] : []),
    ]
  })
  return {
    title: 'Messages', sign: 'message', widgets: [panel(PAGE.x + 6, 48, PAGE.w - 12, 432, { tint: INK.black, name: 'well' }), ...(all.length ? [] : [words(PAGE.x + PAGE.w / 2, 260, 'No Messages', 26, { align: 'center', ink: INK.grey })])],
    lists: all.length ? [list(d, 'messages', PAGE.x + 12, 54, w + 4, 420, rows)] : undefined,
  }
}
