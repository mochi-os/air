// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { span } from './legends'
import { LONGEST, REGISTRATION, registered, tidy } from './registration'

describe('a registration', () => {
  it('keeps capital letters, digits and hyphens, ten at most', () => {
    expect(tidy('m-ochi')).toBe('M-OCHI')
    expect(tidy(' n22 si!')).toBe('N22SI')
    expect(tidy('\u202eЖé<b>1')).toBe('B1')
    expect(tidy('x'.repeat(40))).toBe('X'.repeat(LONGEST))
  })

  it('is M-OCHI where none is set or known', () => {
    expect(REGISTRATION).toBe('M-OCHI')
    for (const none of ['', '  ', undefined, null, 7]) expect(registered(none)).toBe('M-OCHI')
    expect(registered('g-abcd')).toBe('G-ABCD')
  })

  it('can be drawn whatever it holds: the face has every character', () => {
    for (const c of 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-') expect(span(c)).toBeGreaterThan(0)
  })
})
