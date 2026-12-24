// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { expect, test } from 'vitest'
import { draw, type State } from './standby'

const D = Math.PI / 180
const photographed: State = { mach: 1.22, airspeed: 528 * 0.514444, altitude: 24490 * 0.3048, climb: 0, pitch: 7 * D, roll: 0, heading: 281 * D, load: 1, pressure: 1013.25 }
// drawn is the words put on the display in order, with where they stand if
// nothing turned them, after checking that every number is one.
function drawn(s: State) {
  const said: { words: string; x: number; y: number }[] = []
  let depth = 0
  const context = new Proxy({} as Record<string, unknown>, {
    get: (target, name: string) =>
      name in target ? target[name] : (...list: unknown[]) => {
        for (const v of list) if (typeof v === 'number') expect(Number.isFinite(v), `${name}(${list})`).toBe(true)
        depth += name === 'save' ? 1 : name === 'restore' ? -1 : 0
        if (name === 'fillText') said.push({ words: String(list[0]), x: Number(list[1]), y: Number(list[2]) })
      },
    set: (target, name: string, value) => ((target[name] = value), true),
  })
  draw(context as unknown as Parameters<typeof draw>[0], s)
  expect(depth).toBe(0)
  return said
}

test('it reads as the photographed display does', () => {
  const said = drawn(photographed), words = said.map((w) => w.words)
  for (const word of ['1.22M', '1013MB', '29.92IN', '540', '520', '528', '24600', '24490', '10', '281']) expect(words).toContain(word)
  const [above, below] = ['540', '520'].map((word) => said.find((w) => w.words === word)!.y)
  expect(below - above).toBeCloseTo(120, 6)
})

test('it draws in any attitude, and at rest', () => {
  for (const pitch of [-90, -45, 0, 88, 90]) for (const roll of [-180, -30, 0, 90, 180]) drawn({ ...photographed, pitch: pitch * D, roll: roll * D })
  const words = drawn({ ...photographed, mach: 0, airspeed: 0, altitude: -3, climb: -0.001, heading: -0.2 * D }).map((w) => w.words)
  expect(words).toContain('000') // not 360, and no minus before a nought
  expect(words).not.toContain('-0')
})
