// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { type ReactNode } from 'react'
import { describe, expect, it, vi } from 'vitest'

// lib/web's index reaches for a page through its theme provider: none here
vi.mock('@mochi/web/context/theme-provider.tsx', () => ({ ThemeProvider: ({ children }: { children: ReactNode }) => children, useTheme: () => ({ theme: 'light', setTheme: () => {} }) }))
const { chords, holding, reach, release, used } = await import('./order')

describe('the mapping tabs key by key and button by button', () => {
  it('lists each key in use once: letters, digits, function keys, punctuation, arrows, then named keys', () => {
    expect(used(['F10', 'Enter', 'ArrowUp', 'Equal', 'Digit2', 'Shift+KeyB', 'F2', 'KeyB', 'Minus', 'Digit1', 'KeyA', 'None', '', 'Shift+KeyZ'])).toEqual([
      'KeyA',
      'KeyB', // and Shift+B on its row
      'KeyZ', // listed for its Shift chord alone
      'Digit1',
      'Digit2',
      'F2',
      'F10', // by number, not as text
      'Equal',
      'Minus',
      'ArrowUp',
      'Enter',
    ])
  })

  it('places a key bound by character with the key that types it, and offers it no Shift', () => {
    expect(used(['KeyH', 'g', 'KeyF', '7', 'Digit8', 'Digit6'])).toEqual(['KeyF', 'g', 'KeyH', 'Digit6', '7', 'Digit8'])
    expect(chords('KeyB')).toEqual(['KeyB', 'Shift+KeyB'])
    expect(chords('\\')).toEqual(['\\'])
  })

  it("names the controls on a button's press or hold, both of a pair that shares it", () => {
    const buttons = { fire: '0', 'brake.wheel': '0', flares: '1:hold', gear: '2,1', spare: 'x' }
    const actions = Object.keys(buttons)
    expect(holding(buttons, actions, 0, false)).toEqual(['fire', 'brake.wheel'])
    expect(holding(buttons, actions, 1, false)).toEqual(['gear'])
    expect(holding(buttons, actions, 1, true)).toEqual(['flares'])
    expect(holding(buttons, actions, 2, false)).toEqual(['gear'])
    expect(holding(buttons, actions, 3, false)).toEqual([])
  })

  it("takes one button's press or hold off every control on it, and leaves the rest", () => {
    const buttons = { fire: '0', flares: '1:hold', gear: '2,1', chaff: '1' }
    expect(release(buttons, 1, false)).toEqual({ fire: '0', flares: '1:hold', gear: '2', chaff: '' })
    expect(release(buttons, 1, true)).toEqual({ fire: '0', flares: '', gear: '2,1', chaff: '1' })
  })

  it('reaches one past the highest button any control is on', () => {
    expect(reach({ fire: '3,10:hold', gear: '', spare: 'x' })).toBe(11)
    expect(reach({})).toBe(0)
  })
})
