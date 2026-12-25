// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { develop } from '../lib/developer'
import { available } from './tanker'

describe('the tanker', () => {
  it('is for developers only', () => {
    expect(available()).toBe(false)
    develop(true)
    expect(available()).toBe(true)
    develop(false)
  })

  it('is listed by the model viewer for everyone who opens it', () => {
    const viewer = readFileSync(fileURLToPath(new URL('../components/ModelViewer.tsx', import.meta.url)), 'utf8')
    const listed = viewer.split('\n').filter((line) => line.includes('tanker.built'))
    expect(listed).toHaveLength(1)
    expect(listed[0]).toMatch(/^\s*\.\.\.Object\.entries\(tanker\.built\)\.map\(.*\),$/)
  })
})
