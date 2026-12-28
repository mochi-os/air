// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the Perspective Touch+'s pages share: its colours and its softkeys, with
// what every Garmin display draws with. Colours were read off the pilot's
// guide's own screens (190-02955-03 Rev A).

import { box, fall, width, write } from '../garmin/draw'
import type { Context } from '../garmin/map'

export * from '../garmin/draw'

export const INK = {
  white: '#ffffff', grey: '#8f9396', dim: '#54585b', black: '#000000',
  green: '#76c04e', bright: '#69e04a', cyan: '#7fe0df', magenta: '#c060d8', yellow: '#ffde17', amber: '#ffc20e', red: '#ee3124', blue: '#0f8fc0',
  panel: '#23282a', edge: '#5b6266', bar: '#1f2a30', glass: 'rgba(24,34,48,0.55)', shade: 'rgba(0,0,0,0.42)',
} as const

// Key is one of the twelve softkeys under a display.
export interface Key { words: readonly string[]; value?: string; lamp?: boolean; off?: boolean; tone?: 'warning' | 'caution' | 'advisory' }
const TONES = { warning: ['#f23c1e', '#b4211c', '#ffffff'], caution: ['#ffdf28', '#fbc11f', '#3a3626'], advisory: ['#c6cbcd', '#9fcad2', '#3b4144'] } as const
export function softkeys(c: Context, keys: readonly (Key | null)[], x: number, y: number, w: number, h: number, most = 12): void {
  const each = w / 12
  c.fillStyle = '#0c1012'
  c.fillRect(x, y, w, h)
  for (let i = 0; i < most; i++) {
    const key = keys[i] ?? null, at = x + i * each
    box(c, at + 0.7, y + 0.8, each - 1.4, h - 1.6, 3, key?.tone ? fall(c, y, h, TONES[key.tone][0], TONES[key.tone][1]) : fall(c, y, h, '#4a5054', '#22272a'), '#676e72', 0.5)
    if (!key) continue
    const ink = key.tone ? TONES[key.tone][2] : key.off ? INK.dim : INK.white, lines = key.value !== undefined || key.lamp !== undefined ? 3 : Math.max(2, key.words.length)
    const words = key.value !== undefined ? [...key.words, key.value] : key.words
    const first = lines === 3 && words.length < 3 ? y + h * 0.3 : y + h / 2 - ((words.length - 1) * h * 0.33) / 2
    words.forEach((t, k) => {
      const value = key.value !== undefined && k === words.length - 1
      let size = h * 0.29
      const wide = width(c, t, size)
      if (wide > each - 5) size *= (each - 5) / wide
      write(c, t, at + each / 2, first + k * h * 0.32, size, value && !key.off ? INK.cyan : ink, 'center')
    })
    if (key.lamp !== undefined) box(c, at + each * 0.36, y + h * 0.85, each * 0.28, h * 0.07, 1, key.lamp ? INK.bright : '#6d7376')
  }
}
