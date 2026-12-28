// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, test } from 'vitest'
import { sign, signs } from './paint'
import { paper, see, tap } from './testing'
import { draw, group, HOLD, holding, key, type Layout, panel, touch, touching, words, zone } from './touch'
import { UNITS, distance, hour, place, pressure, span, speed } from './units'

const page = () => {
  const done: string[] = [], t = touching()
  let over = false, share = 0, moved = [0, 0]
  const layout = (): Layout => ({
    widgets: [key(0, 0, 80, 60, 'Map', () => done.push('map'), { sign: 'globe', hold: () => done.push('held') }), key(100, 0, 80, 60, 'Off', null), group(200, 0, 90, 60, 'View'), { kind: 'slider', x: 300, y: 0, w: 200, h: 40, share, slide: (s) => { share = s } }, zone(300, 60, 100, 100, { name: 'map', move: (x, y) => { moved = [moved[0] + x, moved[1] + y] }, tap: (x, y) => done.push(`at ${x} ${y}`) })],
    lists: [{ name: 'fields', x: 0, y: 100, w: 200, h: 120, high: 600, widgets: Array.from({ length: 10 }, (_, i) => key(0, i * 60, 190, 56, `Row ${i}`, () => done.push(`row ${i}`), { value: { text: '122.8', unit: 'MHZ' } })) }],
    over: over ? { widgets: [panel(150, 50, 100, 80), key(160, 60, 60, 40, 'OK', () => { over = false })], shut: () => { over = false } } : null,
  })
  return { done, t, layout, page: { touching: t, layout, now: () => 0 }, open: () => { over = true }, share: () => share, moved: () => moved }
}

describe('a finger', () => {
  test('a tap presses what is lit, and nothing where it is off', () => {
    const p = page()
    tap(p.page, 'Map')
    touch(p.t, p.layout, 140, 30, 'down', 0, 0)
    touch(p.t, p.layout, 140, 30, 'up', 0, 0)
    expect(p.done).toEqual(['map'])
  })
  test('a list scrolls under a drag without pressing its rows, and its last row can be reached', () => {
    const p = page()
    touch(p.t, p.layout, 50, 200, 'down', 0, 0)
    touch(p.t, p.layout, 50, 150, 'move', 0, 0)
    touch(p.t, p.layout, 50, 150, 'up', 0, 0)
    expect([p.done, p.t.scroll.fields]).toEqual([[], 50])
    tap(p.page, 'Row 9')
    expect(p.done).toEqual(['row 9'])
    touch(p.t, p.layout, 50, 150, 'wheel', -100, 0)
    expect(p.t.scroll.fields).toBe(0)
  })
  test('a long press holds and is then no tap', () => {
    const p = page()
    touch(p.t, p.layout, 20, 20, 'down', 0, 1)
    holding(p.t, p.layout, 1 + HOLD / 2)
    expect(p.done).toEqual([])
    holding(p.t, p.layout, 1 + HOLD)
    holding(p.t, p.layout, 3)
    touch(p.t, p.layout, 20, 20, 'up', 0, 3)
    expect(p.done).toEqual(['held'])
  })
  test('a slider follows, a zone is dragged or tapped where it is touched', () => {
    const p = page()
    touch(p.t, p.layout, 488, 20, 'down', 0, 0)
    expect(p.share()).toBe(1)
    touch(p.t, p.layout, 400, 20, 'move', 0, 0)
    expect(p.share()).toBeCloseTo(0.5, 1)
    touch(p.t, p.layout, 400, 20, 'up', 0, 0)
    touch(p.t, p.layout, 320, 80, 'down', 0, 0)
    touch(p.t, p.layout, 345, 90, 'move', 0, 0)
    touch(p.t, p.layout, 345, 90, 'up', 0, 0)
    expect([p.moved(), p.done]).toEqual([[25, 10], []])
    touch(p.t, p.layout, 320, 80, 'down', 0, 0)
    touch(p.t, p.layout, 322, 81, 'up', 0, 0)
    expect(p.done).toEqual(['at 20 20'])
  })
  test('a window alone answers, and a tap beside it shuts it', () => {
    const p = page()
    p.open()
    touch(p.t, p.layout, 170, 110, 'down', 0, 0) // on its ground
    touch(p.t, p.layout, 170, 110, 'up', 0, 0)
    expect(see(p.layout())).toContain('OK')
    touch(p.t, p.layout, 20, 20, 'down', 0, 0)
    touch(p.t, p.layout, 20, 20, 'up', 0, 0)
    expect([see(p.layout()).startsWith('OK'), p.done]).toEqual([false, []])
  })
})

test('every widget and every sign draws, and leaves the canvas as it was', () => {
  const p = page(), at = paper()
  p.open()
  draw(at.c, p.layout(), p.t, 640, 480)
  for (const name of signs()) { const before = at.marks(); sign(at.c, name, 20, 20, 40); expect(at.marks(), name).toBeGreaterThan(before) }
  draw(at.c, { widgets: [words(0, 0, 'One\nTwo'), { ...words(0, 0, ''), value: { text: '5', unit: 'NM' } }, { kind: 'tab', x: 0, y: 0, w: 50, h: 30, words: 'Tab', chosen: true }, { kind: 'sign', x: 0, y: 0, w: 0, h: 0, sign: 'home' }] }, p.t, 640, 480)
  expect(at.depth()).toBe(0)
  expect(at.words.map((w) => w.text)).toEqual(expect.arrayContaining(['Map', 'Row 0', '122.8', 'MHZ', 'OK', 'One', 'Two', 'NM']))
})

test('values are written as the units write them', () => {
  expect([distance(1852 * 12.34, UNITS), distance(1852 * 120.4, UNITS), distance(null, UNITS)].map((f) => f.text + f.unit)).toEqual(['12.3NM', '120NM', '__._NM'])
  expect(speed(51.4444, UNITS).text).toBe('100')
  expect([pressure(101600, UNITS).text, pressure(101325, { ...UNITS, pressure: 'inches' }).text]).toEqual(['1016', '29.92'])
  expect([span(65), span(3600 * 2 + 300), span(null)]).toEqual(['01:05', '02+05', '__:__'])
  expect([hour(1766570400 + 75, { kind: 'utc', offset: 0 }).text, hour(13 * 3600, { kind: 'twelve', offset: -1 }).text]).toEqual(['10:01', '12:00'])
  expect(place({ latitude: (28.999999 * Math.PI) / 180, longitude: (-177.5 * Math.PI) / 180 })).toEqual(["N 29°00.000'", "W 177°30.000'"])
})
