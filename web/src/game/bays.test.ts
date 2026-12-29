// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, it } from 'vitest'
import { airframe, type Bay } from './airframes'
import { Bays, bays, LINGER, rounds, type Rounds } from './bays'
import { normalize } from './stores'

const TICK = 1 / 60
// The world server's own test's three (world/games/air/bays/bays_test.go).
const LIST: Bay[] = [
  { name: 'main', stations: [4, 5], open: 0.9, shut: 1.2, echo: 2 },
  { name: 'left', stations: [3], open: 0.6, shut: 0.8, extend: 0.5, over: true, echo: 1 },
  { name: 'right', stations: [8], open: 0.6, shut: 0.8, extend: 0.5, echo: 1 },
]

// until is the seconds the bays take until done says so, or -1 past ten.
function until(b: Bays, done: () => boolean): number {
  for (let n = 0; n < 600; n++) {
    if (done()) return n * TICK
    b.step(TICK)
  }
  return -1
}

describe('bays', () => {
  it('say how long a shut one takes to be ready, launcher and all, and nothing for a station outside', () => {
    expect([4, 3, 8, 1].map((station) => new Bays(LIST).delay(station))).toEqual([0.9, 1.1, 1.1, 0])
  })
  it('holds a round inside until its doors and launcher are out, and shuts by itself', () => {
    for (const [station, ready, shut] of [[4, 0.9, 1.2], [3, 1.1, 1.9], [8, 1.1, 1.3]]) {
      const b = new Bays(LIST), s = b.states[b.of(station)]
      expect(b.ready(station)).toBe(false)
      b.call(station)
      expect(Math.abs(until(b, () => b.ready(station)) - ready)).toBeLessThan(2.5 * TICK)
      b.call(station)
      expect(Math.abs(until(b, () => s.call === 0) - LINGER)).toBeLessThan(2.5 * TICK)
      expect(Math.abs(until(b, () => s.door === 0 && s.rail === 0) - shut)).toBeLessThan(2.5 * TICK)
    }
  })

  it('never keeps a round outside waiting', () => {
    const b = new Bays(LIST)
    b.call(1)
    expect(b.ready(1)).toBe(true)
    expect(b.called()).toBe(0)
  })

  it('stands open or shut as the switch has it, whatever a round calls for', () => {
    const b = new Bays(LIST), all = () => [4, 3, 8].map((station) => b.ready(station))
    b.order = 1
    expect(Math.abs(until(b, () => all().every(Boolean)) - 1.1)).toBeLessThan(2.5 * TICK)
    for (let n = 0; n < 600; n++) b.step(TICK)
    expect(all()).toEqual([true, true, true])
    expect(b.called()).toBe(7)
    b.order = -1
    b.call(4)
    expect([b.ready(4), b.barred(4), b.ready(1), b.barred(1), b.called()]).toEqual([false, true, true, false, 0])
    expect(Math.abs(until(b, () => b.echo() === 0 && b.states.every((s) => s.rail === 0)) - 1.9)).toBeLessThan(2.5 * TICK)
    b.order = 0
    b.step(TICK)
    expect([b.called(), b.states[0].door]).toEqual([0, 0])
    b.call(4)
    expect(Math.abs(until(b, () => b.ready(4)) - 0.9)).toBeLessThan(2.5 * TICK)
  })

  it('moves a launcher only past doors that stand open, whenever a call ends', () => {
    for (let when = 0; when < 240; when += 7) {
      const b = new Bays(LIST)
      b.heed(0b110)
      for (let n = 0; n < 700; n++) {
        if (n === when) b.heed(0)
        if (n === when + 20) b.heed(0b110)
        if (n === when + 200) b.heed(0)
        const before = b.states.map((s) => s.rail)
        b.step(TICK)
        b.states.forEach((s, at) => s.rail !== before[at] && expect(s.door).toBe(1))
      }
      expect(b.states).toEqual(LIST.map(() => ({ door: 0, rail: 0, call: 0 })))
    }
  })

  it('stands as the pose says until a pose says otherwise', () => {
    const b = new Bays(LIST)
    b.heed(0b101)
    for (let n = 0; n < 600; n++) b.step(TICK)
    expect(b.called()).toBe(0b101)
    expect(b.states.map((s) => [s.door, s.rail])).toEqual([[1, 0], [0, 0], [1, 1]])
    expect(b.echo()).toBe(3)
  })

  it('gives each drive of the drawn model by its bay\'s name', () => {
    const b = new Bays(LIST)
    expect(b.drawn).toEqual({ main: 0, 'main.door': 0, 'main.rail': 0, left: 0, 'left.door': 0, 'left.rail': 0, right: 0, 'right.door': 0, 'right.rail': 0 })
    b.heed(0b100)
    for (let n = 0; n < 51; n++) b.step(TICK)
    expect(b.drawn.right).toBe(1)
    expect(b.drawn['right.door']).toBe(1)
    expect(b.drawn['right.rail']).toBeCloseTo(0.5, 1)
    expect(b.drawn.main).toBe(0)
  })

  it('sends out the launcher of the round that leaves, and keeps it out until the rail goes in', () => {
    const several: Bay[] = [{ name: 'main', stations: [2, 3, 4], open: 0.9, shut: 0.3, extend: 0.2, echo: 1 }]
    const b = new Bays(several), jet: Rounds = { gone: [], left: [3, 6, 2, 7, 4, 5] }, still = { 2: 0, 3: 0, 4: 0 }
    const go = (seconds: number) => { for (let n = 0; n < seconds / TICK; n++) b.step(TICK, () => jet) }
    b.call(3)
    go(0.8)
    expect(b.launchers).toEqual(still)
    go(0.4)
    expect(b.launchers).toEqual({ ...still, 3: 1 })
    jet.gone.push(jet.left.shift()!)
    go(0.2)
    expect(b.launchers).toEqual({ ...still, 3: 1 }) // the next round's does not start
    b.call(2)
    jet.left = [7, 4, 5]
    jet.gone = [3, 6, 2]
    b.step(TICK, () => jet)
    expect(b.launchers).toEqual({ 2: 1, 3: 1, 4: 0 }) // one more has left through the open doors
    go(4)
    expect(b.launchers).toEqual(still)
    b.call(4)
    go(1.2)
    expect(b.launchers).toEqual({ ...still, 4: 1 })
  })

  it('takes the round to have left when a recording jumps into an open bay', () => {
    const several: Bay[] = [{ name: 'main', stations: [2, 3, 4], open: 0.9, shut: 0.3, extend: 0.2, echo: 1 }]
    const b = new Bays(several)
    const jump = (bits: number, jet: Rounds) => { b.heed(bits); b.step(60, () => jet); b.step(60, () => jet); b.step(TICK, () => jet) }
    jump(1, { gone: [3, 6, 2], left: [7, 4, 5] })
    expect(b.launchers).toEqual({ 2: 1, 3: 0, 4: 0 })
    jump(1, { gone: [3], left: [6, 2, 7, 4, 5] })
    expect(b.launchers).toEqual({ 2: 0, 3: 1, 4: 0 })
    jump(1, { gone: [], left: [3, 6, 2, 7, 4, 5] })
    expect(b.launchers).toEqual({ 2: 0, 3: 1, 4: 0 })
    jump(0, { gone: [3], left: [6, 2, 7, 4, 5] })
    expect(b.launchers).toEqual({ 2: 0, 3: 0, 4: 0 })
  })

  it('knows the stations a jet\'s rounds leave from, whatever it still carries', () => {
    const loadout = normalize(airframe('f22').stores.fits.open, 'f22')
    expect(rounds({ aircraft: 'f22', loadout })).toEqual({ gone: [], left: [8, 1, 3, 6, 2, 7, 4, 5] })
    expect(rounds({ aircraft: 'f22', loadout, msl: 1, amraam: 4 })).toEqual({ gone: [8, 3, 6], left: [1, 2, 7, 4, 5] })
  })

  it('gives the F/A-18C none', () => {
    expect(bays('fa18c').list).toHaveLength(0)
  })
})
