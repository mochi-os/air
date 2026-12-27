// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import type { Points } from './cockpit'
import { lit, start, TURNED, wired } from './j20-station'
import { span } from './legends'
import { blank } from './seat'
import { lettered, type Flight, type Game, type Wire } from './station'

const read = (name: string) => fileURLToPath(new URL(name, import.meta.url))
const file = read('../assets/j20-cockpit-new.json') // kept out of git until the model is in the game
const points = existsSync(file) ? (JSON.parse(readFileSync(file, 'utf8')) as Points) : null
const engine = readFileSync(read('./engine.ts'), 'utf8')

const flying = (more: Partial<Flight> = {}): Flight => ({ ...blank(), gear: 0, power: { battery: true, main: true }, ...more })

// desk is a game whose every wire remembers where it was put and what was done to it.
function desk(held: Record<string, number> = {}) {
  const done: string[] = []
  const wires = new Proxy({} as Record<string, Wire>, {
    get: (_, name: string): Wire => ({ read: () => held[name] ?? 0, set: (v) => { held[name] = v; done.push(`${name} ${v}`) }, press: () => void done.push(name), pull: () => void done.push(`${name} pulled`), act: (way) => void done.push(`${name} by ${way}`) }),
  })
  const note = (what: string) => (...words: unknown[]) => void done.push([what, ...words].join(' ').trim())
  const game = { type: 'j20', wires, act: note('act'), hold: note('hold'), language: () => 'chinese' } as unknown as Game
  return { game, held, done }
}

describe('the J-20’s controls', () => {
  it('are tied to the game’s own by names it has', () => {
    const asked = new Set<string>()
    const wires = new Proxy({} as Record<string, Wire>, { get: (_, name: string) => { asked.add(name); return {} } })
    wired({ ...desk().game, wires }, () => null)
    const from = engine.indexOf('function pit_wiring()'), wiring = engine.slice(from, engine.indexOf('pit_wires=w; return w; }', from))
    const missing = [...asked].filter((name) => !wiring.includes(`w.${name}=`) && !['upfront_emission', 'upfront_volume_1', 'threat_power', 'fire_left', 'fire_right'].includes(name))
    expect(asked.size).toBeGreaterThan(60)
    expect(missing).toEqual([])
  })

  it('stand on the model, each turned switch with a place for each of its positions', () => {
    if (!points) return
    const wires = wired(desk().game, () => null)
    expect(Object.keys(wires).filter((name) => !points.joints[name])).toEqual([])
    for (const [name, order] of Object.entries(TURNED)) expect((points.joints[name] as { positions?: number }).positions, name).toBe(order.length)
  })

  it('show what the game holds and put it where they are thrown', () => {
    const { game, held } = desk({ master_arm: 1, battery: 0, jammer_mode: 4 }), wires = wired(game, () => null)
    expect([wires.master_arm.read!(), wires.battery.read!(), wires.jammer_mode.read!()]).toEqual([0, 2, 3])
    wires.master_arm.set!(1)
    wires.battery.set!(0)
    wires.bleed_air.set!(3)
    wires.fuel_wing.set!(0)
    expect(held).toMatchObject({ master_arm: 0, battery: 2, bleed_air: 0, fuel_external_wing: 2 })
  })

  it('hold the weapon bays’ doors shut, leave them to the rounds, or hold them open', () => {
    const { game, held } = desk({ doors: 1 }), wires = wired({ ...game, doors: game.wires.doors }, () => null)
    expect(wires.bay_doors.read!()).toBe(1)
    wires.bay_doors.set!(2)
    expect([held.doors, wires.bay_doors.read!()]).toEqual([2, 2])
    const from = engine.indexOf('function station_begin()')
    expect(engine.slice(from, engine.indexOf('pit_wires=pit_station.wires', from))).toContain('doors:{ read:()=>1+bay_order, set:v=>{ bay_order=v-1; } }')
  })

  it('call the braking parachutes out by their handle, and let them go by it or by their key', () => {
    const { game, held, done } = desk(), wires = wired(game, () => null)
    const thrown = (at: number, act: () => void) => {
      held.parachute_handle = at
      done.length = 0
      act()
      return done.length
    }
    expect([0, 1, 2].map((at) => { held.parachute_handle = at; return wires.parachute_handle.read!() })).toEqual([1, 0, 0]) // stowed, called for, gone
    expect([0, 1, 2].map((at) => thrown(at, () => wires.parachute_handle.set!(0)))).toEqual([1, 0, 0])
    expect([0, 1, 2].map((at) => thrown(at, () => wires.parachute_handle.set!(1)))).toEqual([0, 1, 0])
    expect([0, 1, 2].map((at) => thrown(at, () => wires.parachute_release.press!()))).toEqual([0, 1, 0])
    if (points) expect((points.joints.parachute_handle as { positions?: number }).positions).toBe(2)
  })

  it('park on the brake handle, throw the canopy off its guarded switch, and test the lamps by a push', () => {
    const { game, held, done } = desk(), wires = wired(game, () => null)
    expect(wires.brake_parking.read!()).toBe(1)
    wires.brake_parking.set!(0)
    expect(wires.brake_parking.read!()).toBe(0)
    wires.brake_parking.set!(1)
    expect(held.brake_handle).toBe(0)
    done.length = 0
    wires.canopy_jettison.set!(0)
    wires.canopy_jettison.set!(1)
    wires.lights_test.press!()
    wires.seat_height.set!(2)
    wires.seat_height.set!(1)
    expect(done).toEqual(['canopy_jettison pulled', 'lights_test 0', 'seat_height by 1'])
  })

  it('move the seat, and the eye with it, by its switch', () => {
    const { game, held, done } = desk({ seat_bucket: 0.4 }), wires = wired(game, () => null)
    expect([wires.seat_bucket.read!(), wires.seat_height.read!()]).toEqual([0.4, 1])
    held.seat_height = -1 // the motor runs it down
    expect(wires.seat_height.read!()).toBe(0)
    wires.seat_height.act!(1)
    expect(done).toEqual(['seat_height by 1'])
    if (!points) return
    const { keys, drive, flown, parent } = points.joints.seat_bucket as { keys?: number[][]; drive?: string; flown?: boolean; parent?: string } // what the engine's seat_rise reads
    expect({ drive, flown, parent }).toEqual({ drive: 'cockpit.seat_bucket', flown: true, parent: 'fixed' })
    expect(keys!.map(([at]) => at)).toEqual([-1, 1])
    expect(keys![1][1]).toBeGreaterThan(0.02)
    expect(keys![0][1]).toBe(-keys![1][1])
    for (const name of ['seat_ejection', 'seat_safety']) expect((points.joints[name] as { parent?: string }).parent, name).toBe('seat_bucket')
    expect(points.cockpit.legends!.filter(({ text }) => ['SAFE', 'ARMED'].includes(text)).filter(({ joint }) => joint === 'seat_bucket').length).toBe(2)
  })

  it('leave a mode for navigation by its own button, and do nothing there already', () => {
    let flight: Flight | null = null
    const { game, done } = desk(), wires = wired(game, () => flight)
    wires.mode_navigation.press!()
    for (const mode of ['navigation', 'ground', 'missile', 'gun'] as const) {
      flight = flying({ mode })
      wires.mode_navigation.press!()
    }
    expect(done).toEqual(['act mode.ground', 'act mode.air', 'act mode.air'])
  })

  it('take the autopilot up and let it go', () => {
    const { game, done } = desk(), station = start(game, points ?? ({ joints: {}, cockpit: {} } as unknown as Points)), flight = flying()
    station.step!(flight, 0.02)
    station.wires.upfront_autopilot.press!()
    flight.autopilot.on = true
    station.wires.upfront_autopilot.press!()
    expect(done).toEqual(['hold attitude', 'hold'])
  })
})

describe('the J-20’s legends', () => {
  it('are in characters the panels’ face has, in either language', () => {
    if (!points) return
    for (const language of ['chinese', 'english'] as const) {
      const words = lettered(points.cockpit.legends, language).filter((legend) => !legend.strokes) // a mark brings its own lines
      expect(words.length).toBeGreaterThan(200)
      for (const { text } of words) expect(span(text), text).toBeGreaterThan(0)
    }
  })
})

describe('the J-20’s lamps', () => {
  const ALL = ['auxiliary_ready', 'display_fault', 'display_ready', 'extinguisher', 'fire_left', 'fire_right', 'gear_left', 'gear_nose', 'gear_right', 'gear_warning', 'master_caution', 'threat_power', 'warning_bay', 'warning_missile', 'warning_probe', 'warning_terrain']
  const on = (more: Partial<Flight> = {}, wires?: Record<string, Wire>) => [...lit(flying(more), ALL, wires)]

  it('are those the model has', () => {
    if (points) expect(Object.keys(points.cockpit.lamps!).sort()).toEqual(ALL)
  })

  it('are all dark without power and all lit by the test', () => {
    expect(on({ power: { battery: false, main: false } })).toEqual([])
    expect(on({ lights: { ...blank().lights, test: true } })).toEqual(ALL)
  })

  it('show the legs down, moving, and one that will not lock', () => {
    const legs = (more: Partial<Flight>) => on(more).filter((name) => name.startsWith('gear'))
    expect(legs({ gear: 0 })).toEqual([])
    expect(legs({ gear: 0.5 })).toEqual(['gear_warning'])
    expect(legs({ gear: 1 })).toEqual(['gear_left', 'gear_nose', 'gear_right'])
    expect(legs({ gear: 1, cautions: [{ name: 'gear_left', level: 'caution' }] })).toEqual(['gear_nose', 'gear_right', 'gear_warning'])
  })

  it('show a bay or the probe open, and a missile coming', () => {
    expect(on({ drive: (name) => (name === 'bay.left.door' ? 0.4 : 0) })).toContain('warning_bay')
    expect(on({ drive: (name) => (name === 'probe' ? 1 : 0) })).toContain('warning_probe')
    expect(on({ alarm: 'missile' })).toContain('warning_missile')
    expect(on()).toEqual(['display_ready', 'threat_power'])
  })

  it('have the extinguisher ready once an engine is cut off', () => {
    expect(on({}, { fire_right: { read: () => 1 } })).toContain('extinguisher')
  })
})
