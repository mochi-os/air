// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Emergency page (6-2 to 6-29). Smart Glide wants a Garmin attitude display and an
// aeroplane's glide, and Emergency Descent a pressurised cabin and an autopilot with that
// mode: this aircraft has neither, so the page says only that nothing is active.

import { INK } from '../paint'
import { group, panel, words } from '../touch'
import { PAGE, type Sheet } from './frame'
import { icon } from './icons'

export function emergency(): Sheet {
  const x = PAGE.x + 14, w = PAGE.w - 28, middle = PAGE.x + PAGE.w / 2
  return { title: 'Emergency', sign: 'emergency', widgets: [
    panel(x, 62, w, 410, { tint: INK.black, name: 'well' }), group(x, 62, w, 410, 'Emergency Mode Status', { size: 21 }),
    icon(middle - 290, 98, 270, 150, 'Smart Glide', 'glide', null, { size: 27 }), icon(middle + 20, 98, 270, 150, 'Emergency Descent', 'descent', null, { size: 27 }), words(middle, 350, 'No Emergency Mode Active', 38, { align: 'center' }),
  ] }
}
