// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { expect, it, vi } from 'vitest'
import { shores } from './shores'

const MILE = 1852, D = Math.PI / 180
const home = { latitude: 56, longitude: -4 }
const away = (latitude: number, longitude: number) => ({ north: (latitude - 56) * 60 * MILE, east: (longitude + 4) * 60 * MILE * Math.cos(56 * D) })
// an island 40 km across, 50 km north of home, and a mainland east of 100 km
const world = (latitude: number, longitude: number) => {
  const { north, east } = away(latitude, longitude)
  return Math.hypot(north - 50e3, east) < 20e3 || east > 100e3 ? 30 : 0
}

it('finds an island whole and a coast from edge to edge, a few places a frame', () => {
  const ground = vi.fn(world), map = shores(ground)
  map.step(home, 100)
  expect(ground).toHaveBeenCalledTimes(100)
  expect(map.lines(home)).toEqual([])
  for (let k = 0; k < 70; k++) map.step(home, 100)
  const lines = map.lines(home)
  expect(lines).toHaveLength(2)
  const island = lines.find((line) => line[0].east < 50e3)!, coast = lines.find((line) => line !== island)!
  expect(island[0]).toEqual(island[island.length - 1])
  for (const at of island) expect(Math.abs(Math.hypot(at.north - 50e3, at.east) - 20e3)).toBeLessThan(200)
  for (const at of coast) expect(Math.abs(at.east - 100e3)).toBeLessThan(200)
  expect(Math.abs(coast[0].north - coast[coast.length - 1].north)).toBeGreaterThan(400e3)
  const asked = ground.mock.calls.length
  map.step(home, 100)
  expect(ground).toHaveBeenCalledTimes(asked) // nothing more to ask while the jet stays near
})

it('moves with the jet and is made again once it has gone far', () => {
  const map = shores(world), on = { latitude: 56.25, longitude: -4 } // 27.8 km north
  for (let k = 0; k < 70; k++) map.step(home, 100)
  const island = (at: typeof home) => map.lines(at).find((line) => Math.abs(line[0].east) < 50e3)!
  expect(island(on)[0].north).toBeCloseTo(island(home)[0].north - 15 * MILE, 0)
  const far = { latitude: 57.2, longitude: -4 }
  const before = map.lines(far).length
  map.step(far, 100)
  expect(map.lines(far)).toHaveLength(before) // the old one until then
  for (let k = 0; k < 70; k++) map.step(far, 100)
  expect(island(far)[0].north).toBeLessThan(-60e3)
})

it('draws nothing where the world has no ground yet', () => {
  const map = shores(() => null)
  for (let k = 0; k < 70; k++) map.step(home, 100)
  expect(map.lines(home)).toEqual([])
})
