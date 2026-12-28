// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))

import { STATE } from './flight'
import { WINDOWS } from './h125-panel'
import * as systems from './h125-systems'
import { cold, core, flying } from './h125-testing'

const POSED = { fuel_lever: 0, hydraulics: 1, hydraulics_left: 1, rotor_brake: 0, lighting: 1, lighting_level: 0.6, pitot: 1, ...systems.POSED }
function bench(flight = flying(), switches: Record<string, number> = {}) {
  const set: Record<string, number> = { ...POSED, ...switches }, given: systems.Given = { flight, at: (name) => set[name] ?? 0 }
  const s = systems.settled(given)
  const run = (seconds: number, dt = 0.05) => { for (let t = 0; t < seconds - 1e-9; t += dt) { given.flight = { ...given.flight, time: given.flight.time + dt }; systems.pass(s, given, dt) } }
  const lamps = () => [...systems.lit(s, given)].sort()
  run(0.1)
  return { s, set, given, run, lamps }
}
const parked = (switches: Record<string, number> = {}) => bench(cold(), { battery: 1, generator: 1, avionics: 0, horn: 0, anticollision: 0, engine: 0, twist: 0, pitot: 0, ...switches })

describe("the H125's electrics", () => {
  it('puts nothing on the busbar with the battery off, and the battery alone on it before the start', () => {
    const { s, set, given, run } = parked()
    expect([s.volts, s.current]).toEqual([0, 0])
    for (const feed of ['essential', 'main', 'radio', 'avionics'] as const) expect(systems.fed(s, given, feed)).toBe(false)
    set.battery = 2
    run(1)
    expect(s.volts).toBeGreaterThan(24.5) // Airbus's photo pm38-898593 shows 25.2 V on a parked aircraft
    expect(s.volts).toBeLessThan(25.8)
    expect(s.current).toBeLessThan(0)
    expect(systems.fed(s, given, 'main')).toBe(true)
    expect(systems.fed(s, given, 'avionics')).toBe(false)
    set.avionics = 1
    expect(systems.fed(s, given, 'avionics')).toBe(true)
  })

  it('takes the load off the battery with the generator on line, and charges it', () => {
    const { s, set, run } = bench()
    expect(s.generating).toBe(true)
    expect(s.volts).toBeGreaterThan(27.5)
    expect(s.volts).toBeLessThan(28.5)
    const held = s.charge
    run(120)
    expect(s.charge).toBeGreaterThan(held)
    set.generator = 1
    run(5)
    expect(s.volts).toBeLessThan(26)
    expect(s.current).toBeLessThan(-20)
  })

  it('sheds all but the essentials, which the battery then feeds far longer', () => {
    const lasting = (battery: number) => {
      const { s, given, run } = bench(flying(), { generator: 1, battery })
      let minutes = 0
      while (systems.fed(s, given, 'essential') && minutes < 300) { run(60, 1); minutes++ }
      return minutes
    }
    const { s, given } = bench(flying(), { generator: 1, battery: 0 })
    expect((['essential', 'radio', 'main', 'avionics'] as const).map((feed) => systems.fed(s, given, feed))).toEqual([true, true, false, false])
    const all = lasting(2), few = lasting(0)
    expect(all).toBeGreaterThan(12)
    expect(all).toBeLessThan(45)
    expect(few).toBeGreaterThan(2 * all)
  })
})

describe('the start', () => {
  it('turns the engine by its switch alone, with the battery on, the lever forward and the rotor free', () => {
    const cranks = (switches: Record<string, number>) => { const b = parked({ battery: 2, ...switches }); b.run(1); return b.s.cranking }
    expect(cranks({})).toBe(false)
    expect(cranks({ engine: 1 })).toBe(true)
    expect(cranks({ engine: 1, battery: 1 })).toBe(false)
    expect(cranks({ engine: 1, fuel_lever: 1 })).toBe(false)
    expect(cranks({ engine: 1, rotor_brake: 1 })).toBe(false)
  })

  it('draws the busbar down as it turns, and lets go once the engine runs', () => {
    const { s, given, run } = parked({ battery: 2, engine: 1 })
    run(0.5)
    expect(s.volts).toBeLessThan(20)
    expect(s.volts).toBeGreaterThan(16) // or the control that is starting it would go dark
    given.flight = cold(core({ gas: 0.46, turbine: 0.3, rotor: 0.3 }))
    run(0.2)
    expect(s.cranking).toBe(false)
    expect(s.volts).toBeGreaterThan(24)
  })

  it('gives up on an engine that will not light, until its switch is cycled', () => {
    const { s, set, run } = parked({ battery: 2, engine: 1 })
    run(40)
    expect(s.cranking).toBe(false)
    set.engine = 0
    run(1)
    set.engine = 1
    run(1)
    expect(s.cranking).toBe(true)
  })
})

describe('the warning panel', () => {
  it('is dark in flight, and shows a parked aircraft as Airbus photographed one', () => {
    expect(bench().lamps()).toEqual([])
    // pm38-898593: battery and generator switches on with no engine, an empty tank, pitot heat off
    const { given, lamps, run } = parked({ battery: 2, generator: 2, anticollision: 1, horn: 1, avionics: 1 })
    given.flight = { ...given.flight, fuel: { ...given.flight.fuel, inside: 0 } }
    run(0.2)
    expect(lamps()).toEqual(['engine_pressure', 'fuel', 'fuel_pressure', 'gearbox_pressure', 'generator', 'hydraulics_1', 'hydraulics_2', 'pitot', 'servo', 'twist'])
  })

  it('lights each window for what its caption says', () => {
    const with_ = (switches: Record<string, number>, own = core()) => { const b = bench(flying({ own }), switches); b.run(8); return b.lamps() }
    expect(with_({ pitot: 0 })).toEqual(['pitot'])
    expect(with_({ horn: 0 })).toEqual(['horn'])
    expect(with_({ generator: 1 })).toEqual(['generator'])
    expect(with_({ battery: 1 })).toEqual(['battery'])
    expect(with_({ twist: 0.5 })).toEqual(['twist'])
    expect(with_({ lighting: 0 })).toEqual(['light'])
    expect(with_({ fire_test: 1 })).toEqual(['engine_fire'])
    expect(with_({ servo_test: 1 })).toEqual(['servo'])
    expect(with_({ lamp_test: 1 })).toEqual([...WINDOWS].sort())
    expect(with_({}, core({ harm: [0, 0, 1, 0] }))).toEqual(['hydraulics_1'])
    expect(with_({}, core({ harm: [0, 0, 0, 1] }))).toEqual(['hydraulics_2'])
    expect(with_({}, core({ harm: [0, 0, 1, 1] }))).toEqual(['hydraulics_1', 'hydraulics_2', 'servo'])
    expect(with_({}, core({ harm: [0, 1, 0, 0] }))).toEqual(['tail_chip'])
    expect(with_({}, core({ harm: [0.6, 0, 0, 0] }))).toContain('governor_failed')
    expect(with_({}, core({ twisting: 1.98 }))).toEqual(['servo'])
  })

  it('has nothing to light with the battery and the generator off', () => expect(bench(flying(), { battery: 1, generator: 1, lamp_test: 1 }).lamps()).toEqual([]))

  it("flashes HYD2 while the tail's servo is cut off, and lets its charge out by the button alone", () => {
    const { s, set, given, run, lamps } = bench(flying(), { hydraulics: 0 })
    expect(systems.isolated(given)).toBe(true)
    let lit = 0
    for (let i = 0; i < 20; i++) { run(0.1); lit += Number(lamps().includes('hydraulics_2')) }
    expect(lit).toBeGreaterThan(6)
    expect(lit).toBeLessThan(14)
    expect(s.compensator).toBe(true)
    set.accumulator_test = 1
    run(0.1)
    set.accumulator_test = 0
    run(5)
    expect(s.compensator).toBe(false)
    set.hydraulics = 1
    run(0.1)
    expect(s.compensator).toBe(true)
    set.accumulator_test = 1 // with the pressure behind it the button does nothing
    run(1)
    expect(s.compensator).toBe(true)
  })
})

describe('the horn', () => {
  it('sounds steady for a slow rotor and broken for a fast one, while its switch is on', () => {
    const heard = (rpm: number, horn = 1) => { const b = bench(flying({ own: core({ rotor: rpm / 386 }) }), { horn }); return systems.alarm(b.s, b.given) }
    expect([350, 365, 386, 405, 420].map((rpm) => heard(rpm))).toEqual(['low', null, null, null, 'high'])
    expect(heard(300, 0)).toBe(null)
  })

  it('sounds past the most the engine may give', () => {
    const heard = (torque: number) => { const b = bench(flying({ own: core({ torque }) })); return systems.alarm(b.s, b.given) }
    expect([0.8, 1, 1.05].map(heard)).toEqual([null, null, 'over'])
  })
})

describe("what Garmin's units are told", () => {
  it('gives the place in radians and the traffic about it', () => {
    const f = flying({ contacts: [{ name: '7', north: 1852, east: 0, altitude: 400, heading: 1, speed: 80 }, { name: '8', north: 10, east: 10, altitude: 0, heading: 0, speed: 0 }] as never })
    const { s } = bench(f), t = systems.told(s, f)
    expect(t.place.latitude).toBeCloseTo((f.position.latitude * Math.PI) / 180, 9)
    expect(t.others.map((o) => o.identifier)).toEqual(['7'])
    expect((t.others[0].place.latitude - t.place.latitude) * 6371000).toBeCloseTo(1852, -2)
    expect(t.pressure).toBeCloseTo(f.position.altitude, 6)
    expect(systems.told(s, flying({ radar: 1200 })).height).toBe(null)
    expect(systems.told(s, flying({ radar: 30 })).height).toBe(30)
  })

  it('reckons the turn from the heading, through north', () => {
    const b = bench(), rate = 0.1
    let heading = 6.2
    for (let i = 0; i < 100; i++) { heading = (heading + rate * 0.05) % (2 * Math.PI); b.given.flight = flying({ heading }); systems.pass(b.s, b.given, 0.05) }
    expect(b.s.turn).toBeCloseTo(rate, 3)
  })
})

it('reads the core by its own names', () => {
  const t = systems.turning(flying({ own: core({ gas: 0.93, turbine: 1.01, rotor: 1.02, heat: 1000, torque: 0.7, twisting: 0.4, harm: [0.1, 0.2, 0.3, 0.4] }) }))
  expect(t).toMatchObject({ gas: 0.93, turbine: 1.01, rotor: 1.02, torque: 0.7, twisting: 0.4, harm: { turbine: 0.1, tail: 0.2, upper: 0.3, lower: 0.4 } })
  expect(t.heat).toBeCloseTo(726.85, 6)
  expect(STATE.engine + 7).toBe(21)
})
