// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, test } from 'vitest'
import { legal, shown, steps, turned, typed } from './channel'

describe('channels', () => {
  test('each band has its own steps, and 8.33 kHz names leave out the four in each hundred that are not used', () => {
    expect([steps('nav', 25000).length, steps('com', 25000).length, steps('com', 8330).length]).toEqual([20, 40, 160])
    expect([118005000, 118020000, 118025000, 136990000, 137000000].map((f) => legal('com', f, 8330))).toEqual([true, false, true, true, false])
    expect([108000000, 108025000, 117950000, 118000000].map((f) => legal('nav', f, 25000))).toEqual([true, false, true, false])
  })
  test('the rings go round, each by itself', () => {
    expect(turned('com', 136975000, 25000, 'large', 1)).toBe(118975000)
    expect(turned('com', 136975000, 25000, 'small', 1)).toBe(136000000)
    expect(turned('nav', 108000000, 25000, 'large', -1)).toBe(117000000)
    expect(turned('com', 118015000, 25000, 'small', 1)).toBe(118025000)
    expect(turned('com', 118015000, 25000, 'small', -1)).toBe(118000000)
  })
  test('figures are filled in on both sides, and what cannot be tuned is refused', () => {
    expect(['2185', '12185', '12102', '118', '18', '1181'].map((t) => typed('com', t, 25000))).toEqual([121850000, 121850000, 121025000, 118000000, 118000000, 118100000])
    expect(typed('com', '999', 25000)).toBeNull()
    expect(typed('nav', '1105', 25000)).toBe(110500000)
  })
  test('they are written as the radio writes them', () => {
    expect([shown('com', 121025000, 25000), shown('com', 118005000, 8330), shown('nav', 110500000, 8330)]).toEqual(['121.02', '118.005', '110.50'])
  })
})
