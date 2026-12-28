// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The questions the unit asks by itself, over whatever page is open: whether to go on past
// the missed approach point (3-153), the runway an arrival still wants (3-149), and what
// came of a timer.

import { resume } from '../../garmin/guidance'
import { key, type Layout, words } from '../touch'
import { pop } from './frame'
import { type Desk, open } from './state'

export function prompted(d: Desk): Layout | null {
  const { u, s } = d, shut = (): void => { u.prompt = '' }, title = { missed: 'Missed Approach Waypoint Reached', runway: 'Select Arrival Runway' }[u.prompt]
  if (!title) return null
  if (u.prompt === 'missed') return pop(title, 680, 230, (x, y, w, h) => ({ widgets: [
    key(x + 6, y + 40, w / 2 - 12, h - 60, 'Remain Suspended', shut, { size: 25 }), key(x + w / 2 + 6, y + 40, w / 2 - 12, h - 60, 'Activate GPS Missed Approach', () => { shut(); s.source = 'gps'; resume(s.navigator) }, { size: 25 }),
  ] }), shut)
  return pop(title, 640, 250, (x, y, w, h) => ({ widgets: [
    words(x + w / 2, y + 30, 'Select appropriate runway for', 24, { align: 'center' }), words(x + w / 2, y + 62, 'arrival procedure.', 24, { align: 'center' }),
    key(x + w / 2 - 210, y + h - 78, 200, 72, 'Select Runway', () => { shut(); open(d, 'procedure', { kind: 'arrival' }) }, { size: 23 }), key(x + w / 2 + 10, y + h - 78, 200, 72, 'OK', shut, { size: 25 }),
  ] }), shut)
}
