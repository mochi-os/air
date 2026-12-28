// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Every page is opened and every lit key on it touched, each from the same start, and what
// comes of it is drawn: nothing may throw, leave the canvas saved or draw nothing.

import { describe, expect, test } from 'vitest'
import { all, bench, country, laden, NAMES } from './samples'

const PART = Math.ceil(NAMES.length / 4)
describe('every page and every key, in the air with a plan and all databases', () => {
  test.each([0, 1, 2, 3])('part %i', { timeout: 200000 }, async (part) => {
    expect(all(laden(bench(await country())), NAMES.slice(part * PART, (part + 1) * PART), 250)).toEqual([])
  })
})
