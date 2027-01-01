// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { develop } from '../lib/developer'
import { airframe, known } from './airframes'
import { AFAR, apart, available, hail, joins, meets, sees, STATION, starts, VOICE } from './tanker'

describe('the tanker', () => {
  it('is for developers only', () => {
    expect(available()).toBe(false)
    develop(true)
    expect(available()).toBe(true)
    develop(false)
  })

  it('starts a flight by it only for a developer, in an aircraft that takes its fuel', () => {
    const kinds = ['fa18c', 'f16c', 'sr22t'].filter(known)
    expect(kinds).toContain('fa18c')
    for (const start of ['tanker', 'closing', 'distant']) expect(kinds.map((kind) => starts(start, kind)), start).toEqual(kinds.map(() => 'air')) // the setting off
    develop(true)
    for (const kind of kinds) {
      expect(joins(kind), kind).toBe(airframe(kind).refuel !== '')
      for (const start of ['tanker', 'closing', 'distant']) expect(starts(start, kind), kind).toBe(joins(kind) ? start : 'air')
    }
    expect([starts('tanker', 'fa18c'), starts('carrier', 'fa18c')]).toEqual(['tanker', 'carrier'])
    develop(false)
    expect(starts('runway', 'fa18c')).toBe('runway')
  })

  it('is near in two of its starts, and in no other start', () => {
    const all = ['tanker', 'closing', 'distant', 'air', 'carrier', 'joust']
    expect([all.filter(meets), all.filter(sees)]).toEqual([['tanker', 'closing', 'distant'], ['tanker', 'closing']])
  })

  it('has him two miles behind it and closing, or far off on any side, never pointing at it', () => {
    expect([apart('tanker', 'fa18c'), apart('air', 'fa18c')]).toEqual([null, null])
    const close = apart('closing', 'fa18c')!
    expect([close.distance, close.bearing, close.below!.toFixed(1), close.faster!.toFixed(1), close.altitude, close.speed]).toEqual([3704, Math.PI, '304.8', '25.7', undefined, undefined])
    const sides = new Set<number>()
    for (const a of [0, 0.2, 0.45, 0.7, 0.99]) for (const b of [0, 0.5, 0.999]) for (const c of [0.2, 0.8]) {
      const chances = [a, b, c]
      const { distance, bearing, heading, altitude, speed } = apart('distant', 'fa18c', () => chances.shift()!)!
      expect([distance, altitude, speed]).toEqual([AFAR * 1852, 3048, 220])
      const off = Math.cos(heading! - bearing - Math.PI) // against the way to the tanker
      expect(off).toBeLessThan(0.5 + 1e-9)
      sides.add(Math.floor((bearing / Math.PI) * 2))
    }
    expect([...sides].sort()).toEqual([0, 1, 2, 3])
  })

  it('tells him how it flies and where it is, each word of it recorded', () => {
    const track = readFileSync(fileURLToPath(new URL('../../../../../world/games/air/tanker/track.go', import.meta.url)), 'utf8')
    expect(track).toMatch(new RegExp(`Altitude = ${STATION.altitude} \\* 0\\.3048\\n\\s*Speed +=\\s*${STATION.speed} \\* 0\\.514444`))
    for (let bearing = 0; bearing < 360; bearing++) {
      const { values, spoken } = hail(bearing)
      const miss = Math.abs(((Number(values.bearing) - bearing + 540) % 360) - 180)
      expect(miss, String(bearing)).toBeLessThanOrEqual(5)
      expect(values.bearing).toMatch(/^(0[1-9]0|[12]\d0|3[0-6]0)$/)
      for (const name of spoken) expect(VOICE[name], name).toBeTruthy()
    }
    expect(hail(3).spoken).toEqual(['at-20000-feet-275-knots', 'bearing-360-30-miles'])
  })

  it('is listed by the model viewer for everyone who opens it', () => {
    const viewer = readFileSync(fileURLToPath(new URL('../components/ModelViewer.tsx', import.meta.url)), 'utf8')
    const listed = viewer.split('\n').filter((line) => line.includes('tanker.built'))
    expect(listed).toHaveLength(1)
    expect(listed[0]).toMatch(/^\s*\.\.\.Object\.entries\(tanker\.built\)\.map\(.*\),$/)
  })
})
