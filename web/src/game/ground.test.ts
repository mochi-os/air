// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { available } from './ground'

describe('available', () => {
  it('opens air-to-ground in developer mode', () => {
    expect(available('?developer=1')).toBe(true)
    expect(available('?task=free&developer=1')).toBe(true)
  })

  it('reads the flag the router writes as JSON', () => {
    expect(available('?developer=%221%22')).toBe(true)
  })

  it('keeps air-to-ground closed to everyone else', () => {
    expect(available('')).toBe(false)
    expect(available('?developer=0')).toBe(false)
    expect(available('?developer=true')).toBe(false)
    expect(available('?task=free')).toBe(false)
  })
})
