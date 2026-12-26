// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { develop } from '../lib/developer'
import { airframe, known } from './airframes'
import { available, joins, starts } from './tanker'

describe('the tanker', () => {
  it('is for developers only', () => {
    expect(available()).toBe(false)
    develop(true)
    expect(available()).toBe(true)
    develop(false)
  })

  it('starts a flight behind it only for a developer, in an aircraft that takes its fuel', () => {
    const kinds = ['fa18c', 'f16c', 'sr22t'].filter(known)
    expect(kinds).toContain('fa18c')
    expect(kinds.map((kind) => starts('tanker', kind))).toEqual(kinds.map(() => 'air')) // the setting off
    develop(true)
    for (const kind of kinds) {
      expect(joins(kind), kind).toBe(airframe(kind).refuel !== '')
      expect(starts('tanker', kind), kind).toBe(joins(kind) ? 'tanker' : 'air')
    }
    expect([starts('tanker', 'fa18c'), starts('carrier', 'fa18c')]).toEqual(['tanker', 'carrier'])
    develop(false)
    expect(starts('runway', 'fa18c')).toBe('runway')
  })

  it('is listed by the model viewer for everyone who opens it', () => {
    const viewer = readFileSync(fileURLToPath(new URL('../components/ModelViewer.tsx', import.meta.url)), 'utf8')
    const listed = viewer.split('\n').filter((line) => line.includes('tanker.built'))
    expect(listed).toHaveLength(1)
    expect(listed[0]).toMatch(/^\s*\.\.\.Object\.entries\(tanker\.built\)\.map\(.*\),$/)
  })
})
