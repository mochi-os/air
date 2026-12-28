// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, test } from 'vitest'
import { geodesic } from '../earth'
import type { Airport } from '../garmin/database'
import { direct } from '../garmin/guidance'
import { project } from '../garmin/map'
import { arrive, fresh } from '../garmin/plan'
import { chart, drag, follow, found, home, kit, panned, plot, point, RANGES, scale, told } from './chart'
import { D, FOOT, KNOT, MILE } from './paint'
import { begin, here, step } from './suite'
import { flight, make, paper, place, profile, world } from './testing'

const LOOK = { key: 'map', x: 10, y: 20, w: 500, h: 400, ring: 150 }
const ready = async (o = {}) => {
  const w = await world(), field = w.database!.within(flight().place, 60 * MILE, ['airport'])[0].record as Airport
  const s = begin(profile, flight({ place: place(28.15, -177.3, 1000), ...o }), 'M-OCHI', w, arrive(fresh(), field))
  step(s, s.flight, w, 0.02)
  return { w, s, field, k: kit(make), at: paper() }
}

describe('the moving map', () => {
  test('it draws the field and the ring in the units, and leaves the canvas as it was', async () => {
    const { w, s, field, k, at } = await ready()
    const sight = plot(at.c, k, s, w, chart(), LOOK)
    expect(at.depth()).toBe(0)
    expect(sight.items.some((i) => i.name === field.identifier)).toBe(true)
    expect(at.words.map((x) => x.text)).toEqual(expect.arrayContaining(['TRK UP', 'N', 'E', 'S', 'W', '10', 'NM']))
  })
  test('a touch finds what is there, and a drag takes the ground along', async () => {
    const { w, s, field, k, at } = await ready(), m = chart(), sight = plot(at.c, k, s, w, m, LOOK), p = project(sight.view, field.place)
    point(m, sight, p.x, p.y)
    expect(found(m, sight).map((i) => i.name)).toContain(field.identifier)
    expect(told(s, w, m)!.distance).toBeCloseTo(geodesic(here(s).place, field.place).distance, -2)
    drag(m, sight, 60, -25)
    const moved = project(plot(at.c, k, s, w, m, LOOK).view, field.place)
    expect([moved.x - p.x, moved.y - p.y].map((n) => Math.round(n))).toEqual([60, -25])
    expect(panned(m)).toBe(true)
    home(m)
    expect(panned(m)).toBe(false)
  })
  test('the range steps, and automatic zoom follows the next waypoint until the pilot sets it', async () => {
    const { s } = await ready(), m = chart(10 * MILE)
    scale(m, s, -1)
    expect(m.range).toBe(7.5 * MILE)
    scale(m, s, 100)
    expect(m.range).toBe(RANGES[RANGES.length - 1])
    direct(s.navigator, 1, here(s))
    m.automatic.on = true
    follow(m, s)
    const distance = geodesic(s.flight.place, s.navigator.plan.destination!.place).distance
    expect(m.range).toBe(RANGES.find((r) => r >= distance))
    scale(m, s, 2)
    const own = m.range
    follow(m, s)
    expect(m.range).toBe(own)
    s.navigator.active = null
    follow(m, s)
    expect(m.held).toBeNull()
  })
  test('a helicopter low and slow keeps the closest scale', async () => {
    const { s } = await ready({ height: 100 * FOOT, speed: 20 * KNOT }), m = chart(10 * MILE)
    m.automatic.on = true
    follow(m, s)
    expect(m.range).toBe(1500 * FOOT)
  })
  test('every orientation puts its own direction at the top, and north beyond the range set for it', async () => {
    const { w, s, k, at } = await ready({ track: 250 * D, heading: 240 * D }), m = chart()
    const top = () => Math.round(plot(at.c, k, s, w, m, LOOK).view.up / D)
    expect(top()).toBe(250)
    m.up = 'heading'
    expect(top()).toBe(240)
    m.above = 5 * MILE
    expect(top()).toBe(0)
  })
})
