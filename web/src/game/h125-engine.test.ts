// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { describe, expect, test } from 'vitest'
import { angle, first, fresh, hover, KEYS, known, lower, MENU, message, press, showing, step, TALL, upper, WIDE, type Kept, type Key, type Reading } from './h125-engine'
import { gauge, GAUGE, PANEL, RED, stands, warnings, WINDOWS } from './h125-panel'

const parked: Reading = {
  time: 100, date: 1798000000, grounded: true, gas: 0, margin: -45, heat: 20, torque: 0, turbine: 0, rotor: 0, starting: false, bleed: false, valve: true, oil: { heat: 22, pressure: 0 }, bus: 25.2, current: 0,
  fuel: { share: 0.55, mass: 234, flow: 0 }, outside: 23.7, height: 50, weight: 1720, spare: { heat: 32, torque: 6.1 }, failed: [],
}
const flying: Reading = { ...parked, grounded: false, gas: 95.3, margin: -3.2, heat: 805, torque: 84, turbine: 100, rotor: 390, valve: false, bleed: true, oil: { heat: 74, pressure: 3.6 }, bus: 28.4, current: 82, fuel: { share: 0.47, mass: 200, flow: 151 }, height: 760 }

// paper takes strokes and refuses one that is nowhere, or a state saved and never put back.
function paper(): { c: CanvasRenderingContext2D; marks: () => number; depth: () => number } {
  let marks = 0, depth = 0
  const c = new Proxy({} as Record<string, unknown>, {
    get: (held, key: string) => {
      if (key in held) return held[key]
      return (...a: unknown[]) => {
        if (key === 'save') depth++
        if (key === 'restore') depth--
        for (const x of a) if (typeof x === 'number' && !Number.isFinite(x)) throw new Error(`${key} drawn nowhere`)
        if (key === 'stroke' || key === 'fill' || key === 'fillText') marks++
      }
    },
    set: (held, key: string, value) => { held[key] = value; return true },
  })
  return { c: c as unknown as CanvasRenderingContext2D, marks: () => marks, depth: () => depth }
}
const run = (k: Kept, r: Reading, seconds: number, from = r.time) => {
  for (let t = 0; t < seconds; t += 0.1) step(k, { ...r, time: from + t }, 0.1)
  return from + seconds
}
const keys = (k: Kept, r: Reading, ...all: Key[]) => all.forEach((key) => press(k, r, key))

describe('the engine display', () => {
  test('the first limitation page takes over at 60% and gives way to a lost parameter', () => {
    expect(showing({ ...parked, gas: 59.9 })).toBe('three')
    expect(showing({ ...parked, gas: 60 })).toBe('one')
    expect(showing({ ...flying, failed: ['torque'] })).toBe('three')
    expect(message(fresh(), { ...flying, failed: ['torque'] })).toBe('FLI FAILED')
  })

  test('its needle follows whichever parameter stands nearest its limit, and 10 is the most allowed of each', () => {
    const calm = { ...flying, torque: 50, heat: 700, margin: -12 }
    expect(first({ ...calm, torque: 100 })).toBeCloseTo(10)
    expect(first({ ...calm, heat: 949 })).toBeCloseTo(10)
    expect(first({ ...calm, margin: 0 })).toBeCloseTo(10)
    expect(first({ ...calm, torque: 92.7 })).toBeCloseTo(9.27)
    expect(first({ ...calm, heat: 905 })).toBeCloseTo(9.27)
    expect(first({ ...calm, torque: 104 })).toBeCloseTo(10.4)
    expect(first(parked)).toBe(0)
  })

  test('the hover weights are what Airbus prints at the heights it prints them for', () => {
    expect(hover(12700 * 0.3048, 15 - 0.0065 * 12700 * 0.3048, 'out')).toBeCloseTo(2370)
    expect(hover(14500 * 0.3048, 15 - 0.0065 * 14500 * 0.3048, 'in')).toBeCloseTo(2370)
    expect(hover(0, 15, 'out')).toBe(2800)
    expect(hover(4500, 10, 'out')).toBeLessThan(hover(4500, -10, 'out'))
  })

  test('a flight is written down when the rotor stops, and its report shows itself', () => {
    const k = fresh()
    let t = run(k, { ...flying, gas: 67 }, 5)
    t = run(k, flying, 60, t)
    t = run(k, { ...flying, gas: 80 }, 5, t)
    t = run(k, flying, 5, t)
    expect(k.page).toBe('vehicle')
    run(k, parked, 1, t)
    expect(k.page).toBe('report')
    expect(k.reports).toHaveLength(1)
    const [report] = k.reports
    expect(report.lasted).toBeCloseTo(75, 0)
    expect(report.cycles.gas).toBeGreaterThan(0.95 ** 4)
    expect(report.cycles.gas).toBeLessThan(1)
    expect(report.excesses).toEqual({})
    keys(k, parked, 'reset')
    run(k, parked, 1, t + 1)
    expect(k.page).toBe('vehicle')
  })

  test('torque past 100% is an excess after five seconds, and past 104% at once', () => {
    const k = fresh()
    let t = run(k, { ...flying, torque: 102 }, 4)
    t = run(k, flying, 1, t)
    expect(k.flight!.report.excesses.torque).toBeUndefined()
    t = run(k, { ...flying, torque: 102 }, 7, t)
    expect(k.flight!.report.excesses.torque!.most).toBe(102)
    expect(message(k, { ...flying, torque: 102 })).toBe('LIMIT')
    const other = fresh()
    run(other, { ...flying, torque: 105 }, 0.3)
    expect(other.flight!.report.excesses.torque!.most).toBe(105)
  })

  test('the power check waits for a steady engine, then says how far it betters its guarantee', () => {
    const k = fresh()
    keys(k, flying, 'scroll', 'enter')
    expect(k.page).toBe('check')
    let t = run(k, flying, 5)
    t = run(k, { ...flying, torque: 95 }, 6, t)
    expect(k.checks).toHaveLength(0)
    t = run(k, { ...flying, torque: 95 }, 6, t)
    expect(k.checks).toHaveLength(1)
    expect(k.checks[0]).toMatchObject({ good: true, torque: 95 })
    const worn = { ...flying, spare: { heat: -5, torque: 2 } }
    keys(k, worn, 'enter')
    run(k, worn, 11, t)
    expect(k.checks[0].good).toBe(false)
  })

  test('with the upper screen off the engine moves to the lower, and maintenance opens only on the ground', () => {
    const k = fresh()
    keys(k, flying, 'off_1', 'off_2', 'select', 'off_1')
    expect(k.mode).toBe('flight')
    const still = fresh()
    keys(still, parked, 'off_1', 'off_2', 'select', 'off_1')
    expect(still).toMatchObject({ mode: 'maintenance', lit: { upper: true, lower: true } })
    step(still, { ...flying, gas: 30 }, 0.1)
    expect(still.mode).toBe('flight')
    const set = fresh()
    keys(set, parked, 'off_1', 'off_2', 'enter', 'off_2')
    expect(set.mode).toBe('configuration')
  })

  test('the pilot sets the weight, height and air the performance page works from', () => {
    const k = fresh()
    keys(k, flying, 'scroll', 'scroll', 'select', 'plus', 'select', 'minus', 'select', 'plus')
    expect(k.page).toBe('performance')
    expect(k.entered.weight).toBe(1730)
    expect(k.entered.height).toBeCloseTo(24 * 30.48)
    expect(k.entered.outside).toBe(25)
  })

  test('every page draws on both screens, whatever is pressed on the way', () => {
    const every = [parked, { ...parked, gas: 40, heat: 700, starting: true }, flying, { ...flying, heat: 960, torque: 101 }, { ...flying, failed: ['gas', 'heat', 'torque'] as const }, { ...flying, fuel: { share: 0.05, mass: 21, flow: 160 }, oil: { heat: 120, pressure: 0.2 } }]
    for (const mode of ['flight', 'maintenance', 'configuration'] as const) for (const r of every) {
      const k = fresh()
      run(k, flying, 12)
      run(k, parked, 1, 200)
      Object.assign(k, { mode, page: 'vehicle' })
      for (let round = 0; round < 4; round++) for (const key of [...KEYS, 'enter', 'plus', 'reset', 'off_1', 'off_2'] as Key[]) {
        press(k, r, key)
        const p = paper()
        upper(p.c, k, r)
        lower(p.c, k, r)
        expect(p.depth()).toBe(0)
        expect(p.marks() > 3, `${mode} after ${key}, ${JSON.stringify(k.lit)}`).toBe(k.lit.upper || k.lit.lower)
      }
    }
    expect([WIDE, TALL]).toEqual([1106, 835])
  })

  test('every word it writes is in its lettering', () => {
    for (const words of [...MENU, 'FUELQTY', 'KG/H', 'U/BUS', '+23.7 °C', '×100', 'FLI FAILED', '-12%', '0:30', 'WAIT 9 S', 'DELTA N1', '12/31', '>']) expect(known(words), words).toBe(true)
  })

  test('a scale is read straight between its marks and held at its ends', () => {
    const d = { at: [[0, -60], [100, 0], [200, 30]] as [number, number][] }
    expect([-5, 0, 50, 100, 150, 200, 900].map((v) => angle(d, v))).toEqual([-60, -60, -30, 0, 15, 30, 30])
  })
})

describe('the warning panel and the rotor gauge', () => {
  test('it has the 23 captions, the red ones to starboard', () => {
    expect(PANEL.map((row) => row.length)).toEqual([8, 8, 8, 8])
    expect(new Set(WINDOWS).size).toBe(23)
    for (const row of PANEL) row.forEach((w, i) => expect(!!w && RED.has(w[0]), String(w)).toBe(!!w && i > 5))
  })

  test('both draw, dark and lit', () => {
    for (const lit of [[], WINDOWS]) {
      const p = paper()
      warnings(p.c, new Set(lit), lit.length > 0)
      expect(p.marks() > 0).toBe(lit.length > 0)
      expect(p.depth()).toBe(0)
    }
    for (const [rotor, turbine, test] of [[0, 0, false], [392, 101, false], [500, 130, true]] as const) {
      const p = paper()
      gauge(p.c, rotor, turbine, true, test)
      expect(p.marks()).toBeGreaterThan(20)
      expect(p.depth()).toBe(0)
    }
    expect(GAUGE).toBe(700)
  })

  test('the needles stand where the card is marked', () => {
    expect(stands(350)).toBeCloseTo(16)
    expect(stands(400)).toBeCloseTo(99.5)
    expect(stands(0)).toBe(-71)
    expect(stands(999)).toBe(199.5)
  })
})
