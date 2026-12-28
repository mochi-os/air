// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Every page where there is little or nothing to show on it, and with nobody or a clumsy
// hand at the knobs: nothing may throw, leave the canvas saved or draw nothing.

import { describe, expect, test } from 'vitest'
import type { Flight } from '../flight'
import { KNOT } from '../paint'
import { step as advance } from '../suite'
import { knob, power, push, step } from './index'
import { all, bench, country, HOME, idle, keep, laden, NAMES, NOWHERE, restore, WAYS } from './samples'
import { go } from './state'

const STILL = { grounded: true, speed: 0, true: 0, airspeed: 0, place: HOME, height: 0 }

describe('every page and its keys', () => {
  test('on the ground with nothing at all: no plan, no databases', { timeout: 120000 }, () => {
    expect(all(bench(NOWHERE, STILL), NAMES, 90)).toEqual([])
  })
  test('practising, with no satellites to be had', { timeout: 120000 }, async () => {
    const t = bench(await country(), STILL)
    power(t.u, t.s, false)
    push(t.u, t.s, t.w, 'direct', true)
    power(t.u, t.s, true)
    push(t.u, t.s, t.w, 'direct', false)
    t.u.stage = 'on'
    t.u.demo!.fix = 'none'
    t.step(4)
    expect(all(t, NAMES, 60)).toEqual([])
  })
})

test('every page turned by every knob, and its keys pushed', { timeout: 60000 }, async () => {
  const t = laden(bench(await country())), was = keep(t)
  for (const name of NAMES) for (const mode of ['page', 'com', 'nav'] as const) for (const ring of ['volume', 'outer', 'inner', 'knob', 'home', 'direct']) for (const clicks of [1, -3]) {
    restore(t, was)
    go(t.desk(), name, structuredClone(WAYS[name]?.[0][0] ?? {}), WAYS[name]?.[0][1] ?? '')
    t.u.knob.mode = mode
    if (['knob', 'home', 'direct'].includes(ring)) t.push(ring)
    else knob(t.u, t.s, t.w, ring, clicks)
    expect(t.draw().depth, `${name} ${ring} ${clicks}`).toBe(0)
  }
})
test('a flight of a quarter of an hour, on each page in turn', { timeout: 60000 }, async () => {
  const t = laden(bench(await country())), places = new Set<string>()
  for (let i = 0; i < 900; i++) {
    const o: Flight = { ...t.s.flight, time: t.s.flight.time + 1, height: t.s.flight.place.altitude, ...(i === 600 ? { grounded: true, speed: 0 } : {}), ...(i === 700 ? { grounded: false, speed: 90 * KNOT } : {}) }
    advance(t.s, o, t.w, 1)
    step(t.u, t.s, t.w, 1)
    if (i % 15 === 0) { const name = NAMES[(i / 15) % NAMES.length], way = WAYS[name]?.[0]; go(t.desk(), name, structuredClone(way?.[0] ?? {}), way?.[1] ?? ''); places.add(name) }
    if (i % 5 === 0) expect(t.draw().depth).toBe(0)
  }
  expect(places.size).toBe(Math.min(60, NAMES.length))
})
test('whatever is offered to choose from, choosing it changes something', { timeout: 60000 }, async () => {
  expect(idle(laden(bench(await country())))).toEqual([])
})
